from datetime import UTC, datetime
from uuid import uuid4

import httpx
import jwt
import pytest

from dq_contracts import LeaseClaims, Role
from server.core.database import get_sessionmaker
from server.modules.devices.models import Device
from tests.conftest import PASSWORD, MakeUser, device_payload


async def login(
    client: httpx.AsyncClient, email: str, password: str = PASSWORD, device_id: object = None
) -> httpx.Response:
    return await client.post(
        "/api/auth/login", json={"email": email, "password": password, "device": device_payload(device_id)}
    )


async def test_login_returns_tokens_and_a_verifiable_offline_lease(
    client: httpx.AsyncClient, make_user: MakeUser
) -> None:
    user = await make_user(role=Role.APPROVER, grace_days=10)
    device_id = uuid4()
    res = await login(client, user.email.upper(), device_id=device_id)  # email is case-insensitive
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["user"]["role"] == "approver"
    assert body["user"]["institution"]["name"] == "Test Bank"

    # The device verifies the lease offline with the JWKS public key alone.
    jwks = (await client.get("/api/auth/jwks")).json()
    key = jwt.PyJWK(jwks["keys"][0])
    claims = LeaseClaims.model_validate(jwt.decode(body["offlineLease"], key.key, algorithms=["EdDSA"]))
    assert claims.sub == user.id and claims.device_id == device_id and claims.role is Role.APPROVER
    days = (datetime.fromtimestamp(claims.exp, UTC) - datetime.fromtimestamp(claims.iat, UTC)).days
    assert days == 10

    me = await client.get("/api/auth/me", headers={"Authorization": f"Bearer {body['accessToken']}"})
    assert me.status_code == 200 and me.json()["email"] == user.email


@pytest.mark.parametrize("email_known", [True, False])
async def test_bad_credentials_get_one_generic_error(
    client: httpx.AsyncClient, make_user: MakeUser, email_known: bool
) -> None:
    user = await make_user()
    res = await login(client, user.email if email_known else "nobody@bank.test", password="wrong password")
    assert res.status_code == 401
    assert res.json()["detail"] == "Invalid email or password"


async def test_disabled_user_is_refused(client: httpx.AsyncClient, make_user: MakeUser) -> None:
    user = await make_user(is_active=False)
    res = await login(client, user.email)
    assert res.status_code == 403


async def test_lease_cannot_be_used_as_access_token(client: httpx.AsyncClient, make_user: MakeUser) -> None:
    user = await make_user()
    lease = (await login(client, user.email)).json()["offlineLease"]
    res = await client.get("/api/auth/me", headers={"Authorization": f"Bearer {lease}"})
    assert res.status_code == 401


async def test_refresh_rotates_and_reuse_revokes_the_family(client: httpx.AsyncClient, make_user: MakeUser) -> None:
    user = await make_user()
    device_id = uuid4()
    first = (await login(client, user.email, device_id=device_id)).json()

    r1 = await client.post(
        "/api/auth/refresh", json={"refreshToken": first["refreshToken"], "deviceId": str(device_id)}
    )
    assert r1.status_code == 200
    second = r1.json()
    assert second["refreshToken"] != first["refreshToken"]

    # Replaying the used token is treated as theft: it fails and kills the newer token too.
    replay = await client.post(
        "/api/auth/refresh", json={"refreshToken": first["refreshToken"], "deviceId": str(device_id)}
    )
    assert replay.status_code == 401
    after = await client.post(
        "/api/auth/refresh", json={"refreshToken": second["refreshToken"], "deviceId": str(device_id)}
    )
    assert after.status_code == 401


async def test_refresh_token_is_bound_to_its_device(client: httpx.AsyncClient, make_user: MakeUser) -> None:
    user = await make_user()
    tokens = (await login(client, user.email)).json()
    res = await client.post(
        "/api/auth/refresh", json={"refreshToken": tokens["refreshToken"], "deviceId": str(uuid4())}
    )
    assert res.status_code == 401


async def test_revoked_device_cannot_sign_in_or_refresh(client: httpx.AsyncClient, make_user: MakeUser) -> None:
    user = await make_user()
    device_id = uuid4()
    tokens = (await login(client, user.email, device_id=device_id)).json()
    async with get_sessionmaker()() as session:
        device = await session.get(Device, device_id)
        assert device is not None
        device.revoked_at = datetime.now(UTC)
        await session.commit()

    assert (await login(client, user.email, device_id=device_id)).status_code == 403
    res = await client.post(
        "/api/auth/refresh", json={"refreshToken": tokens["refreshToken"], "deviceId": str(device_id)}
    )
    assert res.status_code == 403


async def test_device_cannot_switch_institution(client: httpx.AsyncClient, make_user: MakeUser) -> None:
    device_id = uuid4()
    a, b = await make_user(), await make_user()
    assert (await login(client, a.email, device_id=device_id)).status_code == 200
    assert (await login(client, b.email, device_id=device_id)).status_code == 409


async def test_logout_revokes_refresh(client: httpx.AsyncClient, make_user: MakeUser) -> None:
    user = await make_user()
    device_id = uuid4()
    tokens = (await login(client, user.email, device_id=device_id)).json()
    assert (await client.post("/api/auth/logout", json={"refreshToken": tokens["refreshToken"]})).status_code == 204
    res = await client.post(
        "/api/auth/refresh", json={"refreshToken": tokens["refreshToken"], "deviceId": str(device_id)}
    )
    assert res.status_code == 401
