"""Background upload of the audit log to the central server.

Runs in a daemon thread: every `interval` seconds, and immediately when an
event is recorded or the UI asks. It uploads only while a user is signed in
and the server is reachable; otherwise events wait in the local outbox (rows
with `synced_at IS NULL`). Uploads are idempotent server-side, so a batch
whose acknowledgement was lost is simply sent again.
"""

import logging
import threading
from datetime import datetime
from uuid import UUID

from dq_contracts import AuditBatch
from engine.core.db import utcnow
from engine.modules.audit.services import AuditLog
from engine.modules.auth.server_client import ServerRejected, ServerUnreachable
from engine.modules.auth.services import AuthManager
from engine.modules.sync.dtos import SyncStatus

logger = logging.getLogger(__name__)

BATCH_SIZE = 200


class SyncWorker:
    def __init__(self, auth: AuthManager, audit: AuditLog, device_id: UUID, interval: float) -> None:
        self._auth = auth
        self._audit = audit
        self._device_id = device_id
        self._interval = interval
        self._wake = threading.Event()
        self._stop = threading.Event()
        self._run_lock = threading.Lock()
        self._thread: threading.Thread | None = None
        self.last_synced_at: datetime | None = None
        self.last_attempt_at: datetime | None = None
        self.last_error: str | None = None
        self.server_reachable: bool | None = None

    def start(self) -> None:
        self._thread = threading.Thread(target=self._loop, name="audit-sync", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._wake.set()
        if self._thread:
            self._thread.join(timeout=5)

    def nudge(self) -> None:
        self._wake.set()

    def status(self) -> SyncStatus:
        return SyncStatus(
            pending=self._audit.pending_count(),
            last_synced_at=self.last_synced_at,
            last_attempt_at=self.last_attempt_at,
            last_error=self.last_error,
            server_reachable=self.server_reachable,
        )

    def _loop(self) -> None:
        while not self._stop.is_set():
            try:
                self.sync_once()
            except Exception:  # never let the worker die
                logger.exception("audit sync failed")
            self._wake.wait(self._interval)
            self._wake.clear()

    def sync_once(self) -> SyncStatus:
        """Upload everything pending, batch by batch. Safe to call from any thread."""
        with self._run_lock:
            if self._auth.session_info() is None or self._audit.pending_count() == 0:
                return self.status()
            self.last_attempt_at = utcnow()
            token = self._auth.access_token()
            if token is None:
                self.server_reachable = False
                return self.status()

            retried = False
            while events := self._audit.pending(BATCH_SIZE):
                try:
                    ack = self._auth.client().upload_audit(AuditBatch(device_id=self._device_id, events=events), token)
                except ServerUnreachable as exc:
                    self.server_reachable, self.last_error = False, f"Server unreachable: {exc}"
                    break
                except ServerRejected as exc:
                    if exc.status == 401 and not retried:
                        retried = True
                        refreshed = self._auth.access_token(force_refresh=True)
                        if refreshed:
                            token = refreshed
                            continue
                    self.server_reachable, self.last_error = True, f"Upload refused: {exc.detail}"
                    if exc.status == 403:
                        self._auth.access_revoked(exc.detail)  # e.g. device revoked by an administrator
                    break
                self.server_reachable, self.last_error = True, None
                if not ack.chain_ok:
                    logger.warning("server flagged a break in this device's audit chain")
                # Everything we sent up to ack.last_seq is stored server-side (accepted or duplicate).
                self._audit.mark_synced(min(ack.last_seq, events[-1].seq))
                self.last_synced_at = utcnow()
                if ack.last_seq < events[-1].seq:
                    self.last_error = "Server did not accept the whole batch"
                    break
            return self.status()
