"""Startup: migrate the schema, seed the six player accounts, create the genesis world."""

from __future__ import annotations

import logging
from pathlib import Path

from alembic import command
from alembic.config import Config

from .infra.config import database_url, settings
from .infra.db import Session, engine
from .infra.models import User
from .infra.security import passwords
from .kernel.content import PLAYERS
from .sim import store

log = logging.getLogger("town.boot")
BACKEND = Path(__file__).resolve().parents[1]


def migrate() -> None:
    cfg = Config(str(BACKEND / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND / "migrations"))
    _refuse_foreign_schema(cfg)
    command.upgrade(cfg, "head")


def _refuse_foreign_schema(cfg: Config) -> None:
    """A v2 database has its own Alembic history; never try to upgrade it in place."""
    from alembic.script import ScriptDirectory
    from sqlalchemy import inspect, text

    known = {rev.revision for rev in ScriptDirectory.from_config(cfg).walk_revisions()}
    with engine().connect() as conn:
        if "alembic_version" not in inspect(conn).get_table_names():
            return
        current = conn.execute(text("SELECT version_num FROM alembic_version")).scalar()
    if current and current not in known:
        raise RuntimeError(
            f"数据库 {database_url()} 来自旧版本（迁移版本 {current}），v3 不会改写它。"
            "请把 TOWN_DATABASE_URL 指向新的文件（默认 sqlite:///.local/town-v3.db）。"
        )


def seed_users() -> None:
    """Demo accounts use the pinyin name as both username and initial password."""
    with Session() as db:
        for uid, name in PLAYERS:
            if db.get(User, uid) is None:
                db.add(User(id=uid, name=name, password_hash=passwords.hash(uid)))
        db.commit()


def initialize() -> None:
    engine()
    migrate()
    seed_users()
    store.ensure_world(settings.seed)
    log.info("database ready")
