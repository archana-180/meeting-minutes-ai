import os
import tempfile
from pathlib import Path

_tmp = tempfile.mkdtemp(prefix="mm_test_")
os.environ["DATABASE_URL"] = f"sqlite:///{Path(_tmp) / 'test.db'}"
os.environ["STORAGE_DIR"] = str(Path(_tmp) / "storage")
os.environ["HF_HOME"] = str(Path(_tmp) / "models")
os.environ["SECRET_KEY"] = "test-secret"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402


@pytest.fixture(scope="session")
def client():
    from backend.main import app

    with TestClient(app) as c:
        yield c


@pytest.fixture()
def queued(monkeypatch):
    calls = []
    monkeypatch.setattr("backend.routers.meetings.enqueue_processing", lambda mid, jid: calls.append((mid, jid)) or "task-1")
    return calls


@pytest.fixture(scope="session")
def auth(client):
    client.post("/api/auth/register", json={"email": "a@b.co", "full_name": "Ann", "password": "secret1"})
    tok = client.post("/api/auth/login", data={"username": "a@b.co", "password": "secret1"}).json()["access_token"]
    return {"Authorization": f"Bearer {tok}"}
