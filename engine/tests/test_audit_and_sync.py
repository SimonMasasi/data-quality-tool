import httpx

from dq_contracts import GENESIS_HASH, compute_event_hash
from engine.core.context import EngineContext
from tests.fake_server import FakeServer


async def test_audit_chain_survives_a_database_round_trip(signed_in: httpx.AsyncClient, ctx: EngineContext) -> None:
    for i in range(3):
        ctx.audit.record("test.event", user_id=None, institution_id=None, details={"i": i, "name": "café"})
    events = ctx.audit.pending(100)
    assert [e.seq for e in events] == list(range(1, len(events) + 1))
    prev = GENESIS_HASH
    for e in events:
        assert e.prev_hash == prev
        assert compute_event_hash(e.hashed_payload()) == e.hash  # recomputes identically after reading back
        prev = e.hash


async def test_sync_uploads_pending_events_once(
    signed_in: httpx.AsyncClient, server: FakeServer, ctx: EngineContext
) -> None:
    status = ctx.sync.sync_once()
    assert status.pending == 0 and status.server_reachable is True
    uploaded = [e.action for e in server.audit]
    assert "auth.signed_in" in uploaded

    ctx.sync.sync_once()  # nothing new: nothing re-sent
    assert len(server.audit) == len(uploaded)


async def test_events_wait_offline_and_upload_when_back(
    signed_in: httpx.AsyncClient, server: FakeServer, ctx: EngineContext
) -> None:
    ctx.sync.sync_once()
    server.online = False
    ctx.audit.record("test.offline_work", user_id=None, institution_id=None)
    status = ctx.sync.sync_once()
    assert status.pending == 1 and status.server_reachable is False

    server.online = True
    assert ctx.sync.sync_once().pending == 0
    assert server.audit[-1].action == "test.offline_work"


async def test_sync_refreshes_an_expired_access_token(
    signed_in: httpx.AsyncClient, server: FakeServer, ctx: EngineContext
) -> None:
    session = ctx.auth._session
    assert session is not None
    session.access_token = "stale"  # server answers 401 → engine refreshes once and retries
    ctx.audit.record("test.event", user_id=None, institution_id=None)
    assert ctx.sync.sync_once().pending == 0
    assert "/api/auth/refresh" in server.calls


async def test_sync_status_endpoint(signed_in: httpx.AsyncClient) -> None:
    res = await signed_in.post("/api/sync/run")
    assert res.status_code == 200
    assert res.json()["pending"] == 0


async def test_revocation_seen_during_upload_locks_the_app(
    signed_in: httpx.AsyncClient, server: FakeServer, ctx: EngineContext
) -> None:
    server.disabled = True
    ctx.audit.record("test.event", user_id=None, institution_id=None)
    ctx.sync.sync_once()
    state = (await signed_in.get("/api/auth/state")).json()
    assert state["session"] is None and "revoked" in state["notice"]
    assert state["knownUsers"][0]["offlineAvailable"] is False
