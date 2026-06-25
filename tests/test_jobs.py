import json
from datetime import timedelta

from conftest import make_client, register_login
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.models import Job, now
from app.worker import claim_next, run_one

CSV = "company,role,url,notes\nAcme,Backend,https://acme.example/1,first\nBeta,SRE,,\nAcme,Backend,https://dup.example,dup\n,NoCompany,,\nGamma,Dev,ftp://bad,\n"


def drain(app):
    n = 0
    with app.state.session_factory() as s:
        while run_one(s, app.state.settings, app.state.fetcher if hasattr(app.state, "fetcher") else (lambda u: True)):
            n += 1
    return n


def test_csv_import_job(app):
    with TestClient(app) as c:
        h = {"Authorization": f"Bearer {register_login(c)['access_token']}"}
        r = c.post("/jobs", json={"kind": "csv_import", "csv": CSV}, headers=h)
        assert r.status_code == 202 and r.json()["status"] == "queued"
        assert drain(app) == 1
        j = c.get(f"/jobs/{r.json()['id']}", headers=h).json()
        assert j["status"] == "done"
        assert json.loads(j["result"]) == {"created": 2, "skipped_duplicates": 1, "rejected_rows": 2}
        assert c.get("/applications", headers=h).json()["total"] == 2


def test_csv_without_required_columns_fails_permanently(app):
    with TestClient(app) as c:
        h = {"Authorization": f"Bearer {register_login(c)['access_token']}"}
        jid = c.post("/jobs", json={"kind": "csv_import", "csv": "a,b\n1,2\n"}, headers=h).json()["id"]
        drain(app)
        j = c.get(f"/jobs/{jid}", headers=h).json()
        assert j["status"] == "failed" and j["attempts"] == 1 and "company and role" in j["error"]


def test_link_check_uses_fetcher(client):
    calls = []

    def fetch(url):
        calls.append(url)
        return "dead" not in url

    app = make_client(fetch)
    with TestClient(app) as c:
        h = {"Authorization": f"Bearer {register_login(c)['access_token']}"}
        c.post("/applications", json={"company": "A", "role": "r", "url": "https://ok.example"}, headers=h)
        c.post("/applications", json={"company": "B", "role": "r", "url": "https://dead.example"}, headers=h)
        c.post("/jobs", json={"kind": "link_check"}, headers=h)
        with app.state.session_factory() as s:
            assert run_one(s, app.state.settings, fetch)
        items = {i["company"]: i["link_alive"] for i in c.get("/applications", headers=h).json()["items"]}
        assert items == {"A": True, "B": False} and len(calls) == 2


def test_failing_job_retries_with_backoff_then_fails():
    def boom(url):
        raise RuntimeError("network down")

    app = make_client(boom, job_max_attempts=3, job_backoff_seconds=30)
    with TestClient(app) as c:
        h = {"Authorization": f"Bearer {register_login(c)['access_token']}"}
        c.post("/applications", json={"company": "A", "role": "r", "url": "https://x.example"}, headers=h)
        jid = c.post("/jobs", json={"kind": "link_check"}, headers=h).json()["id"]
        sf, st = app.state.session_factory, app.state.settings
        with sf() as s:
            assert run_one(s, st, boom)
            j = s.get(Job, jid)
            assert (j.status, j.attempts) == ("queued", 1)
            assert timedelta(seconds=25) < j.run_at.replace(tzinfo=now().tzinfo) - now() < timedelta(seconds=35)
            assert not run_one(s, st, boom)  # not due yet
            for expected in (2, 3):
                j.run_at = now() - timedelta(seconds=1)
                s.commit()
                assert run_one(s, st, boom)
                s.refresh(j)
                assert j.attempts == expected
            assert j.status == "failed" and "network down" in j.error
        assert c.get(f"/jobs/{jid}", headers=h).json()["status"] == "failed"


def test_claim_is_exclusive(app):
    with TestClient(app) as c:
        h = {"Authorization": f"Bearer {register_login(c)['access_token']}"}
        c.post("/jobs", json={"kind": "csv_import", "csv": CSV}, headers=h)
        with app.state.session_factory() as s1, app.state.session_factory() as s2:
            a = claim_next(s1)
            b = claim_next(s2)
            assert a is not None and b is None


def test_jobs_are_private(app):
    with TestClient(app) as c:
        h1 = {"Authorization": f"Bearer {register_login(c)['access_token']}"}
        h2 = {"Authorization": f"Bearer {register_login(c, 'b@example.com')['access_token']}"}
        jid = c.post("/jobs", json={"kind": "csv_import", "csv": CSV}, headers=h1).json()["id"]
        assert c.get(f"/jobs/{jid}", headers=h2).status_code == 404
        assert c.get("/jobs", headers=h2).json() == []


def test_job_input_validation(client, auth):
    assert client.post("/jobs", json={"kind": "csv_import"}, headers=auth).status_code == 422
    assert client.post("/jobs", json={"kind": "mine_bitcoin"}, headers=auth).status_code == 422
