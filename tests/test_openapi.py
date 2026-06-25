import json
from pathlib import Path

from conftest import make_client

SNAPSHOT = Path(__file__).resolve().parent.parent / "docs" / "openapi.json"


def test_openapi_matches_committed_snapshot():
    spec = make_client().openapi()
    assert json.loads(SNAPSHOT.read_text()) == json.loads(json.dumps(spec)), "API changed: run python scripts/export_openapi.py and review the diff"


def test_every_operation_is_documented_and_protected():
    spec = make_client().openapi()
    public = {("/auth/register", "post"), ("/auth/login", "post"), ("/auth/refresh", "post"), ("/health", "get")}
    for path, ops in spec["paths"].items():
        for method, op in ops.items():
            assert op.get("tags"), f"{method} {path} has no tag"
            if (path, method) not in public:
                assert op.get("security"), f"{method} {path} is not marked as needing auth"


def test_docs_page_served(client):
    assert client.get("/docs").status_code == 200
    assert client.get("/health").json()["status"] == "ok"
