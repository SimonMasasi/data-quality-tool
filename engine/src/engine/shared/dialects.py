"""Source database dialects: connection URLs and read-only session setup.

The tool never writes to source databases (concept note: no automatic
modification of source data). Besides only issuing SELECTs, every session is
put into read-only mode at the database level, so even a bug cannot write:

- PostgreSQL: `default_transaction_read_only=on` as a startup option.
- MySQL:      `SET SESSION TRANSACTION READ ONLY` on connect.
- Oracle:     `SET TRANSACTION READ ONLY` at the start of every transaction.

Every session also gets a statement timeout so a runaway query is cancelled.
"""

from enum import StrEnum
from typing import Any

from sqlalchemy import URL, Engine, create_engine, event
from sqlalchemy.pool import NullPool


class Dialect(StrEnum):
    ORACLE = "oracle"
    POSTGRESQL = "postgresql"
    MYSQL = "mysql"


DEFAULT_PORTS = {Dialect.ORACLE: 1521, Dialect.POSTGRESQL: 5432, Dialect.MYSQL: 3306}
CONNECT_TIMEOUT_SECONDS = 10


def build_url(dialect: Dialect, host: str, port: int, database: str, username: str, password: str | None) -> URL:
    match dialect:
        case Dialect.ORACLE:
            # `database` holds the service name (e.g. FREEPDB1, ORCLPDB1).
            return URL.create("oracle+oracledb", username, password, host, port, query={"service_name": database})
        case Dialect.POSTGRESQL:
            return URL.create("postgresql+psycopg", username, password, host, port, database)
        case Dialect.MYSQL:
            return URL.create("mysql+pymysql", username, password, host, port, database, query={"charset": "utf8mb4"})


def create_source_engine(
    dialect: Dialect,
    host: str,
    port: int,
    database: str,
    username: str,
    password: str | None,
    *,
    statement_timeout_seconds: int,
    pooled: bool = True,
) -> Engine:
    url = build_url(dialect, host, port, database, username, password)
    timeout_ms = statement_timeout_seconds * 1000
    connect_args: dict[str, Any] = {}
    if dialect is Dialect.POSTGRESQL:
        connect_args = {
            "connect_timeout": CONNECT_TIMEOUT_SECONDS,
            "application_name": "dq-engine",
            "options": f"-c default_transaction_read_only=on -c statement_timeout={timeout_ms}",
        }
    elif dialect is Dialect.MYSQL:
        connect_args = {"connect_timeout": CONNECT_TIMEOUT_SECONDS}
    elif dialect is Dialect.ORACLE:
        connect_args = {"tcp_connect_timeout": float(CONNECT_TIMEOUT_SECONDS)}

    pool_args: dict[str, Any] = (
        {"pool_size": 2, "max_overflow": 4, "pool_pre_ping": True, "pool_recycle": 1800}
        if pooled
        else {"poolclass": NullPool}
    )
    engine = create_engine(url, connect_args=connect_args, **pool_args)

    if dialect is Dialect.MYSQL:

        @event.listens_for(engine, "connect")
        def _mysql_read_only(dbapi_conn: Any, _: Any) -> None:
            with dbapi_conn.cursor() as cur:
                cur.execute("SET SESSION TRANSACTION READ ONLY")
                cur.execute(f"SET SESSION MAX_EXECUTION_TIME = {timeout_ms}")

    elif dialect is Dialect.ORACLE:

        @event.listens_for(engine, "connect")
        def _oracle_timeout(dbapi_conn: Any, _: Any) -> None:
            dbapi_conn.call_timeout = timeout_ms

        @event.listens_for(engine, "begin")
        def _oracle_read_only(conn: Any) -> None:
            conn.exec_driver_sql("SET TRANSACTION READ ONLY")

    return engine


def redact(message: str, *secrets: str | None) -> str:
    """Remove secrets from a driver error message before it reaches logs or the UI."""
    for secret in secrets:
        if secret:
            message = message.replace(secret, "****")
    return message
