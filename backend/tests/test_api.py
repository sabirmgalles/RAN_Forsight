from app.topology import CELLS, TECHS


def test_topology_has_three_techs(client):
    d = client.get("/api/topology").json()
    assert {c["tech"] for c in d["cells"]} == set(TECHS)
    assert len(d["cells"]) == len(CELLS) and d["signature"] == "Created By Sabir MGALLES"


def test_auth_flow(client, token):
    assert client.post("/api/simulate/advance").status_code == 401
    assert client.post("/api/auth/token", data={"username": "admin", "password": "bad"}).status_code == 401
    assert client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"}).json()["role"] == "admin"


def test_operator_cannot_reset(client):
    t = client.post("/api/auth/token", data={"username": "operator", "password": "operator123"}).json()["access_token"]
    assert client.post("/api/simulate/reset", headers={"Authorization": f"Bearer {t}"}).status_code == 403


def test_snapshot_and_overview(client):
    s = client.get("/api/snapshot").json()
    assert len(s["cells"]) == len(CELLS) and all(0 <= c["probability"] <= 1 for c in s["cells"])
    o = client.get("/api/overview").json()
    assert set(o["techs"]) == set(TECHS) and o["pilot_6g"] is True


def test_timeline_no_future(client):
    d = client.get("/api/timeline?hours=24").json()
    assert d["now"] == d["start_t"] + len(d["ts"]) - 1
    assert len(d["probs"]) == len(CELLS) and len(d["probs"][0]) == len(d["ts"])


def test_prediction_explained(client):
    r = client.get("/api/cells/LAC-5G-S2/prediction").json()
    assert len(r["factors"]) == 7 and len(r["attention"]) == 24 and r["action"]
    assert abs(sum(f["share"] for f in r["factors"]) - 1) < 0.01


def test_unknown_cell(client):
    assert client.get("/api/cells/NOPE").status_code == 404


def test_advance_persists_and_creates_alarms(client, token):
    h = {"Authorization": f"Bearer {token}"}
    before = client.get("/api/snapshot").json()["now"]
    r = client.post("/api/simulate/advance?hours=12", headers=h).json()
    assert r["now"] == before + 12
    assert client.get("/api/snapshot").json()["now"] == before + 12
    assert isinstance(client.get("/api/alarms").json(), list)


def test_scripted_degradation_is_detected(client):
    d = client.get("/api/timeline?hours=168").json()
    ci = d["cell_ids"].index("TUN-4G-S3")
    assert max(d["probs"][ci]) >= d["threshold"]
