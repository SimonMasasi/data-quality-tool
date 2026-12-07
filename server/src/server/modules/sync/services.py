"""Ingest of device audit logs, with hash-chain verification."""

from fastapi import HTTPException, status
from sqlmodel import col, select
from sqlmodel.ext.asyncio.session import AsyncSession

from dq_contracts import AuditBatch, AuditSyncAck, compute_event_hash
from server.modules.auth.deps import Principal
from server.modules.devices.models import Device
from server.modules.sync.models import AuditEventRecord
from server.modules.users.models import User
from server.shared.time import utcnow


async def ingest_audit(session: AsyncSession, principal: Principal, batch: AuditBatch) -> AuditSyncAck:
    """Store a batch of audit events.

    Idempotent: event ids already stored are counted as duplicates and skipped,
    so a client can safely resend a batch whose acknowledgement it never got.

    Events are always stored (audit data is never dropped), but each one is
    checked against the device's chain: correct `seq`, `prev_hash` equal to the
    previous event's hash, and a `hash` we can recompute. The first event that
    fails is recorded on the device as `audit_chain_broken_at_seq`.
    """
    if batch.device_id != principal.device_id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Batch device does not match the signed-in device")

    device = (await session.exec(select(Device).where(Device.id == batch.device_id).with_for_update())).first()
    if device is None or device.institution_id != principal.institution_id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Unknown device")
    if device.revoked_at is not None:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "This device has been revoked by your administrator")

    events = sorted(batch.events, key=lambda e: e.seq)
    ids = [e.id for e in events]
    existing = set((await session.exec(select(AuditEventRecord.id).where(col(AuditEventRecord.id).in_(ids)))).all())

    # Users named in events must belong to the device's institution.
    user_ids = {e.user_id for e in events if e.user_id is not None}
    known_users = set(
        (
            await session.exec(
                select(User.id).where(col(User.id).in_(user_ids), User.institution_id == device.institution_id)
            )
        ).all()
    )

    accepted = duplicates = 0
    batch_chain_ok = True
    last_seq, last_hash = device.audit_last_seq, device.audit_last_hash
    for event in events:
        if event.id in existing:
            duplicates += 1
            continue
        if event.device_id != device.id:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, f"Event {event.id} belongs to another device")
        if event.user_id is not None and event.user_id not in known_users:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, f"Event {event.id} names an unknown user")
        if event.seq <= last_seq:
            # A different event already holds this position: the chain forked.
            batch_chain_ok = False
            device.audit_chain_broken_at_seq = device.audit_chain_broken_at_seq or event.seq
            continue

        ok = (
            event.seq == last_seq + 1
            and event.prev_hash == last_hash
            and event.institution_id in (None, device.institution_id)
            and compute_event_hash(event.hashed_payload()) == event.hash
        )
        if not ok:
            batch_chain_ok = False
            device.audit_chain_broken_at_seq = device.audit_chain_broken_at_seq or event.seq

        session.add(
            AuditEventRecord(
                id=event.id,
                device_id=device.id,
                institution_id=device.institution_id,
                user_id=event.user_id,
                seq=event.seq,
                occurred_at=event.occurred_at,
                action=event.action,
                entity_type=event.entity_type,
                entity_id=event.entity_id,
                details=event.details,
                prev_hash=event.prev_hash,
                hash=event.hash,
                chain_ok=ok,
            )
        )
        accepted += 1
        last_seq, last_hash = event.seq, event.hash

    device.audit_last_seq, device.audit_last_hash = last_seq, last_hash
    device.last_seen_at = utcnow()
    await session.commit()
    return AuditSyncAck(accepted=accepted, duplicates=duplicates, last_seq=last_seq, chain_ok=batch_chain_ok)
