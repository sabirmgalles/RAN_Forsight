"""Entraîne le modèle RAN Foresight 4D sur des mondes simulés (seeds distincts du monde « live »).

Created By Sabir MGALLES
"""

import sys
from datetime import datetime, timezone

from app import model as M
from app.simulator import generate_world

START = datetime(2026, 1, 1, tzinfo=timezone.utc)


def main(epochs: int = 12, hours: int = 24 * 40):
    train = [generate_world(s, hours, START, rate_cell_per_day=1 / 8) for s in (101, 102, 103)]
    val = [generate_world(s, hours, START, rate_cell_per_day=1 / 8) for s in (201,)]
    print("positifs train:", sum(int(w.y.sum()) for w in train), "val:", sum(int(w.y.sum()) for w in val))
    model, info = M.train_model(train, val, epochs=epochs)
    M.save(model, info)
    v = info["val"]
    print(f"\nModèle sauvegardé. seuil={info['threshold']:.2f}  precision={v['precision']:.2f}  recall={v['recall']:.2f}  F1={v['f1']:.2f}")


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 12)
