import time

import jwt
from conftest import PW, register_login

from app import security


def test_register_login_me(client):
    tok = register_login(client)
    r = client.get("/auth/me", headers={"Authorization": f"Bearer {tok['access_token']}"})
    assert r.status_code == 200 and r.json()["email"] == "a@example.com"


def test_duplicate_email_case_insensitive(client):
    register_login(client)
    r = client.post("/auth/register", json={"email": "A@Example.com", "password": PW})
    assert r.status_code == 409


def test_short_password_rejected(client):
    r = client.post("/auth/register", json={"email": "x@example.com", "password": "short"})
    assert r.status_code == 422


def test_wrong_password_and_unknown_user_look_the_same(client):
    register_login(client)
    a = client.post("/auth/login", json={"email": "a@example.com", "password": "wrong-password-1"})
    b = client.post("/auth/login", json={"email": "nobody@example.com", "password": "wrong-password-1"})
    assert a.status_code == b.status_code == 401 and a.json() == b.json()


def test_no_token_and_garbage_token(client):
    assert client.get("/applications").status_code == 401
    assert client.get("/applications", headers={"Authorization": "Bearer nope"}).status_code == 401


def test_expired_and_wrong_secret_tokens(client, app):
    secret = app.state.settings.secret_key
    expired = jwt.encode({"sub": "1", "exp": int(time.time()) - 10, "typ": "access"}, secret, algorithm="HS256")
    forged = jwt.encode({"sub": "1", "exp": int(time.time()) + 600, "typ": "access"}, "another-secret-another-secret-12345", algorithm="HS256")
    for t in (expired, forged):
        assert client.get("/auth/me", headers={"Authorization": f"Bearer {t}"}).status_code == 401


def test_alg_none_token_rejected(client):
    t = jwt.encode({"sub": "1", "exp": int(time.time()) + 600, "typ": "access"}, key=None, algorithm="none")
    assert client.get("/auth/me", headers={"Authorization": f"Bearer {t}"}).status_code == 401


def test_refresh_token_cannot_be_used_as_access(client):
    tok = register_login(client)
    assert client.get("/auth/me", headers={"Authorization": f"Bearer {tok['refresh_token']}"}).status_code == 401


def test_refresh_rotates_and_reuse_revokes_family(client):
    tok = register_login(client)
    r1 = client.post("/auth/refresh", json={"refresh_token": tok["refresh_token"]})
    assert r1.status_code == 200
    new = r1.json()
    assert new["refresh_token"] != tok["refresh_token"]
    # replaying the old token fails and kills the new one too
    assert client.post("/auth/refresh", json={"refresh_token": tok["refresh_token"]}).status_code == 401
    assert client.post("/auth/refresh", json={"refresh_token": new["refresh_token"]}).status_code == 401


def test_logout_revokes_refresh(client):
    tok = register_login(client)
    h = {"Authorization": f"Bearer {tok['access_token']}"}
    assert client.post("/auth/logout", json={"refresh_token": tok["refresh_token"]}, headers=h).status_code == 204
    assert client.post("/auth/refresh", json={"refresh_token": tok["refresh_token"]}).status_code == 401


def test_passwords_are_hashed():
    h = security.hash_password(PW)
    assert PW not in h and h.startswith("$argon2")
    assert security.verify_password(PW, h) and not security.verify_password("x", h)
