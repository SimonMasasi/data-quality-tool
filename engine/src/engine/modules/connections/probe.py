"""Test a source connection: reachability, server version, and whether the account can write."""

import logging
import re
import time

from sqlalchemy import Connection, text
from sqlalchemy.exc import DBAPIError, SQLAlchemyError

from engine.modules.connections.dtos import ConnectionTestResult, WriteAccess
from engine.shared.dialects import Dialect, create_source_engine, redact

logger = logging.getLogger(__name__)

_MYSQL_WRITE_GRANT = re.compile(
    r"\b(ALL PRIVILEGES|INSERT|UPDATE|DELETE)\b.* ON (?!`?(information_schema|performance_schema)`?\.)"
)


def test_connection(
    dialect: Dialect,
    host: str,
    port: int,
    database: str,
    username: str,
    password: str,
    *,
    statement_timeout_seconds: int,
) -> ConnectionTestResult:
    engine = create_source_engine(
        dialect, host, port, database, username, password,
        statement_timeout_seconds=statement_timeout_seconds, pooled=False,
    )  # fmt: skip
    try:
        started = time.perf_counter()
        with engine.connect() as conn:
            conn.execute(text("SELECT 1 FROM DUAL" if dialect is Dialect.ORACLE else "SELECT 1"))
            latency_ms = round((time.perf_counter() - started) * 1000)
            version = ".".join(str(p) for p in (engine.dialect.server_version_info or ()))
            write_access = _detect_write_access(conn, dialect)
        return ConnectionTestResult(
            ok=True, latency_ms=latency_ms, server_version=version or None, write_access=write_access
        )
    except DBAPIError as exc:
        return ConnectionTestResult(ok=False, error=redact(str(exc.orig).strip(), password))
    except SQLAlchemyError as exc:
        return ConnectionTestResult(ok=False, error=redact(str(exc), password))
    finally:
        engine.dispose()


def _detect_write_access(conn: Connection, dialect: Dialect) -> WriteAccess:
    try:
        match dialect:
            case Dialect.POSTGRESQL:
                superuser = conn.scalar(text("SELECT rolsuper FROM pg_roles WHERE rolname = current_user"))
                grants = conn.scalar(
                    text(
                        "SELECT EXISTS (SELECT 1 FROM information_schema.table_privileges"
                        " WHERE grantee = current_user"
                        " AND privilege_type IN ('INSERT', 'UPDATE', 'DELETE', 'TRUNCATE')"
                        " AND table_schema NOT IN ('pg_catalog', 'information_schema'))"
                    )
                )
                owns = conn.scalar(
                    text(
                        "SELECT EXISTS (SELECT 1 FROM pg_tables WHERE tableowner = current_user"
                        " AND schemaname NOT IN ('pg_catalog', 'information_schema'))"
                    )
                )
                return WriteAccess.DETECTED if (superuser or grants or owns) else WriteAccess.NONE
            case Dialect.MYSQL:
                grants = [row[0] for row in conn.execute(text("SHOW GRANTS"))]
                return WriteAccess.DETECTED if any(_MYSQL_WRITE_GRANT.search(g) for g in grants) else WriteAccess.NONE
            case Dialect.ORACLE:
                any_priv = conn.scalar(
                    text(
                        "SELECT COUNT(*) FROM session_privs WHERE privilege IN"
                        " ('INSERT ANY TABLE', 'UPDATE ANY TABLE', 'DELETE ANY TABLE', 'DROP ANY TABLE')"
                    )
                )
                owned = conn.scalar(text("SELECT COUNT(*) FROM user_tables"))
                granted = conn.scalar(
                    text("SELECT COUNT(*) FROM user_tab_privs_recd WHERE privilege IN ('INSERT', 'UPDATE', 'DELETE')")
                )
                return WriteAccess.DETECTED if (any_priv or owned or granted) else WriteAccess.NONE
    except SQLAlchemyError:
        logger.info("could not determine write access", exc_info=True)
    return WriteAccess.UNKNOWN
