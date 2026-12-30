"""RAN Foresight 4D — API de maintenance prédictive RAN 4G / 5G / 6G.

Created By Sabir MGALLES
"""

from __future__ import annotations

import os
import threading
from pathlib import Path
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone

import numpy as np
from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import select

from . import PRODUCT_NAME, SIGNATURE, __version__
from . import auth, db
from . import model as M
from .simulator import FEATURES, SEQ_LEN, Event, generate_world
from .topology import CELL_INDEX, CELLS, SITES, SITE_BY_ID, TECH_META, TECHS, backhaul_links

N_HOURS = 24 * 14
INITIAL_NOW = 254
WORLD_SEED = 7
START = datetime(2026, 12, 1, tzinfo=timezone.utc)

SCRIPTED = [
    Event("gradual", "cell", "LAC-5G-S2", 262, 24, 4),
    Event("gradual", "cell", "CAR-6G-S1", 258, 22, 4),
    Event("site_power", "site", "MRS", 252, 7, 3),
    Event("site_backhaul", "site", "AIR", 266, 12, 3),
    Event("gradual", "cell", "TUN-4G-S3", 255, 20, 3),
]

FEATURE_LABELS = {
    "traffic_gb": "Trafic",
    "drop_call_rate": "Drop call rate",
    "rsrp_dbm": "RSRP",
    "rsrq_db": "RSRQ",
    "sinr_db": "SINR",
    "cpu_load_pct": "Charge CPU",
    "temperature_c": "Température",
}

ACTIONS = {
    "power": "Vérifier l'alimentation et les batteries du site ; envoyer une équipe énergie.",
    "backhaul": "Contrôler la liaison de transport (fibre / micro-ondes) et la capacité du backhaul.",
    "thermal": "Inspecter la ventilation et la climatisation ; planifier un remplacement préventif du module radio.",
    "radio": "Contrôler antenne, câbles RF et alignement ; lancer un diagnostic VSWR à distance.",
    "default": "Planifier une inspection à distance, puis une intervention terrain si la dérive persiste.",
}


class Engine:
    """Monde simulé + prédictions pré-calculées (chaque fenêtre n'utilise que le passé : pas de fuite)."""

    def __init__(self):
        self.lock = threading.Lock()
        self.world = generate_world(WORLD_SEED, N_HOURS, START, scripted=SCRIPTED, rate_cell_per_day=1 / 40, rate_site_per_day=1 / 100)
        self.model, self.info = M.load()
        self.thr = float(self.info["threshold"])
        self.P = self._all_probs()
        self._ig_cache: dict[tuple[int, int], dict] = {}

    def _all_probs(self) -> np.ndarray:
        P = np.zeros((len(CELLS), self.world.n), dtype=np.float32)
        X, _, meta = M.build_windows(self.world, SEQ_LEN - 1, self.world.n)
        Xs = M.scale(X, self.info["scaler"])
        p = M.predict_proba(self.model, Xs)
        P[meta[:, 0], meta[:, 1]] = p
        return P

    # niveaux de risque
    def level(self, p: float) -> str:
        crit = min(0.97, self.thr + 0.12)
        if p >= crit:
            return "CRITIQUE"
        if p >= self.thr:
            return "ELEVE"
        if p >= self.thr / 2:
            return "MODERE"
        return "NORMAL"


ENGINE: Engine | None = None


def eng() -> Engine:
    assert ENGINE is not None
    return ENGINE


def get_now() -> int:
    with db.SessionLocal() as s:
        row = s.get(db.SimState, 1)
        return row.now_idx if row else INITIAL_NOW


def set_now(v: int) -> None:
    with db.SessionLocal() as s:
        row = s.get(db.SimState, 1)
        if row:
            row.now_idx = v
        else:
            s.add(db.SimState(id=1, now_idx=v))
        s.commit()


def ts_of(t: int) -> datetime:
    return START + timedelta(hours=t)


def emit_alarms(t: int) -> int:
    """Crée les alarmes pour l'instant t (franchissement de seuil, début de panne)."""
    e = eng()
    n = 0
    with db.SessionLocal() as s:
        for ci, c in enumerate(CELLS):
            p, pp = float(e.P[ci, t]), float(e.P[ci, t - 1]) if t > 0 else 0.0
            if p >= e.thr > pp:
                s.add(db.Alarm(t_idx=t, ts=ts_of(t), cell_id=c.id, tech=c.tech, kind="PREDICTION", probability=p,
                               message=f"Risque de panne {p:.0%} dans les {6} prochaines heures"))
                n += 1
            if e.world.down[ci, t] and not e.world.down[ci, t - 1]:
                s.add(db.Alarm(t_idx=t, ts=ts_of(t), cell_id=c.id, tech=c.tech, kind="PANNE", probability=1.0,
                               message="Cellule hors service"))
                n += 1
        s.commit()
    return n


@asynccontextmanager
async def lifespan(app: FastAPI):
    global ENGINE
    db.init_db()
    auth.seed_users()
    ENGINE = Engine()
    with db.SessionLocal() as s:
        if not s.get(db.SimState, 1):
            s.add(db.SimState(id=1, now_idx=INITIAL_NOW))
            s.commit()
        has_alarms = s.scalar(select(db.Alarm.id).limit(1)) is not None
    if not has_alarms:
        for t in range(max(1, get_now() - 48), get_now() + 1):
            emit_alarms(t)
    yield


app = FastAPI(title=f"{PRODUCT_NAME} API", version=__version__, lifespan=lifespan,
              description=f"Maintenance prédictive RAN 4G/5G/6G. {SIGNATURE}.")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in os.getenv("NS_CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173").split(",")],
    allow_methods=["GET", "POST"],
    allow_headers=["Authorization", "Content-Type"],
)


# ---------- helpers ----------
def cell_state(ci: int, t: int) -> dict:
    e = eng()
    c = CELLS[ci]
    p = float(e.P[ci, t])
    k = e.world.X[ci, t]
    return {
        "id": c.id, "site_id": c.site_id, "tech": c.tech, "sector": c.sector,
        "probability": round(p, 4), "level": e.level(p), "down": bool(e.world.down[ci, t]),
        "kpis": {f: round(float(k[i]), 2) for i, f in enumerate(FEATURES)},
    }


def _site_status(states: list[dict]) -> dict:
    order = {"NORMAL": 0, "MODERE": 1, "ELEVE": 2, "CRITIQUE": 3}
    worst = max(states, key=lambda s: (s["down"], order[s["level"]], s["probability"]))
    return {"level": "PANNE" if worst["down"] else worst["level"], "probability": worst["probability"]}


# ---------- routes publiques ----------
@app.get("/api/health")
def health():
    return {"status": "ok", "product": PRODUCT_NAME, "version": __version__, "signature": SIGNATURE}


@app.post("/api/auth/token")
def login(form: OAuth2PasswordRequestForm = Depends()):
    u = auth.authenticate(form.username, form.password)
    if not u:
        raise HTTPException(401, "Identifiants incorrects")
    return {"access_token": auth.make_token(u.username, u.role), "token_type": "bearer", "role": u.role}


@app.get("/api/auth/me")
def me(user: dict = Depends(auth.current_user)):
    return user


@app.get("/api/topology")
def topology():
    return {
        "product": PRODUCT_NAME, "signature": SIGNATURE,
        "techs": {t: TECH_META[t] for t in TECHS},
        "sites": [{**s, "techs": list(s["techs"])} for s in SITES],
        "cells": [{"id": c.id, "site_id": c.site_id, "tech": c.tech, "sector": c.sector, "azimuth": c.azimuth,
                   "radius_m": c.radius_m, "band": c.band, "node": c.node} for c in CELLS],
        "links": backhaul_links(),
        "start": START.isoformat(), "n_hours": N_HOURS,
    }


@app.get("/api/snapshot")
def snapshot(t: int | None = Query(None)):
    """État de toutes les cellules et sites à l'instant t (par défaut : maintenant)."""
    now = get_now()
    t = now if t is None else max(SEQ_LEN, min(t, now))
    states = [cell_state(ci, t) for ci in range(len(CELLS))]
    by_site: dict[str, list[dict]] = {}
    for s in states:
        by_site.setdefault(s["site_id"], []).append(s)
    return {
        "t": t, "now": now, "ts": ts_of(t).isoformat(), "cells": states,
        "sites": {sid: _site_status(v) for sid, v in by_site.items()},
    }


@app.get("/api/timeline")
def timeline(hours: int = Query(48, ge=6, le=168)):
    """Probabilité par cellule pour chaque heure des `hours` dernières heures (4D). Sans fuite du futur."""
    e = eng()
    now = get_now()
    t0 = max(SEQ_LEN, now - hours + 1)
    ts = list(range(t0, now + 1))
    return {
        "start_t": t0, "now": now, "ts": [ts_of(t).isoformat() for t in ts],
        "cell_ids": [c.id for c in CELLS],
        "probs": [[round(float(e.P[ci, t]), 3) for t in ts] for ci in range(len(CELLS))],
        "down": [[int(e.world.down[ci, t]) for t in ts] for ci in range(len(CELLS))],
        "threshold": e.thr,
    }


@app.get("/api/overview")
def overview():
    e = eng()
    now = get_now()
    out = {}
    for tech in TECHS:
        idx = [i for i, c in enumerate(CELLS) if c.tech == tech]
        p = e.P[idx, now]
        lv = [e.level(float(x)) for x in p]
        down = e.world.down[idx, now]
        k = e.world.X[idx, now]
        out[tech] = {
            "cells": len(idx), "down": int(down.sum()),
            "critical": lv.count("CRITIQUE"), "high": lv.count("ELEVE"), "moderate": lv.count("MODERE"),
            "availability_pct": round(100 * (1 - float(down.mean())), 2),
            "avg_traffic_gb": round(float(k[:, 0].mean()), 1),
            "avg_drop_pct": round(float(k[:, 1].mean()), 2),
            "avg_sinr_db": round(float(k[:, 4].mean()), 1),
        }
    return {"now": now, "ts": ts_of(now).isoformat(), "techs": out, "pilot_6g": True}


@app.get("/api/cells/{cell_id}")
def cell_detail(cell_id: str, hours: int = Query(72, ge=6, le=168)):
    if cell_id not in CELL_INDEX:
        raise HTTPException(404, "Cellule inconnue")
    e = eng()
    ci = CELL_INDEX[cell_id]
    now = get_now()
    t0 = max(0, now - hours + 1)
    c = CELLS[ci]
    return {
        **cell_state(ci, now), "node": c.node, "band": c.band, "azimuth": c.azimuth,
        "site_name": SITE_BY_ID[c.site_id]["name"],
        "series": {
            "ts": [ts_of(t).isoformat() for t in range(t0, now + 1)],
            "probability": [round(float(e.P[ci, t]), 3) for t in range(t0, now + 1)],
            **{f: [round(float(v), 2) for v in e.world.X[ci, t0 : now + 1, i]] for i, f in enumerate(FEATURES)},
        },
    }


def _explain(ci: int, t: int) -> dict:
    e = eng()
    key = (ci, t)
    if key in e._ig_cache:
        return e._ig_cache[key]
    c = CELLS[ci]
    w = e.world.X[ci, t - SEQ_LEN + 1 : t + 1]
    x = np.concatenate([w, np.tile(M.tech_onehot(c.tech), (SEQ_LEN, 1))], axis=1)[None]
    xs = M.scale(x, e.info["scaler"])[0]
    with e.lock:
        attr = M.integrated_gradients(e.model, xs)
        with __import__("torch").no_grad():
            _, att = e.model(__import__("torch").from_numpy(xs).unsqueeze(0), return_attention=True)
    per_feat = attr[:, : len(FEATURES)].sum(0)
    total = float(np.abs(per_feat).sum()) + 1e-9
    base = e.world.X[:, max(0, t - 24 * 7) : max(1, t - 24), :]
    ref = base[[i for i, cc in enumerate(CELLS) if cc.tech == c.tech]].mean((0, 1))
    factors = []
    for i, f in enumerate(FEATURES):
        factors.append({
            "feature": f, "label": FEATURE_LABELS[f], "contribution": round(float(per_feat[i]), 4),
            "share": round(abs(float(per_feat[i])) / total, 3), "value": round(float(w[-1, i]), 2),
            "reference": round(float(ref[i]), 2),
            "direction": "hausse le risque" if per_feat[i] > 0 else "baisse le risque",
        })
    factors.sort(key=lambda d: -abs(d["contribution"]))
    hours_att = [round(float(v), 4) for v in att[0].numpy()]
    top = factors[0]["feature"] if factors else ""
    kind = "default"
    if top in ("temperature_c", "cpu_load_pct"):
        kind = "thermal"
    elif top in ("rsrp_dbm", "rsrq_db", "sinr_db"):
        kind = "radio"
    elif top in ("traffic_gb", "drop_call_rate"):
        kind = "backhaul"
    siblings = [i for i, cc in enumerate(CELLS) if cc.site_id == c.site_id and i != ci]
    if len(siblings) > 2 and sum(e.P[i, t] >= e.thr for i in siblings) >= max(2, len(siblings) // 2):
        kind = "power" if e.world.X[ci, t, 5] < 25 or top in ("rsrp_dbm", "sinr_db") else "backhaul"
    res = {"factors": factors, "attention": hours_att, "action": ACTIONS[kind], "method": "Integrated Gradients + attention LSTM"}
    e._ig_cache[key] = res
    return res


@app.get("/api/cells/{cell_id}/prediction")
def prediction(cell_id: str):
    if cell_id not in CELL_INDEX:
        raise HTTPException(404, "Cellule inconnue")
    e = eng()
    ci, now = CELL_INDEX[cell_id], get_now()
    p = float(e.P[ci, now])
    return {"cell_id": cell_id, "t": now, "ts": ts_of(now).isoformat(), "probability": round(p, 4), "level": e.level(p),
            "horizon_h": 6, "threshold": e.thr, **_explain(ci, now)}


@app.get("/api/alarms")
def alarms(limit: int = Query(40, ge=1, le=200)):
    now = get_now()
    with db.SessionLocal() as s:
        rows = s.scalars(select(db.Alarm).where(db.Alarm.t_idx <= now).order_by(db.Alarm.id.desc()).limit(limit)).all()
    return [{"id": r.id, "ts": r.ts.isoformat(), "cell_id": r.cell_id, "tech": r.tech, "kind": r.kind,
             "probability": round(r.probability, 3), "message": r.message} for r in rows]


@app.get("/api/model/info")
def model_info():
    i = eng().info
    return {"architecture": i["architecture"], "threshold": i["threshold"], "val": i["val"], "data": i["data"],
            "n_train": i["n_train"], "n_val": i["n_val"], "val_positive_rate": i["val_positive_rate"],
            "note": "Métriques mesurées sur données simulées ; à revalider sur des KPIs opérateur réels."}


# ---------- routes protégées ----------
@app.post("/api/simulate/advance")
def advance(hours: int = Query(1, ge=1, le=12), user: dict = Depends(auth.current_user)):
    now = get_now()
    new = min(now + hours, N_HOURS - 1)
    created = 0
    for t in range(now + 1, new + 1):
        created += emit_alarms(t)
    set_now(new)
    return {"now": new, "ts": ts_of(new).isoformat(), "new_alarms": created, "end_of_data": new >= N_HOURS - 1}


@app.post("/api/simulate/reset")
def reset(user: dict = Depends(auth.require_admin)):
    with db.SessionLocal() as s:
        s.query(db.Alarm).delete()
        s.commit()
    set_now(INITIAL_NOW)
    for t in range(INITIAL_NOW - 48, INITIAL_NOW + 1):
        emit_alarms(t)
    return {"now": INITIAL_NOW}


# ---------- frontend (mode « double-clic » : tout sur un seul port) ----------
from fastapi.staticfiles import StaticFiles  # noqa: E402

_DIST = Path(os.getenv("NS_FRONTEND_DIST", Path(__file__).resolve().parents[2] / "frontend" / "dist"))
if _DIST.is_dir():
    app.mount("/", StaticFiles(directory=_DIST, html=True), name="web")
