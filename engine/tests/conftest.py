from collections.abc import AsyncIterator, Iterator
from pathlib import Path

import httpx
import pytest
from pydantic import SecretStr

from engine.core.config import EngineSettings
from engine.core.context import EngineContext
from engine.core.secrets import MemorySecretStore
from engine.main import create_app
from tests.fake_server import PASSWORD, FakeServer

TOKEN = "test-token"
AUTH = {"Authorization": f"Bearer {TOKEN}"}


@pytest.fixture
def settings(tmp_path: Path) -> EngineSettings:
    return EngineSettings(token=SecretStr(TOKEN), data_dir=tmp_path, server_url="http://server.test")


@pytest.fixture
def server() -> FakeServer:
    return FakeServer()


@pytest.fixture
def ctx(settings: EngineSettings, server: FakeServer) -> Iterator[EngineContext]:
    # No background sync thread in tests: they call ctx.sync.sync_once() explicitly.
    context = EngineContext.build(settings, secrets=MemorySecretStore(), server_transport=server.transport())
    yield context
    context.close()


@pytest.fixture
async def client(settings: EngineSettings, ctx: EngineContext) -> AsyncIterator[httpx.AsyncClient]:
    app = create_app(settings, ctx=ctx)
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://127.0.0.1", headers=AUTH) as c:
        yield c


@pytest.fixture
async def signed_in(client: httpx.AsyncClient, server: FakeServer) -> httpx.AsyncClient:
    res = await client.post("/api/auth/login", json={"email": server.email, "password": PASSWORD})
    assert res.status_code == 200, res.text
    return client
