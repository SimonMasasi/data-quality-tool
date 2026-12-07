"""Server tests run against a real Postgres (docker compose `server-db`, or the CI service).

A throwaway database `dq_server_test` is created per session and the schema is
built from the models; `alembic check` in CI separately proves the migrations
match those models.
"""

import os
import tempfile
from collections.abc import AsyncIterator, Awaitable, Callable
from pathlib import Path
from typing import Any
from uuid import uuid4

BASE_URL = os.environ.get("DQ_SERVER_DATABASE_URL", "postgresql+asyncpg://dq:dq@localhost:5433/dq_server")
TEST_DB = "dq_server_test"
os.environ["DQ_SERVER_DATABASE_URL"] = BASE_URL.rsplit("/", 1)[0] + f"/{TEST_DB}"
os.environ["DQ_SERVER_SIGNING_KEY_PATH"] = str(Path(tempfile.mkdtemp()) / "test_signing.pem")

import asyncpg  # noqa: E402
import httpx  # noqa: E402
import pytest  # noqa: E402
from sqlmodel import SQLModel  # noqa: E402

import server.shared.models  # noqa: E402,F401
from dq_contracts import Role  # noqa: E402
from server.core.database import get_engine, get_sessionmaker  # noqa: E402
from server.core.security import hash_password  # noqa: E402
from server.main import create_app  # noqa: E402
from server.modules.institutions.models import Institution  # noqa: E402
from server.modules.users.models import User  # noqa: E402

PASSWORD = "correct horse battery"


@pytest.fixture(scope="session", autouse=True)
async def database() -> AsyncIterator[None]:
    admin_dsn = BASE_URL.replace("postgresql+asyncpg", "postgresql").rsplit("/", 1)[0] + "/postgres"
    conn = await asyncpg.connect(admin_dsn)
    await conn.execute(f'DROP DATABASE IF EXISTS "{TEST_DB}" WITH (FORCE)')
    await conn.execute(f'CREATE DATABASE "{TEST_DB}"')
    await conn.close()

    async with get_engine().begin() as c:
        await c.run_sync(SQLModel.metadata.create_all)
    yield
    await get_engine().dispose()


@pytest.fixture
async def client() -> AsyncIterator[httpx.AsyncClient]:
    transport = httpx.ASGITransport(app=create_app())
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        yield c


MakeUser = Callable[..., Awaitable[User]]


@pytest.fixture
def make_user() -> MakeUser:
    async def _make(role: Role = Role.ANALYST, grace_days: int = 7, **overrides: Any) -> User:
        async with get_sessionmaker()() as session:
            inst = Institution(name="Test Bank", slug=f"bank-{uuid4().hex[:8]}", offline_grace_days=grace_days)
            session.add(inst)
            await session.flush()
            user = User(
                institution_id=inst.id,
                email=f"user-{uuid4().hex[:8]}@bank.test",
                full_name="Test User",
                password_hash=hash_password(PASSWORD),
                role=role,
                **overrides,
            )
            session.add(user)
            await session.commit()
            return user

    return _make


def device_payload(device_id: object | None = None) -> dict[str, Any]:
    return {"id": str(device_id or uuid4()), "name": "test-laptop", "platform": "macOS-15", "appVersion": "0.1.0"}
