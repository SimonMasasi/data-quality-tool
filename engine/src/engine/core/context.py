"""The engine's services, built once at startup and shared by all requests."""

import logging
from dataclasses import dataclass
from typing import Annotated, Any
from uuid import UUID, uuid4

from fastapi import Depends, Request

from engine.core.config import EngineSettings
from engine.core.db import LocalDb
from engine.core.secrets import KeyringSecretStore, SecretStore
from engine.modules.audit.services import AuditLog
from engine.modules.auth.services import AuthManager, ClientFactory, get_setting, set_setting
from engine.modules.connections.services import ConnectionService
from engine.modules.sync.services import SyncWorker

logger = logging.getLogger(__name__)


@dataclass
class EngineContext:
    settings: EngineSettings
    db: LocalDb
    secrets: SecretStore
    device_id: UUID
    audit: AuditLog
    auth: AuthManager
    sync: SyncWorker
    connections: ConnectionService
    clients: ClientFactory

    @classmethod
    def build(
        cls,
        settings: EngineSettings,
        *,
        secrets: SecretStore | None = None,
        server_transport: Any = None,
    ) -> "EngineContext":
        db = LocalDb(settings.database_path)
        db.migrate()
        device_id = _device_id(db)
        secrets = secrets or KeyringSecretStore(settings.keyring_service)
        audit = AuditLog(db, device_id)
        clients = ClientFactory(settings.server_timeout_seconds, server_transport)
        auth = AuthManager(db, secrets, audit, device_id, clients, settings.server_url)
        sync = SyncWorker(auth, audit, device_id, settings.sync_interval_seconds)
        audit.on_append = sync.nudge
        connections = ConnectionService(db, secrets, audit, settings.source_statement_timeout_seconds)
        return cls(settings, db, secrets, device_id, audit, auth, sync, connections, clients)

    def start(self) -> None:
        self.sync.start()

    def close(self) -> None:
        self.sync.stop()
        self.connections.dispose_all()
        self.clients.close()
        self.db.engine.dispose()


def _device_id(db: LocalDb) -> UUID:
    """This installation's id: created on first run, kept for the life of the data dir."""
    existing = get_setting(db, "device_id")
    if existing:
        return UUID(existing)
    device_id = uuid4()
    set_setting(db, "device_id", str(device_id))
    logger.info("registered new device id %s", device_id)
    return device_id


def get_ctx(request: Request) -> EngineContext:
    ctx: EngineContext = request.app.state.ctx
    return ctx


Ctx = Annotated[EngineContext, Depends(get_ctx)]
