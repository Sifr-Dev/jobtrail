from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI

from . import __version__
from .config import Settings
from .db import make_engine, make_session_factory
from .routers import applications, auth, jobs
from .worker import WorkerThread, default_fetcher


def create_app(settings: Settings | None = None, fetcher=default_fetcher) -> FastAPI:
    settings = settings or Settings.from_env()
    engine = make_engine(settings.database_url)
    sf = make_session_factory(engine)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        worker = None
        if settings.run_worker:
            worker = WorkerThread(sf, settings, fetcher)
            worker.start()
        yield
        if worker:
            worker.stop.set()
            worker.join(timeout=5)
        engine.dispose()

    app = FastAPI(
        title="jobtrail",
        version=__version__,
        description="Track job applications through a pipeline. Accounts, JWT auth with rotating refresh tokens, a status machine with history, and background jobs for CSV import and link checks.",
        lifespan=lifespan,
    )
    app.state.settings, app.state.engine, app.state.session_factory = settings, engine, sf
    app.include_router(auth.router)
    app.include_router(applications.router)
    app.include_router(jobs.router)

    @app.get("/health", tags=["meta"])
    def health():
        return {"status": "ok", "version": __version__}

    return app
