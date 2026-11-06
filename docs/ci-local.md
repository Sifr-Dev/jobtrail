# CI steps reproduced locally

The workflow in `.github/workflows/ci.yml` has not run on GitHub Actions. These are the same steps, run by hand on 2025-07-15 in a clean Ubuntu 24.04 root filesystem under bubblewrap, with Python 3.12.3 in a fresh virtual environment.

```
python3 -m venv /tmp/venv
/tmp/venv/bin/pip install -r requirements-dev.txt
/tmp/venv/bin/python -m pytest -q
DATABASE_URL=sqlite:////tmp/ci.db JOBTRAIL_SECRET_KEY=ci-only-secret-ci-only-secret-ci-only \
  /tmp/venv/bin/alembic upgrade head
DATABASE_URL=sqlite:////tmp/ci.db JOBTRAIL_SECRET_KEY=ci-only-secret-ci-only-secret-ci-only \
  /tmp/venv/bin/uvicorn app.main:create_app --factory --port 8000 &
curl -fsS localhost:8000/health
```

Output:

```
33 passed, 3 warnings in 6.30s
health: {"status":"ok","version":"0.1.0"}
docs_status=200
```

Alembic applied every migration to an empty database, and the running server answered both `/health` and the OpenAPI page.

