from conftest import register_login


def mk(client, auth, company="Acme", role="Backend", **kw):
    r = client.post("/applications", json={"company": company, "role": role, **kw}, headers=auth)
    assert r.status_code == 201, r.text
    return r.json()


def test_create_get_list(client, auth):
    a = mk(client, auth, url="https://acme.example/jobs/1")
    assert a["status"] == "saved" and a["link_alive"] is None
    d = client.get(f"/applications/{a['id']}", headers=auth).json()
    assert [e["to_status"] for e in d["events"]] == ["saved"]
    page = client.get("/applications", headers=auth).json()
    assert page["total"] == 1 and page["items"][0]["id"] == a["id"]


def test_duplicate_company_role(client, auth):
    mk(client, auth)
    assert client.post("/applications", json={"company": "Acme", "role": "Backend"}, headers=auth).status_code == 409


def test_validation(client, auth):
    for bad in ({"company": "  ", "role": "x"}, {"company": "a", "role": "b", "url": "ftp://x"}, {"company": "a"}):
        assert client.post("/applications", json=bad, headers=auth).status_code == 422


def test_status_machine_and_history(client, auth):
    a = mk(client, auth)
    url = f"/applications/{a['id']}"
    assert client.patch(url, json={"status": "offer"}, headers=auth).status_code == 422  # cannot skip
    for s in ("applied", "interview", "offer"):
        assert client.patch(url, json={"status": s}, headers=auth).status_code == 200
    d = client.get(url, headers=auth).json()
    assert [(e["from_status"], e["to_status"]) for e in d["events"]] == [(None, "saved"), ("saved", "applied"), ("applied", "interview"), ("interview", "offer")]
    assert client.patch(url, json={"status": "rejected"}, headers=auth).status_code == 200
    r = client.patch(url, json={"status": "applied"}, headers=auth)  # final
    assert r.status_code == 422 and "final" in r.json()["detail"]


def test_same_status_is_noop(client, auth):
    a = mk(client, auth)
    client.patch(f"/applications/{a['id']}", json={"status": "saved"}, headers=auth)
    assert len(client.get(f"/applications/{a['id']}", headers=auth).json()["events"]) == 1


def test_filter_search_pagination(client, auth):
    for i in range(5):
        mk(client, auth, company=f"Co{i}", role="Dev" if i % 2 else "Ops")
    client.patch("/applications/1", json={"status": "applied"}, headers=auth)
    assert client.get("/applications?status=applied", headers=auth).json()["total"] == 1
    assert client.get("/applications?q=ops", headers=auth).json()["total"] == 3
    p = client.get("/applications?limit=2&offset=4", headers=auth).json()
    assert p["total"] == 5 and len(p["items"]) == 1
    assert client.get("/applications?limit=1000", headers=auth).status_code == 422
    assert client.get("/applications?status=bogus", headers=auth).status_code == 422


def test_users_cannot_see_or_touch_each_others_data(client, auth):
    a = mk(client, auth)
    other = register_login(client, "b@example.com")
    h2 = {"Authorization": f"Bearer {other['access_token']}"}
    url = f"/applications/{a['id']}"
    assert client.get(url, headers=h2).status_code == 404
    assert client.patch(url, json={"notes": "x"}, headers=h2).status_code == 404
    assert client.delete(url, headers=h2).status_code == 404
    assert client.get("/applications", headers=h2).json()["total"] == 0
    assert client.get(url, headers=auth).status_code == 200


def test_url_change_resets_link_state_and_delete(client, auth):
    a = mk(client, auth, url="https://x.example/1")
    r = client.patch(f"/applications/{a['id']}", json={"url": "https://x.example/2"}, headers=auth)
    assert r.json()["link_alive"] is None
    assert client.delete(f"/applications/{a['id']}", headers=auth).status_code == 204
    assert client.get(f"/applications/{a['id']}", headers=auth).status_code == 404
