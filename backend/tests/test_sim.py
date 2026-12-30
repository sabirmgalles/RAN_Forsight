from datetime import datetime, timezone
import numpy as np
from app.simulator import generate_world

S = datetime(2026, 1, 1, tzinfo=timezone.utc)

def test_deterministic():
    a, b = generate_world(3, 200, S), generate_world(3, 200, S)
    assert np.array_equal(a.X, b.X)

def test_labels_precede_outages():
    w = generate_world(5, 300, S, rate_cell_per_day=1 / 6)
    assert w.y.sum() > 0 and w.down.sum() > 0
    ci, t = np.argwhere(w.y == 1)[0]
    assert w.down[ci, t : t + 8].any()

def test_kpi_ranges():
    w = generate_world(9, 200, S)
    assert w.X[:, :, 2].max() <= -40 and w.X[:, :, 5].min() >= 0 and w.X[:, :, 5].max() <= 100
