import os, tempfile, pytest
os.environ["DATABASE_URL"] = f"sqlite:///{tempfile.mkdtemp()}/t.db"
os.environ["NS_ADMIN_PASSWORD"] = "adminpw-test"
from fastapi.testclient import TestClient

@pytest.fixture(scope="session")
def client():
    from app.main import app
    with TestClient(app) as c:
        yield c

@pytest.fixture(scope="session")
def token(client):
    r = client.post("/api/auth/token", data={"username": "admin", "password": "adminpw-test"})
    return r.json()["access_token"]
