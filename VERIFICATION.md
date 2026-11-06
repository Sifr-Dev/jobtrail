# Jobtrail verification, 2025-07-15

Reproduced locally in a fresh venv on Python 3.14.10 with the pinned requirements:

```
/tmp/jobtrail-venv/bin/python -m pytest -q
33 passed, 3 warnings in 3.29s
```

One initial failure was real: `test_openapi_matches_committed_snapshot` failed because the committed
snapshot carried the older `422` description "Unprocessable Entity". Regenerated with
`python scripts/export_openapi.py`; the only diff is that string becoming "Unprocessable Content"
under this FastAPI/Starlette version. No route, status code, schema shape or security requirement
changed. After regeneration the suite is 33/33.

The three warnings are the Starlette `httpx` deprecation inside FastAPI, not from this project's code.

Not re-run here: the bubblewrap clean-rootfs run and Chrome screenshot recorded in `docs/ci-local.md`;
those need that exact environment and are recorded as owner evidence, not reproduced tonight.

