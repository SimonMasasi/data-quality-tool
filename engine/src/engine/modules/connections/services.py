"""Saved source connections. Each user sees only their own; passwords live in the OS keychain."""

import threading
from uuid import uuid4

from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from engine.core.db import LocalDb, utcnow
from engine.core.errors import NotFound, Unavailable
from engine.core.secrets import SecretStore
from engine.modules.audit.services import AuditLog
from engine.modules.auth.dtos import SessionUser
from engine.modules.connections.dtos import (
    ConnectionCreate,
    ConnectionOut,
    ConnectionTestResult,
    ConnectionUpdate,
    WriteAccess,
)
from engine.modules.connections.models import SourceConnection
from engine.modules.connections.probe import test_connection
from engine.shared.dialects import Dialect, create_source_engine


def password_key(connection_id: str) -> str:
    return f"connection:{connection_id}"


class ConnectionService:
    def __init__(self, db: LocalDb, secrets: SecretStore, audit: AuditLog, statement_timeout_seconds: int) -> None:
        self._db = db
        self._secrets = secrets
        self._audit = audit
        self._timeout = statement_timeout_seconds
        self._engines: dict[str, Engine] = {}
        self._engines_lock = threading.Lock()

    def list(self, user: SessionUser) -> list[ConnectionOut]:
        with self._db.session() as s:
            rows = s.scalars(
                select(SourceConnection)
                .where(SourceConnection.owner_user_id == user.id)
                .order_by(SourceConnection.name)
            ).all()
            return [_out(r) for r in rows]

    def get(self, user: SessionUser, connection_id: str) -> ConnectionOut:
        with self._db.session() as s:
            return _out(self._owned(s, user, connection_id))

    def create(self, user: SessionUser, body: ConnectionCreate) -> ConnectionOut:
        now = utcnow()
        row = SourceConnection(
            id=str(uuid4()),
            owner_user_id=user.id,
            name=body.name,
            dialect=body.dialect.value,
            host=body.host,
            port=body.port,
            database=body.database,
            username=body.username,
            options=body.options,
            created_at=now,
            updated_at=now,
        )
        self._secrets.set(password_key(row.id), body.password)
        with self._db.session() as s:
            s.add(row)
        self._record(user, "connection.created", row)
        return _out(row)

    def update(self, user: SessionUser, connection_id: str, body: ConnectionUpdate) -> ConnectionOut:
        with self._db.session() as s:
            row = self._owned(s, user, connection_id)
            row.name, row.dialect, row.host, row.port = body.name, body.dialect.value, body.host, body.port
            row.database, row.username, row.options = body.database, body.username, body.options
            row.updated_at = utcnow()
            row.last_tested_at = row.last_test_ok = row.write_access = None
            if body.password:
                self._secrets.set(password_key(row.id), body.password)
            out = _out(row)
        self._drop_engine(connection_id)
        self._record(user, "connection.updated", row, password_changed=bool(body.password))
        return out

    def delete(self, user: SessionUser, connection_id: str) -> None:
        with self._db.session() as s:
            row = self._owned(s, user, connection_id)
            s.delete(row)
        self._secrets.delete(password_key(connection_id))
        self._drop_engine(connection_id)
        self._record(user, "connection.deleted", row)

    def test_params(self, user: SessionUser, dialect: Dialect, host: str, port: int, database: str,
                    username: str, password: str) -> ConnectionTestResult:  # fmt: skip
        """Test unsaved parameters (the "Test" button in the new-connection form)."""
        result = test_connection(
            dialect, host, port, database, username, password, statement_timeout_seconds=self._timeout
        )
        self._audit.record(
            "connection.tested",
            user_id=user.id,
            institution_id=user.institution_id,
            entity_type="connection",
            details={"dialect": dialect.value, "host": host, "database": database, "ok": result.ok},
        )
        return result

    def test_saved(self, user: SessionUser, connection_id: str) -> ConnectionTestResult:
        with self._db.session() as s:
            row = self._owned(s, user, connection_id)
            params = (Dialect(row.dialect), row.host, row.port, row.database, row.username)
        password = self._password(connection_id)
        result = test_connection(*params, password, statement_timeout_seconds=self._timeout)
        with self._db.session() as s:
            row = self._owned(s, user, connection_id)
            row.last_tested_at = utcnow()
            row.last_test_ok = result.ok
            row.write_access = result.write_access.value if result.write_access else None
        self._record(user, "connection.tested", row, ok=result.ok)
        return result

    def engine(self, user: SessionUser, connection_id: str) -> tuple[Engine, Dialect]:
        """A pooled, read-only SQLAlchemy engine for a saved connection."""
        with self._db.session() as s:
            row = self._owned(s, user, connection_id)
            dialect = Dialect(row.dialect)
            params = (dialect, row.host, row.port, row.database, row.username)
        with self._engines_lock:
            engine = self._engines.get(connection_id)
            if engine is None:
                engine = create_source_engine(
                    *params, self._password(connection_id), statement_timeout_seconds=self._timeout
                )
                self._engines[connection_id] = engine
        return engine, dialect

    def dispose_all(self) -> None:
        with self._engines_lock:
            for engine in self._engines.values():
                engine.dispose()
            self._engines.clear()

    def _password(self, connection_id: str) -> str:
        password = self._secrets.get(password_key(connection_id))
        if password is None:
            raise Unavailable("The saved password for this connection is missing; edit the connection to set it again.")
        return password

    def _drop_engine(self, connection_id: str) -> None:
        with self._engines_lock:
            engine = self._engines.pop(connection_id, None)
        if engine is not None:
            engine.dispose()

    @staticmethod
    def _owned(s: Session, user: SessionUser, connection_id: str) -> SourceConnection:
        row = s.get(SourceConnection, connection_id)
        if row is None or row.owner_user_id != user.id:
            raise NotFound("Connection not found")
        return row

    def _record(self, user: SessionUser, action: str, row: SourceConnection, **extra: object) -> None:
        self._audit.record(
            action,
            user_id=user.id,
            institution_id=user.institution_id,
            entity_type="connection",
            entity_id=row.id,
            details={"name": row.name, "dialect": row.dialect, "host": row.host, "database": row.database, **extra},
        )


def _out(row: SourceConnection) -> ConnectionOut:
    return ConnectionOut(
        id=row.id,
        name=row.name,
        dialect=Dialect(row.dialect),
        host=row.host,
        port=row.port,
        database=row.database,
        username=row.username,
        options=row.options or {},
        created_at=row.created_at,
        updated_at=row.updated_at,
        last_tested_at=row.last_tested_at,
        last_test_ok=row.last_test_ok,
        write_access=WriteAccess(row.write_access) if row.write_access else None,
    )
