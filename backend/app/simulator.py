"""Simulateur de KPIs RAN multi-technologies (4G / 5G / 6G pilote).

Chaque cellule produit une série horaire de 7 KPIs avec cycle journalier,
bruit à queue lourde et glitches capteurs. Quatre familles d'évènements
injectent des pannes :

* ``gradual``       dégradation progressive (CPU, température, signal) puis panne
* ``sudden``        panne quasi sans préavis (volontairement difficile à prédire)
* ``site_power``    coupure d'alimentation d'un site (toutes ses cellules)
* ``site_backhaul`` saturation / coupure du transport d'un site

Les données sont synthétiques : elles servent à démontrer la chaîne complète
(collecte, modèle, explication, visualisation), pas à mesurer une performance réelle.

Created By Sabir MGALLES
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import datetime

import numpy as np
from scipy.signal import lfilter

from .topology import CELLS, Cell

FEATURES = [
    "traffic_gb",
    "drop_call_rate",
    "rsrp_dbm",
    "rsrq_db",
    "sinr_db",
    "cpu_load_pct",
    "temperature_c",
]
SEQ_LEN = 24
HORIZON_H = 6

BASE = {
    "4G": dict(traffic=18.0, drop=0.60, rsrp=-88.0, rsrq=-10.0, sinr=12.0, cpu=38.0, temp=40.0),
    "5G": dict(traffic=46.0, drop=0.45, rsrp=-92.0, rsrq=-11.0, sinr=15.0, cpu=44.0, temp=44.0),
    "6G": dict(traffic=85.0, drop=0.35, rsrp=-98.0, rsrq=-12.0, sinr=18.0, cpu=52.0, temp=50.0),
}


@dataclass
class Event:
    kind: str  # gradual | sudden | site_power | site_backhaul
    scope: str  # cell | site
    target: str  # cell id ou site id
    failure: int  # heure (index) où la panne démarre
    precursor: int  # durée du préavis (heures)
    outage: int  # durée de la panne (heures)
    recovery: int = 3  # remontée progressive après réparation


@dataclass
class World:
    start: datetime
    n: int
    cells: list[Cell]
    X: np.ndarray  # (C, N, F) float32
    y: np.ndarray  # (C, N) uint8 : panne dans les HORIZON_H prochaines heures
    down: np.ndarray  # (C, N) bool : cellule en panne (vérité terrain simulée)
    events: list[Event] = field(default_factory=list)


def _shape(hour_local: np.ndarray) -> np.ndarray:
    h = hour_local.astype(float)
    return (
        0.30
        + 0.45 * np.exp(-(((h - 21) / 3.2) ** 2))
        + 0.25 * np.exp(-(((h - 13) / 3.0) ** 2))
        + 0.12 * np.exp(-(((h - 9) / 2.5) ** 2))
    )


def _heavy(rng: np.random.Generator, scale: float, n: int) -> np.ndarray:
    return rng.standard_t(4, n) * scale / math.sqrt(2)


def _glitches(rng: np.random.Generator, n: int, amp: float, rate: float = 0.004) -> np.ndarray:
    mask = rng.random(n) < rate
    return mask * rng.choice([-1.0, 1.0], n) * amp * rng.uniform(0.6, 1.0, n)


def _base_arrays(rng: np.random.Generator, cell: Cell, shape: np.ndarray, n: int) -> dict[str, np.ndarray]:
    b = BASE[cell.tech]
    traffic_f = float(np.exp(rng.normal(0, 0.25)))
    rsrp_off = rng.normal(0, 3.0)
    sinr_off = rng.normal(0, 1.5)
    cpu_off = rng.normal(0, 4.0)
    temp_off = rng.normal(0, 2.5)

    traffic = b["traffic"] * traffic_f * (0.35 + 0.65 * shape) * (1 + 0.07 * rng.normal(0, 1, n)) + _heavy(rng, 0.8, n)
    drop = b["drop"] * (1 + 0.25 * shape) + np.abs(_heavy(rng, 0.07, n))
    rsrp = b["rsrp"] + rsrp_off + _heavy(rng, 1.3, n) + _glitches(rng, n, 8)
    rsrq = b["rsrq"] - 1.5 * (shape - 0.5) + _heavy(rng, 0.7, n)
    sinr = b["sinr"] + sinr_off - 3.0 * (shape - 0.5) + _heavy(rng, 1.0, n)
    cpu = b["cpu"] + cpu_off + 22.0 * (shape - 0.3) + _heavy(rng, 2.2, n) + _glitches(rng, n, 18, 0.006)
    temp_raw = b["temp"] + temp_off + 7.0 * (shape - 0.3) + _heavy(rng, 0.9, n)
    temp = lfilter([0.35], [1, -0.65], temp_raw - temp_raw[0]) + temp_raw[0]
    return dict(traffic=traffic, drop=drop, rsrp=rsrp, rsrq=rsrq, sinr=sinr, cpu=cpu, temp=temp)


def _degrade(a: dict[str, np.ndarray], start: int, length: int, rng: np.random.Generator, weights: dict[str, float]) -> None:
    n = a["traffic"].shape[0]
    if length <= 0 or start >= n:
        return
    s = max(0, start)
    e = min(n, start + length)
    i = np.arange(s, e)
    r = ((i - start + 1) / length) ** 2
    amp = dict(
        cpu=rng.uniform(25, 40),
        temp=rng.uniform(12, 22),
        rsrp=rng.uniform(6, 12),
        rsrq=rng.uniform(3, 6),
        sinr=rng.uniform(4, 9),
        drop=rng.uniform(2, 7),
    )
    w = lambda k: weights.get(k, 1.0)  # noqa: E731
    a["cpu"][s:e] += r * amp["cpu"] * w("cpu")
    a["temp"][s:e] += r * amp["temp"] * w("temp")
    a["rsrp"][s:e] -= r * amp["rsrp"] * w("rsrp")
    a["rsrq"][s:e] -= r * amp["rsrq"] * w("rsrq")
    a["sinr"][s:e] -= r * amp["sinr"] * w("sinr")
    a["drop"][s:e] += r * amp["drop"] * w("drop")
    a["traffic"][s:e] *= 1 - r * 0.35 * w("traffic")


def _outage(a: dict[str, np.ndarray], down: np.ndarray, f: int, dur: int, rec: int) -> None:
    n = a["traffic"].shape[0]
    if f >= n:
        return
    total = dur + rec
    e = min(n, f + total)
    w = np.concatenate([np.ones(dur), 1 - (np.arange(1, rec + 1) / rec)])[: e - f]
    sl = slice(f, e)
    a["traffic"][sl] *= 1 - 0.97 * w
    a["drop"][sl] += 25 * w
    a["rsrp"][sl] -= 22 * w
    a["rsrq"][sl] -= 8 * w
    a["sinr"][sl] -= 14 * w
    a["cpu"][sl] = a["cpu"][sl] * (1 - 0.8 * w) + 5 * w
    a["temp"][sl] -= 12 * w
    down[f : min(n, f + dur)] = True


def random_events(rng: np.random.Generator, n: int, rate_cell_per_day: float, rate_site_per_day: float) -> list[Event]:
    from .topology import SITES

    events: list[Event] = []
    margin = 30
    days = n / 24
    last_failure: dict[str, int] = {}

    def ok(target: str, f: int) -> bool:
        return abs(f - last_failure.get(target, -10_000)) > 60

    for c in CELLS:
        for _ in range(rng.poisson(rate_cell_per_day * days)):
            kind = "gradual" if rng.random() < 0.6 else "sudden"
            pre = int(rng.integers(12, 30)) if kind == "gradual" else int(rng.integers(0, 3))
            f = int(rng.integers(pre + margin, n - 12))
            if not ok(c.id, f):
                continue
            last_failure[c.id] = f
            events.append(Event(kind, "cell", c.id, f, pre, int(rng.integers(2, 6))))
    for s in SITES:
        for _ in range(rng.poisson(rate_site_per_day * days)):
            kind = "site_power" if rng.random() < 0.5 else "site_backhaul"
            pre = int(rng.integers(4, 9)) if kind == "site_power" else int(rng.integers(8, 15))
            if kind == "site_power" and rng.random() < 0.4:
                pre = 0
            f = int(rng.integers(pre + margin, n - 12))
            if not ok("site:" + s["id"], f):
                continue
            last_failure["site:" + s["id"]] = f
            events.append(Event(kind, "site", s["id"], f, pre, int(rng.integers(2, 5))))
    return events


def generate_world(
    seed: int,
    n_hours: int,
    start: datetime,
    scripted: list[Event] | None = None,
    rate_cell_per_day: float = 1 / 12,
    rate_site_per_day: float = 1 / 30,
) -> World:
    rng = np.random.default_rng(seed)
    hour_local = (start.hour + 1 + np.arange(n_hours)) % 24
    shape = _shape(hour_local)

    arrays = [_base_arrays(rng, c, shape, n_hours) for c in CELLS]
    down = np.zeros((len(CELLS), n_hours), dtype=bool)
    y = np.zeros((len(CELLS), n_hours), dtype=np.uint8)

    ev_rng = np.random.default_rng(seed + 10_000)
    events = list(scripted or []) + random_events(ev_rng, n_hours, rate_cell_per_day, rate_site_per_day)

    cell_idx = {c.id: i for i, c in enumerate(CELLS)}
    site_cells: dict[str, list[int]] = {}
    for i, c in enumerate(CELLS):
        site_cells.setdefault(c.site_id, []).append(i)

    for ev in events:
        targets = [cell_idx[ev.target]] if ev.scope == "cell" else site_cells[ev.target]
        for ci in targets:
            a = arrays[ci]
            local = np.random.default_rng(seed * 7919 + ci * 31 + ev.failure)
            if ev.kind == "gradual":
                _degrade(a, ev.failure - ev.precursor, ev.precursor, local, {})
            elif ev.kind == "sudden":
                _degrade(a, ev.failure - ev.precursor, ev.precursor, local, {k: 0.25 for k in ("cpu", "temp", "rsrp", "rsrq", "sinr", "drop", "traffic")})
            elif ev.kind == "site_power":
                _degrade(a, ev.failure - ev.precursor, ev.precursor, local, {"cpu": 0.2, "temp": 0.1, "rsrp": 0.9, "rsrq": 0.7, "sinr": 0.8, "drop": 0.5, "traffic": 0.4})
            elif ev.kind == "site_backhaul":
                _degrade(a, ev.failure - ev.precursor, ev.precursor, local, {"cpu": 0.3, "temp": 0.1, "rsrp": 0.05, "rsrq": 0.2, "sinr": 0.2, "drop": 1.4, "traffic": 1.6})
            _outage(a, down[ci], ev.failure, ev.outage, ev.recovery) if False else _outage(a, down[ci], ev.failure, ev.outage, ev.recovery)
            lo = max(0, ev.failure - HORIZON_H)
            if ev.failure < n_hours:
                y[ci, lo : ev.failure] = 1

    X = np.zeros((len(CELLS), n_hours, len(FEATURES)), dtype=np.float32)
    for ci, a in enumerate(arrays):
        X[ci, :, 0] = np.clip(a["traffic"], 0, None)
        X[ci, :, 1] = np.clip(a["drop"], 0, 100)
        X[ci, :, 2] = np.clip(a["rsrp"], -140, -40)
        X[ci, :, 3] = np.clip(a["rsrq"], -30, -3)
        X[ci, :, 4] = np.clip(a["sinr"], -20, 40)
        X[ci, :, 5] = np.clip(a["cpu"], 0, 100)
        X[ci, :, 6] = np.clip(a["temp"], 15, 95)

    return World(start=start, n=n_hours, cells=list(CELLS), X=X, y=y, down=down, events=events)
