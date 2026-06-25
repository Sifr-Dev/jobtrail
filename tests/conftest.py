import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config import Settings  # noqa: E402
from app.db import Base  # noqa: E402
from app.main import create_app  # noqa: E402

PW = "correct horse battery"


def make_client(fetcher=lambda url: True, **over):
    settings = Settings(database_url="sqlite://", secret_key="test-secret-test-secret-test-secret-1234", run_worker=False, **over)
    app = create_app(settings, fetcher)
    Base.metadata.create_all(app.state.engine)
    return app


@pytest.fixture
def app():
    return make_client()


@pytest.fixture
def client(app):
    with TestClient(app) as c:
        yield c


def register_login(client, email="a@example.com", pw=PW):
    r = client.post("/auth/register", json={"email": email, "password": pw})
    assert r.status_code == 201, r.text
    r = client.post("/auth/login", json={"email": email, "password": pw})
    assert r.status_code == 200, r.text
    return r.json()


@pytest.fixture
def auth(client):
    tok = register_login(client)
    return {"Authorization": f"Bearer {tok['access_token']}"}
