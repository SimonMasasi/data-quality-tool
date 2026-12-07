"""Alembic environment for the engine's local SQLite store.

At runtime `engine.core.db.run_migrations` passes an open connection in
`config.attributes["connection"]`. For authoring migrations, run
`scripts/engine-migration.sh "message"`, which points at a scratch database.
"""

from typing import Any, Literal

from alembic import context
from alembic.autogenerate.api import AutogenContext
from sqlalchemy import create_engine

import engine.shared.models  # noqa: F401  - registers every table on Base.metadata
from engine.core.db import Base, UTCDateTime

config = context.config


def _render_item(type_: str, obj: Any, autogen_context: AutogenContext) -> str | Literal[False]:
    # UTCDateTime is stored as a plain DATETIME; keep migrations free of app imports.
    if type_ == "type" and isinstance(obj, UTCDateTime):
        return "sa.DateTime()"
    return False


def _run(connection: object) -> None:
    context.configure(
        connection=connection,  # type: ignore[arg-type]
        target_metadata=Base.metadata,
        render_as_batch=True,  # SQLite cannot ALTER most things; batch mode rebuilds tables
        compare_type=True,
        render_item=_render_item,
    )
    with context.begin_transaction():
        context.run_migrations()


connection = config.attributes.get("connection")
if connection is not None:
    _run(connection)
else:
    url = config.get_main_option("sqlalchemy.url") or "sqlite:///var/engine-dev.db"
    with create_engine(url).connect() as conn:
        _run(conn)
        conn.commit()
