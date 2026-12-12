<p align="center"><img src="assets/brand/product.svg" alt="jobtrail" width="64" height="64"></p>

# jobtrail

English | [العربية](README.ar.md)

I keep my own job search in a spreadsheet, and I wanted to see what a real backend for it looks like when I build every part myself: accounts, tokens, a database that changes over time, work that runs in the background, and an API that documents itself. jobtrail is that backend. It tracks job applications through a pipeline and keeps the history of each one.

FastAPI, SQLAlchemy 2, Alembic, SQLite by default. Any database SQLAlchemy supports should work, but I only ran it on SQLite.

![The generated API docs in a real browser](docs/swagger-ui.png)

## What it does

- **Accounts and auth.** Passwords are hashed with Argon2. Login returns a 15 minute JWT access token and a refresh token. Refresh tokens are stored only as SHA-256 hashes, rotate on every use, and replaying an old one revokes all of that user's live tokens. Unknown email and wrong password give the same response.
- **Applications.** Create, list with status filter, search and pagination, update, delete. Every query is filtered by owner, so another user's id returns 404 and not 403.
- **A status machine.** saved, applied, screening, interview, offer, rejected, withdrawn, with the allowed moves written down in one table. Skipping stages or leaving a final state returns 422 with the allowed moves. Each change writes a history row.
- **Background jobs.** `POST /jobs` returns 202 and a job to poll. Two kinds: `csv_import` (add many applications, skipping duplicates and reporting rejected rows) and `link_check` (HEAD each posting URL and mark it alive or dead). The queue lives in the database. Claiming a job is a compare-and-set update, so two workers never take the same one. Failures retry with a doubling delay, up to three attempts, and errors that retrying cannot fix fail at once.
- **Migrations.** Three Alembic revisions. A test upgrades to head and asks Alembic to compare the result with the models, so a model change without a migration fails the suite. Each step also downgrades.
- **OpenAPI.** The spec is committed in `docs/openapi.json` and a test fails if the API changes without the snapshot being regenerated. Another test checks that every operation has a tag and every non-public one is marked as needing auth.

## Run it

```
pip install -r requirements.txt
export JOBTRAIL_SECRET_KEY="$(python -c 'import secrets;print(secrets.token_urlsafe(48))')"
alembic upgrade head
uvicorn app.main:create_app --factory
```

Open `http://127.0.0.1:8000/docs`. There is deliberately no default secret key: the app refuses to start without one.

Settings are environment variables: `DATABASE_URL`, `JOBTRAIL_SECRET_KEY`, `JOBTRAIL_ACCESS_MINUTES`, `JOBTRAIL_REFRESH_DAYS`, `JOBTRAIL_WORKER=0` to run the API without the worker thread.

A short session:

```
curl -X POST localhost:8000/auth/register -H 'content-type: application/json' \
  -d '{"email":"me@example.com","password":"a-long-enough-pass"}'
TOKEN=$(curl -s -X POST localhost:8000/auth/login -H 'content-type: application/json' \
  -d '{"email":"me@example.com","password":"a-long-enough-pass"}' | python -c 'import json,sys;print(json.load(sys.stdin)["access_token"])')
curl -X POST localhost:8000/jobs -H "authorization: Bearer $TOKEN" -H 'content-type: application/json' \
  -d '{"kind":"csv_import","csv":"company,role,url\nAcme,Backend,https://example.com\n"}'
```

## Tests

```
pip install -r requirements-dev.txt
python -m pytest
```

33 tests across auth (expired, forged and `alg: none` tokens, refresh reuse), applications (the status machine, ownership isolation, pagination), jobs (retry with backoff, exclusive claiming, privacy), migrations, and the OpenAPI snapshot. I also ran the real server against a migrated database with curl, and opened `/docs` in headless Chrome for the screenshot above.

## What it does not do

- The worker runs inside the API process. That is fine for one instance. For several instances you would run workers as separate processes, which the claim logic already allows, but I did not test that.
- There is no rate limiting on login, no email verification and no password reset.
- Link checks follow whatever URL a user stores, from the server. Before exposing this to people you do not trust, block private address ranges there. I did not.
- SQLite only, as said above.

## Layout

```
app/            main, config, db, models, schemas, security, deps, worker, routers/
alembic/        env and three revisions
tests/          pytest suites
docs/           openapi.json and the screenshot
scripts/        export_openapi.py
```

## Continuous integration

`.github/workflows/ci.yml` installs the development requirements, runs pytest, migrates a fresh SQLite database with Alembic, starts the server with uvicorn and checks `/health`.

See [GitHub Actions](https://github.com/Sifr-Dev/jobtrail/actions/workflows/ci.yml) for CI results. I ran the same steps locally in a clean Ubuntu 24.04 root filesystem under bubblewrap with Python 3.12.3 in a fresh virtual environment: 33 tests passed, `alembic upgrade head` applied to an empty database, and the running server answered `/health` with `{"status":"ok","version":"0.1.0"}` and `/docs` with 200. The exact commands and the captured output are in [docs/ci-local.md](docs/ci-local.md).

## Licence

MIT. Mohamed Salahy.

<p align="center"><picture><source media="(prefers-color-scheme: light)" srcset="assets/brand/lockup-horizontal-light.svg"><img src="assets/brand/lockup-horizontal-dark.svg" alt="Sifr" width="240"></picture><br><sub>Part of <a href="https://sifr.is-a.dev">Sifr / صفر</a> · <a href="assets/brand/README.md">Brand assets</a></sub></p>
