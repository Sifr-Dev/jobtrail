import sqlite3
import sys
from pathlib import Path

from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from sqlalchemy import create_engine, inspect

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.db import Base  # noqa: E402
from app import models  # noqa: E402,F401


def cfg(url):
    c = Config(str(ROOT / "alembic.ini"))
    c.set_main_option("script_location", str(ROOT / "alembic"))
    c.set_main_option("sqlalchemy.url", url)
    return c


def test_upgrade_matches_models(tmp_path):
    url = f"sqlite:///{tmp_path/'m.db'}"
    command.upgrade(cfg(url), "head")
    engine = create_engine(url)
    with engine.connect() as conn:
        diff = compare_metadata(MigrationContext.configure(conn, opts={"compare_type": True}), Base.metadata)
    assert diff == [], f"migrations and models disagree: {diff}"


def test_downgrade_to_base_removes_everything(tmp_path):
    url = f"sqlite:///{tmp_path/'m.db'}"
    command.upgrade(cfg(url), "head")
    command.downgrade(cfg(url), "base")
    assert set(inspect(create_engine(url)).get_table_names()) <= {"alembic_version"}


def test_each_step_upgrades_and_downgrades(tmp_path):
    url = f"sqlite:///{tmp_path/'m.db'}"
    for rev in ("0001", "0002", "0003"):
        command.upgrade(cfg(url), rev)
    for rev in ("0002", "0001", "base"):
        command.downgrade(cfg(url), rev)


def test_foreign_keys_enforced_in_app_engine(tmp_path):
    from app.db import make_engine
    from sqlalchemy import text

    e = make_engine(f"sqlite:///{tmp_path/'f.db'}")
    Base.metadata.create_all(e)
    with e.connect() as c:
        assert c.execute(text("PRAGMA foreign_keys")).scalar() == 1
