"""Writing to the hash-chained audit log."""

import threading
from collections.abc import Callable
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import func, select

from dq_contracts import GENESIS_HASH, AuditEvent, compute_event_hash
from engine.core.db import LocalDb, utcnow
from engine.modules.audit.models import AuditLogEntry


class AuditLog:
    """Appends events, each chained to the previous one by hash.

    One writer at a time (a lock), so `seq` has no gaps and every `prev_hash`
    points at the actual previous event.
    """

    def __init__(self, db: LocalDb, device_id: UUID) -> None:
        self._db = db
        self._device_id = device_id
        self._lock = threading.Lock()
        self.on_append: Callable[[], None] = lambda: None  # the sync worker hooks in here

    def record(
        self,
        action: str,
        *,
        user_id: str | None,
        institution_id: str | None,
        entity_type: str | None = None,
        entity_id: str | None = None,
        details: dict[str, Any] | None = None,
    ) -> AuditEvent:
        with self._lock, self._db.session() as session:
            last = session.execute(
                select(AuditLogEntry.seq, AuditLogEntry.hash).order_by(AuditLogEntry.seq.desc()).limit(1)
            ).first()
            seq, prev_hash = (last.seq + 1, last.hash) if last else (1, GENESIS_HASH)
            draft = AuditEvent(
                id=uuid4(),
                device_id=self._device_id,
                seq=seq,
                occurred_at=utcnow(),
                user_id=UUID(user_id) if user_id else None,
                institution_id=UUID(institution_id) if institution_id else None,
                action=action,
                entity_type=entity_type,
                entity_id=entity_id,
                details=details or {},
                prev_hash=prev_hash,
                hash=GENESIS_HASH,
            )
            event = draft.model_copy(update={"hash": compute_event_hash(draft.hashed_payload())})
            session.add(
                AuditLogEntry(
                    seq=event.seq,
                    id=str(event.id),
                    occurred_at=event.occurred_at,
                    user_id=user_id,
                    institution_id=institution_id,
                    action=action,
                    entity_type=entity_type,
                    entity_id=entity_id,
                    details=event.details,
                    prev_hash=event.prev_hash,
                    hash=event.hash,
                )
            )
        self.on_append()
        return event

    def pending(self, limit: int) -> list[AuditEvent]:
        with self._db.session() as session:
            rows = session.scalars(
                select(AuditLogEntry).where(AuditLogEntry.synced_at.is_(None)).order_by(AuditLogEntry.seq).limit(limit)
            ).all()
            return [to_event(row, self._device_id) for row in rows]

    def pending_count(self) -> int:
        with self._db.session() as session:
            return session.scalar(select(func.count()).where(AuditLogEntry.synced_at.is_(None))) or 0

    def mark_synced(self, up_to_seq: int) -> None:
        with self._db.session() as session:
            for row in session.scalars(
                select(AuditLogEntry).where(AuditLogEntry.synced_at.is_(None), AuditLogEntry.seq <= up_to_seq)
            ):
                row.synced_at = utcnow()


def to_event(row: AuditLogEntry, device_id: UUID) -> AuditEvent:
    return AuditEvent(
        id=UUID(row.id),
        device_id=device_id,
        seq=row.seq,
        occurred_at=row.occurred_at,
        user_id=UUID(row.user_id) if row.user_id else None,
        institution_id=UUID(row.institution_id) if row.institution_id else None,
        action=row.action,
        entity_type=row.entity_type,
        entity_id=row.entity_id,
        details=row.details,
        prev_hash=row.prev_hash,
        hash=row.hash,
    )
