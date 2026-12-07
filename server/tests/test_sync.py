from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

import httpx

from dq_contracts import GENESIS_HASH, AuditEvent, compute_event_hash
from server.core.database import get_sessionmaker
from server.modules.devices.models import Device
from tests.conftest import PASSWORD, MakeUser, device_payload


def chain(device_id: UUID, user_id: UUID, n: int, start_seq: int = 1, prev: str = GENESIS_HASH) -> list[dict[str, Any]]:
    """Build n correctly chained events, the way the engine does."""
    events = []
    for seq in range(start_seq, start_seq + n):
        draft = AuditEvent(
            id=uuid4(),
            device_id=device_id,
            seq=seq,
            occurred_at=datetime.now(UTC),
            user_id=user_id,
            institution_id=None,
            action="connection.created",
            entity_type="connection",
            entity_id=str(seq),
            details={"dialect": "oracle"},
            prev_hash=prev,
            hash="0" * 64,
        )
        event = draft.model_copy(update={"hash": compute_event_hash(draft.hashed_payload())})
        events.append(event.model_dump(mode="json"))
        prev = event.hash
    return events


async def signed_in(client: httpx.AsyncClient, make_user: MakeUser) -> tuple[dict[str, str], UUID, UUID]:
    user = await make_user()
    device_id = uuid4()
    res = await client.post(
        "/api/auth/login", json={"email": user.email, "password": PASSWORD, "device": device_payload(device_id)}
    )
    return {"Authorization": f"Bearer {res.json()['accessToken']}"}, device_id, user.id


async def device(device_id: UUID) -> Device:
    async with get_sessionmaker()() as session:
        d = await session.get(Device, device_id)
        assert d is not None
        return d


async def test_upload_is_idempotent(client: httpx.AsyncClient, make_user: MakeUser) -> None:
    headers, device_id, user_id = await signed_in(client, make_user)
    events = chain(device_id, user_id, 3)
    body = {"deviceId": str(device_id), "events": events}

    first = (await client.post("/api/sync/audit", json=body, headers=headers)).json()
    assert first == {"accepted": 3, "duplicates": 0, "lastSeq": 3, "chainOk": True}

    again = (await client.post("/api/sync/audit", json=body, headers=headers)).json()
    assert again == {"accepted": 0, "duplicates": 3, "lastSeq": 3, "chainOk": True}

    more = chain(device_id, user_id, 2, start_seq=4, prev=events[-1]["hash"])
    res = (
        await client.post("/api/sync/audit", json={"deviceId": str(device_id), "events": more}, headers=headers)
    ).json()
    assert res["accepted"] == 2 and res["lastSeq"] == 5 and res["chainOk"]
    assert (await device(device_id)).audit_chain_broken_at_seq is None


async def test_tampered_event_is_stored_but_flagged(client: httpx.AsyncClient, make_user: MakeUser) -> None:
    headers, device_id, user_id = await signed_in(client, make_user)
    events = chain(device_id, user_id, 3)
    events[1]["details"] = {"dialect": "mysql"}  # edited after hashing

    res = (
        await client.post("/api/sync/audit", json={"deviceId": str(device_id), "events": events}, headers=headers)
    ).json()
    assert res["accepted"] == 3 and res["chainOk"] is False
    assert (await device(device_id)).audit_chain_broken_at_seq == 2


async def test_gap_in_chain_is_flagged(client: httpx.AsyncClient, make_user: MakeUser) -> None:
    headers, device_id, user_id = await signed_in(client, make_user)
    events = chain(device_id, user_id, 3)
    del events[1]  # seq 2 missing (e.g. deleted locally)
    res = (
        await client.post("/api/sync/audit", json={"deviceId": str(device_id), "events": events}, headers=headers)
    ).json()
    assert res["chainOk"] is False
    assert (await device(device_id)).audit_chain_broken_at_seq == 3


async def test_cannot_upload_for_another_device(client: httpx.AsyncClient, make_user: MakeUser) -> None:
    headers, _, user_id = await signed_in(client, make_user)
    other = uuid4()
    res = await client.post(
        "/api/sync/audit", json={"deviceId": str(other), "events": chain(other, user_id, 1)}, headers=headers
    )
    assert res.status_code == 403


async def test_sync_requires_access_token(client: httpx.AsyncClient) -> None:
    res = await client.post("/api/sync/audit", json={"deviceId": str(uuid4()), "events": []})
    assert res.status_code == 401
