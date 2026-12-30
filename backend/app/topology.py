"""Topologie RAN du Grand Tunis : sites géolocalisés, cellules 4G / 5G / 6G.

Les sites et leurs coordonnées sont des repères géographiques réels (quartiers,
aéroport, lac) ; les équipements, bandes et azimuts sont fictifs (démonstration).
Le 6G est modélisé comme un pilote expérimental (bande FR3), pas comme un
service commercial.

Created By Sabir MGALLES
"""

from __future__ import annotations

import math
from dataclasses import dataclass

TECHS = ("4G", "5G", "6G")

TECH_META = {
    "4G": {"label": "4G LTE", "node": "eNodeB", "band": "B3 · 1800 MHz", "radius_m": 1800, "azimuth_offset": 0},
    "5G": {"label": "5G NR", "node": "gNodeB", "band": "n78 · 3,5 GHz", "radius_m": 1000, "azimuth_offset": 18},
    "6G": {"label": "6G pilote", "node": "6G-NB pilote", "band": "FR3 · 14 GHz", "radius_m": 520, "azimuth_offset": 36},
}

SECTOR_AZIMUTHS = (30, 150, 270)

SITES = [
    {"id": "TUN", "name": "Tunis Centre", "lat": 36.8065, "lon": 10.1815, "techs": ("4G", "5G", "6G")},
    {"id": "CAR", "name": "Carthage", "lat": 36.8528, "lon": 10.3233, "techs": ("4G", "5G", "6G")},
    {"id": "MRS", "name": "La Marsa", "lat": 36.8782, "lon": 10.3247, "techs": ("4G", "5G")},
    {"id": "SBS", "name": "Sidi Bou Saïd", "lat": 36.8702, "lon": 10.3414, "techs": ("4G", "5G")},
    {"id": "GLT", "name": "La Goulette", "lat": 36.8183, "lon": 10.3050, "techs": ("4G",)},
    {"id": "LAC", "name": "Berges du Lac", "lat": 36.8340, "lon": 10.2380, "techs": ("4G", "5G", "6G")},
    {"id": "ARI", "name": "Ariana", "lat": 36.8625, "lon": 10.1956, "techs": ("4G", "5G")},
    {"id": "BNA", "name": "Ben Arous", "lat": 36.7531, "lon": 10.2189, "techs": ("4G", "5G")},
    {"id": "MNB", "name": "La Manouba", "lat": 36.8101, "lon": 10.0863, "techs": ("4G",)},
    {"id": "RDS", "name": "Radès", "lat": 36.7686, "lon": 10.2750, "techs": ("4G",)},
    {"id": "MNZ", "name": "El Menzah", "lat": 36.8420, "lon": 10.1830, "techs": ("4G", "5G")},
    {"id": "BRD", "name": "Le Bardo", "lat": 36.8092, "lon": 10.1409, "techs": ("4G",)},
    {"id": "AIR", "name": "Aéroport Tunis-Carthage", "lat": 36.8510, "lon": 10.2272, "techs": ("4G", "5G", "6G")},
    {"id": "HLF", "name": "Hammam Lif", "lat": 36.7300, "lon": 10.3350, "techs": ("4G",)},
    {"id": "EZR", "name": "Ezzahra", "lat": 36.7437, "lon": 10.3069, "techs": ("4G", "5G")},
    {"id": "RAO", "name": "Raoued", "lat": 36.9239, "lon": 10.1819, "techs": ("4G",)},
    {"id": "NSR", "name": "Ennasr", "lat": 36.8480, "lon": 10.1620, "techs": ("4G", "5G")},
    {"id": "MGR", "name": "Mégrine", "lat": 36.7690, "lon": 10.2330, "techs": ("4G",)},
]

SITE_BY_ID = {s["id"]: s for s in SITES}


@dataclass(frozen=True)
class Cell:
    id: str
    site_id: str
    tech: str
    sector: int
    azimuth: int
    radius_m: int
    band: str
    node: str


def _build_cells() -> list[Cell]:
    cells: list[Cell] = []
    for site in SITES:
        for tech in site["techs"]:
            meta = TECH_META[tech]
            for k, az in enumerate(SECTOR_AZIMUTHS, start=1):
                cells.append(
                    Cell(
                        id=f"{site['id']}-{tech}-S{k}",
                        site_id=site["id"],
                        tech=tech,
                        sector=k,
                        azimuth=(az + meta["azimuth_offset"]) % 360,
                        radius_m=meta["radius_m"],
                        band=meta["band"],
                        node=meta["node"],
                    )
                )
    return cells


CELLS: list[Cell] = _build_cells()
CELL_INDEX = {c.id: i for i, c in enumerate(CELLS)}
CELL_IDS = [c.id for c in CELLS]


def _haversine_km(a: dict, b: dict) -> float:
    r = 6371.0
    p1, p2 = math.radians(a["lat"]), math.radians(b["lat"])
    dphi = p2 - p1
    dl = math.radians(b["lon"] - a["lon"])
    h = math.sin(dphi / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(h))


def backhaul_links(k: int = 2) -> list[tuple[str, str]]:
    """Liaisons de transport indicatives : chaque site vers ses k plus proches voisins."""
    pairs: set[tuple[str, str]] = set()
    for s in SITES:
        others = sorted((o for o in SITES if o["id"] != s["id"]), key=lambda o: _haversine_km(s, o))
        for o in others[:k]:
            pairs.add(tuple(sorted((s["id"], o["id"]))))
    return sorted(pairs)
