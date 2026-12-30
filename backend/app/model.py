"""Modèle LSTM + attention, entraînement, seuil, explicabilité (Integrated Gradients).

Entrée : fenêtre de SEQ_LEN heures x (7 KPIs + 3 indicateurs de technologie).
Sortie : probabilité de panne dans les HORIZON_H prochaines heures.

Created By Sabir MGALLES
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import torch
import torch.nn as nn

from .simulator import FEATURES, SEQ_LEN
from .topology import TECHS

ALL_FEATURES = FEATURES + [f"tech_{t}" for t in TECHS]
N_IN = len(ALL_FEATURES)
ARTIFACT_DIR = Path(__file__).resolve().parent.parent / "model_artifacts"


class Predictor(nn.Module):
    def __init__(self, n_in: int = N_IN, hidden: int = 48):
        super().__init__()
        self.lstm = nn.LSTM(n_in, hidden, num_layers=2, batch_first=True, dropout=0.15)
        self.att = nn.Linear(hidden, 1)
        self.head = nn.Sequential(nn.Linear(hidden * 2, 32), nn.ReLU(), nn.Dropout(0.15), nn.Linear(32, 1))

    def forward(self, x, return_attention: bool = False):
        out, _ = self.lstm(x)
        w = torch.softmax(self.att(out).squeeze(-1), dim=1)
        ctx = (out * w.unsqueeze(-1)).sum(1)
        logit = self.head(torch.cat([ctx, out[:, -1]], dim=1)).squeeze(-1)
        return (logit, w) if return_attention else logit


def tech_onehot(tech: str) -> np.ndarray:
    v = np.zeros(len(TECHS), dtype=np.float32)
    v[TECHS.index(tech)] = 1.0
    return v


def build_windows(world, t_from: int, t_to: int, stride: int = 1):
    """Fenêtres [t-SEQ_LEN+1 .. t] pour t dans [t_from, t_to). Retourne X (N,L,10), y, (cell_idx, t)."""
    xs, ys, meta = [], [], []
    for ci, cell in enumerate(world.cells):
        oh = tech_onehot(cell.tech)
        for t in range(max(t_from, SEQ_LEN - 1), t_to, stride):
            w = world.X[ci, t - SEQ_LEN + 1 : t + 1]
            xs.append(np.concatenate([w, np.tile(oh, (SEQ_LEN, 1))], axis=1))
            ys.append(world.y[ci, t])
            meta.append((ci, t))
    return np.asarray(xs, dtype=np.float32), np.asarray(ys, dtype=np.float32), np.asarray(meta)


def fit_scaler(Xs: np.ndarray) -> dict:
    flat = Xs[:, :, : len(FEATURES)].reshape(-1, len(FEATURES))
    return {"mean": flat.mean(0).tolist(), "std": (flat.std(0) + 1e-6).tolist()}


def scale(X: np.ndarray, sc: dict) -> np.ndarray:
    X = X.copy()
    n = len(FEATURES)
    X[:, :, :n] = (X[:, :, :n] - np.asarray(sc["mean"], dtype=np.float32)) / np.asarray(sc["std"], dtype=np.float32)
    return X


def metrics_at(p: np.ndarray, y: np.ndarray, thr: float) -> dict:
    pred = p >= thr
    tp = int((pred & (y == 1)).sum())
    fp = int((pred & (y == 0)).sum())
    fn = int((~pred & (y == 1)).sum())
    prec = tp / (tp + fp) if tp + fp else 0.0
    rec = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * prec * rec / (prec + rec) if prec + rec else 0.0
    return {"precision": prec, "recall": rec, "f1": f1, "tp": tp, "fp": fp, "fn": fn}


def best_threshold(p: np.ndarray, y: np.ndarray) -> tuple[float, dict]:
    best = (0.5, {"f1": -1})
    for thr in np.linspace(0.05, 0.95, 91):
        m = metrics_at(p, y, thr)
        if m["f1"] > best[1]["f1"]:
            best = (float(thr), m)
    return best


def predict_proba(model: Predictor, Xs: np.ndarray, batch: int = 4096) -> np.ndarray:
    model.eval()
    out = []
    with torch.no_grad():
        for i in range(0, len(Xs), batch):
            out.append(torch.sigmoid(model(torch.from_numpy(Xs[i : i + batch]))).numpy())
    return np.concatenate(out) if out else np.zeros(0, dtype=np.float32)


def train_model(train_worlds, val_worlds, epochs: int = 12, seed: int = 0, log=print):
    from .simulator import World  # noqa: F401

    torch.manual_seed(seed)
    np.random.seed(seed)
    tr = [build_windows(w, 0, w.n) for w in train_worlds]
    Xtr = np.concatenate([a[0] for a in tr])
    ytr = np.concatenate([a[1] for a in tr])
    va = [build_windows(w, 0, w.n) for w in val_worlds]
    Xva = np.concatenate([a[0] for a in va])
    yva = np.concatenate([a[1] for a in va])

    sc = fit_scaler(Xtr)
    Xtr_s, Xva_s = scale(Xtr, sc), scale(Xva, sc)
    model = Predictor()
    pos = max(1.0, float(ytr.sum()))
    pos_weight = torch.tensor(min(20.0, (len(ytr) - pos) / pos))
    loss_fn = nn.BCEWithLogitsLoss(pos_weight=pos_weight)
    opt = torch.optim.AdamW(model.parameters(), lr=2e-3, weight_decay=1e-3)

    # sous-échantillonnage des négatifs faciles pour accélérer l'entraînement
    rng = np.random.default_rng(seed)
    pos_idx = np.where(ytr == 1)[0]
    neg_idx = np.where(ytr == 0)[0]
    best_state, best_f1, best_thr = None, -1.0, 0.5
    for ep in range(epochs):
        neg_s = rng.choice(neg_idx, size=min(len(neg_idx), 25 * max(1, len(pos_idx))), replace=False)
        idx = rng.permutation(np.concatenate([pos_idx, neg_s]))
        model.train()
        tot = 0.0
        for i in range(0, len(idx), 256):
            b = idx[i : i + 256]
            xb, yb = torch.from_numpy(Xtr_s[b]), torch.from_numpy(ytr[b])
            opt.zero_grad()
            loss = loss_fn(model(xb), yb)
            loss.backward()
            nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            opt.step()
            tot += float(loss) * len(b)
        p = predict_proba(model, Xva_s)
        thr, m = best_threshold(p, yva)
        log(f"epoch {ep + 1:02d} loss={tot / len(idx):.4f} val_f1={m['f1']:.3f} P={m['precision']:.2f} R={m['recall']:.2f} thr={thr:.2f}")
        if m["f1"] > best_f1:
            best_f1, best_thr = m["f1"], thr
            best_state = {k: v.clone() for k, v in model.state_dict().items()}
    model.load_state_dict(best_state)
    p = predict_proba(model, Xva_s)
    thr, m = best_threshold(p, yva)
    info = {
        "architecture": "LSTM(2x48) + attention",
        "seq_len": SEQ_LEN,
        "features": ALL_FEATURES,
        "scaler": sc,
        "threshold": thr,
        "val": m,
        "val_positive_rate": float(yva.mean()),
        "n_train": int(len(ytr)),
        "n_val": int(len(yva)),
        "data": "synthétique (simulateur RAN Foresight)",
    }
    return model, info


def save(model: Predictor, info: dict, directory: Path = ARTIFACT_DIR) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    torch.save(model.state_dict(), directory / "model.pt")
    (directory / "model_info.json").write_text(json.dumps(info, indent=2))


def load(directory: Path = ARTIFACT_DIR):
    info = json.loads((directory / "model_info.json").read_text())
    model = Predictor()
    model.load_state_dict(torch.load(directory / "model.pt", map_location="cpu"))
    model.eval()
    return model, info


def integrated_gradients(model: Predictor, x: np.ndarray, steps: int = 32) -> np.ndarray:
    """Attribution (L, F) pour une fenêtre déjà normalisée x (L, F). Baseline = zéros (moyenne)."""
    model.eval()
    xt = torch.from_numpy(x).unsqueeze(0)
    base = torch.zeros_like(xt)
    base[:, :, len(FEATURES) :] = xt[:, :, len(FEATURES) :]  # le type de techno reste inchangé
    alphas = torch.linspace(0, 1, steps).view(-1, 1, 1)
    inp = (base + alphas * (xt - base)).requires_grad_(True)
    with torch.backends.cudnn.flags(enabled=False):
        model.train()  # cudnn RNN exige train() pour le backward ; dropout neutralisé ci-dessous
        for m in model.modules():
            if isinstance(m, nn.Dropout):
                m.eval()
        model.lstm.dropout = 0.0
        out = model(inp).sum()
        out.backward()
        model.lstm.dropout = 0.15
    model.eval()
    grads = inp.grad.mean(0)
    return ((xt - base)[0] * grads).detach().numpy()
