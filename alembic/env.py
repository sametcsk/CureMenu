from __future__ import annotations

import os
from logging.config import fileConfig
from pathlib import Path

from alembic import context
from sqlalchemy import engine_from_config, pool


config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = None


def _sqlite_url_from_env() -> str:
    db_path = os.getenv("CUREMENU_DB_PATH", "healmenu.db")
    path = Path(db_path)
    if path.is_absolute():
        return f"sqlite:///{path.as_posix()}"
    return f"sqlite:///{db_path}"


def _database_url() -> str:
    """Return the migration target URL.

    Honours ``CUREMENU_DATABASE_URL`` when set (staging/production PostgreSQL);
    otherwise falls back to the existing ``CUREMENU_DB_PATH`` SQLite behaviour.
    """
    override = os.getenv("CUREMENU_DATABASE_URL", "").strip()
    if override:
        return override
    return _sqlite_url_from_env()


config.set_main_option("sqlalchemy.url", _database_url())


def run_migrations_offline() -> None:
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    with connectable.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
