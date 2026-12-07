from datetime import UTC, datetime, timedelta

import httpx
from sqlalchemy import select

from engine.core.context import EngineContext
from engine.modules.auth.models import LocalUser
from engine.modules.auth.services import refresh_key
from tests.fake_server import PASSWORD, FakeServer


async def login(client: httpx.AsyncClient, email: str, password: str = PASSWORD) -> httpx.Response:
    return await client.post("/api/auth/login", json={"email": email, "password": password})


async def test_api_is_locked_until_sign_in(client: httpx.AsyncClient) -> None:
    res = await client.get("/api/connections")
    assert res.status_code == 401
    assert res.json()["code"] == "signin_required"


async def test_online_sign_in_stores_verifier_lease_and_keychain_token(
    client: httpx.AsyncClient, server: FakeServer, ctx: EngineContext
) -> None:
    res = await login(client, server.email.upper())
    assert res.status_code == 200, res.text
    assert res.json()["mode"] == "online"
    assert res.json()["user"]["institutionName"] == "Test Bank"

    with ctx.db.session() as s:
        local = s.scalar(select(LocalUser))
        assert local is not None
        assert local.password_verifier.startswith("$argon2id$") and PASSWORD not in local.password_verifier
        assert local.lease is not None
    # Refresh token is in the keychain, not in SQLite.
    assert ctx.secrets.get(refresh_key(str(server.user_id))) is not None

    state = (await client.get("/api/auth/state")).json()
    assert state["session"]["user"]["email"] == server.email
    assert state["knownUsers"][0]["offlineAvailable"] is True


async def test_wrong_password_online_does_not_fall_back_to_offline(
    client: httpx.AsyncClient, server: FakeServer
) -> None:
    assert (await login(client, server.email)).status_code == 200
    await client.post("/api/auth/logout")
    res = await login(client, server.email, "wrong")
    assert res.status_code == 401 and res.json()["code"] == "invalid_credentials"


async def test_offline_sign_in_after_a_previous_online_one(client: httpx.AsyncClient, server: FakeServer) -> None:
    assert (await login(client, server.email)).status_code == 200
    await client.post("/api/auth/logout")

    server.online = False
    res = await login(client, server.email)
    assert res.status_code == 200, res.text
    assert res.json()["mode"] == "offline"
    assert res.json()["user"]["role"] == "analyst"
    assert (await client.get("/api/connections")).status_code == 200

    bad = await login(client, server.email, "wrong")
    assert bad.status_code == 401


async def test_first_sign_in_needs_the_server(client: httpx.AsyncClient, server: FakeServer) -> None:
    server.online = False
    res = await login(client, server.email)
    assert res.status_code == 503
    assert res.json()["code"] == "offline_first_signin"


async def test_expired_lease_blocks_offline_sign_in(
    client: httpx.AsyncClient, server: FakeServer, ctx: EngineContext
) -> None:
    server.grace_days = 0  # lease expires immediately
    assert (await login(client, server.email)).status_code == 200
    await client.post("/api/auth/logout")
    server.online = False
    res = await login(client, server.email)
    assert res.status_code == 503
    assert res.json()["code"] == "offline_lease_expired"


async def test_offline_session_ends_when_lease_expires(
    client: httpx.AsyncClient, server: FakeServer, ctx: EngineContext
) -> None:
    assert (await login(client, server.email)).status_code == 200
    await client.post("/api/auth/logout")
    server.online = False
    assert (await login(client, server.email)).status_code == 200
    # Fast-forward: pretend the lease ran out mid-session.
    session = ctx.auth._session
    assert session is not None
    session.lease_expires_at = datetime.now(UTC) - timedelta(seconds=1)
    res = await client.get("/api/connections")
    assert res.status_code == 401
    assert "expired" in (await client.get("/api/auth/state")).json()["notice"]


async def test_tampered_lease_is_rejected_offline(
    client: httpx.AsyncClient, server: FakeServer, ctx: EngineContext
) -> None:
    assert (await login(client, server.email)).status_code == 200
    await client.post("/api/auth/logout")
    with ctx.db.session() as s:
        local = s.scalar(select(LocalUser))
        assert local is not None and local.lease is not None
        head, payload, sig = local.lease.split(".")
        local.lease = f"{head}.{payload}.{sig[:-4]}AAAA"  # break the signature
    server.online = False
    res = await login(client, server.email)
    assert res.status_code >= 400


async def test_coming_back_online_upgrades_session_and_renews_lease(
    client: httpx.AsyncClient, server: FakeServer, ctx: EngineContext
) -> None:
    assert (await login(client, server.email)).status_code == 200
    await client.post("/api/auth/logout")
    server.online = False
    assert (await login(client, server.email)).json()["mode"] == "offline"

    server.online = True
    assert ctx.auth.access_token() is not None
    assert (await client.get("/api/auth/state")).json()["session"]["mode"] == "online"


async def test_disabled_account_is_locked_out_on_next_contact(
    client: httpx.AsyncClient, server: FakeServer, ctx: EngineContext
) -> None:
    assert (await login(client, server.email)).status_code == 200
    server.disabled = True
    assert ctx.auth.access_token(force_refresh=True) is None
    state = (await client.get("/api/auth/state")).json()
    assert state["session"] is None and "disabled" in state["notice"]
    assert state["knownUsers"][0]["offlineAvailable"] is False

    server.online = False  # and offline access was wiped too
    res = await login(client, server.email)
    assert res.status_code == 503 and res.json()["code"] == "offline_access_withdrawn"
