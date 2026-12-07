"""Integration tests against real Oracle / PostgreSQL / MySQL (docker compose `--profile sources`).

Skipped per dialect when the database is not reachable, so the suite still
passes on a machine (or CI job) without the containers.

Each database gets a `customers` table, owned by the full-rights `source`
account, and a `reader` account with SELECT only.
"""

from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any

import httpx
import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.exc import DBAPIError, OperationalError

from engine.core.context import EngineContext
from engine.shared.dialects import Dialect, build_url


@dataclass(frozen=True)
class Source:
    dialect: Dialect
    port: int
    database: str
    schema: str
    table: str
    admin: tuple[str, str]
    setup: list[str]

    def params(self, username: str, password: str) -> dict[str, Any]:
        return {
            "dialect": self.dialect.value,
            "host": "127.0.0.1",
            "port": self.port,
            "database": self.database,
            "username": username,
            "password": password,
        }


SOURCES = {
    Dialect.ORACLE: Source(
        Dialect.ORACLE,
        1521,
        "FREEPDB1",
        "SOURCE",
        "CUSTOMERS",
        ("system", "oracle"),
        [
            "CREATE TABLE IF NOT EXISTS source.customers (id NUMBER(10) PRIMARY KEY, full_name VARCHAR2(100) NOT NULL,"
            " email VARCHAR2(200), balance NUMBER(12,2), created_at DATE)",
            "COMMENT ON TABLE source.customers IS 'Retail customers'",
            "CREATE USER IF NOT EXISTS reader IDENTIFIED BY reader",
            "GRANT CREATE SESSION TO reader",
            "GRANT SELECT ON source.customers TO reader",
        ],
    ),
    Dialect.POSTGRESQL: Source(
        Dialect.POSTGRESQL,
        5440,
        "sales",
        "public",
        "customers",
        ("source", "source"),
        [
            "CREATE TABLE IF NOT EXISTS customers (id integer PRIMARY KEY, full_name varchar(100) NOT NULL,"
            " email text, balance numeric(12,2), created_at timestamptz)",
            "COMMENT ON TABLE customers IS 'Retail customers'",
            "DO $$ BEGIN IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'reader') THEN"
            " CREATE ROLE reader LOGIN PASSWORD 'reader'; END IF; END $$",
            "GRANT CONNECT ON DATABASE sales TO reader",
            "GRANT USAGE ON SCHEMA public TO reader",
            "GRANT SELECT ON customers TO reader",
        ],
    ),
    Dialect.MYSQL: Source(
        Dialect.MYSQL,
        3307,
        "sales",
        "sales",
        "customers",
        ("root", "root"),
        [
            "CREATE TABLE IF NOT EXISTS sales.customers (id int PRIMARY KEY, full_name varchar(100) NOT NULL,"
            " email varchar(200), balance decimal(12,2), created_at datetime) COMMENT 'Retail customers'",
            # %% because the driver applies %-formatting to statements
            "CREATE USER IF NOT EXISTS 'reader'@'%%' IDENTIFIED BY 'reader'",
            "GRANT SELECT ON sales.* TO 'reader'@'%%'",
        ],
    ),
}

# Account with full rights on the table (owner / ALL PRIVILEGES): source/source everywhere.
OWNER = ("source", "source")
READER = ("reader", "reader")


@pytest.fixture(params=list(SOURCES), ids=lambda d: d.value)
def source(request: pytest.FixtureRequest) -> Iterator[Source]:
    src = SOURCES[request.param]
    url = build_url(src.dialect, "127.0.0.1", src.port, src.database, *src.admin)
    connect_args = {"tcp_connect_timeout": 3.0} if src.dialect is Dialect.ORACLE else {"connect_timeout": 3}
    admin = create_engine(url, connect_args=connect_args)
    try:
        admin.connect().close()
    except (OperationalError, DBAPIError) as exc:
        admin.dispose()
        pytest.skip(f"{src.dialect.value} not reachable: {str(exc).splitlines()[0][:120]}")
    # Reachable: from here on a setup error is a real failure, not a skip.
    with admin.begin() as conn:
        for stmt in src.setup:
            conn.exec_driver_sql(stmt)
    yield src
    admin.dispose()


async def test_read_only_account_connects_with_no_write_access(signed_in: httpx.AsyncClient, source: Source) -> None:
    res = (await signed_in.post("/api/connections/test", json=source.params(*READER))).json()
    assert res["ok"], res
    assert res["writeAccess"] == "none"
    assert res["serverVersion"]


async def test_full_rights_account_is_flagged(signed_in: httpx.AsyncClient, source: Source) -> None:
    res = (await signed_in.post("/api/connections/test", json=source.params(*OWNER))).json()
    assert res["ok"], res
    assert res["writeAccess"] == "detected"


async def test_wrong_password_is_reported_cleanly(signed_in: httpx.AsyncClient, source: Source) -> None:
    res = (await signed_in.post("/api/connections/test", json=source.params("reader", "not-the-password"))).json()
    assert res["ok"] is False
    assert res["error"] and "not-the-password" not in res["error"]


async def test_discovery_schema_table_columns(signed_in: httpx.AsyncClient, source: Source) -> None:
    created = await signed_in.post(
        "/api/connections", json=source.params(*READER) | {"name": f"{source.dialect} reader"}
    )
    cid = created.json()["id"]

    schemas = (await signed_in.get(f"/api/connections/{cid}/schemas")).json()
    assert source.schema in schemas["schemas"]

    tables = (await signed_in.get(f"/api/connections/{cid}/tables", params={"schema": source.schema})).json()
    customers = next(t for t in tables if t["name"] == source.table)
    assert customers["kind"] == "table"
    assert customers["comment"] == "Retail customers"

    detail = (
        await signed_in.get(f"/api/connections/{cid}/table", params={"schema": source.schema, "name": source.table})
    ).json()
    cols = {c["name"].lower(): c for c in detail["columns"]}
    assert [c.lower() for c in detail["primaryKey"]] == ["id"]
    assert cols["id"]["category"] == "integer" and cols["id"]["primaryKey"]
    assert cols["full_name"]["category"] == "string" and cols["full_name"]["nullable"] is False
    assert cols["full_name"]["maxLength"] == 100
    assert cols["balance"]["category"] == "decimal" and cols["balance"]["scale"] == 2
    assert cols["created_at"]["category"] == "datetime"
    assert [c["position"] for c in detail["columns"]] == sorted(c["position"] for c in detail["columns"])

    missing = await signed_in.get(f"/api/connections/{cid}/table", params={"schema": source.schema, "name": "nope"})
    assert missing.status_code == 404


async def test_sessions_are_read_only_even_for_a_full_rights_account(
    signed_in: httpx.AsyncClient, ctx: EngineContext, source: Source
) -> None:
    created = await signed_in.post("/api/connections", json=source.params(*OWNER) | {"name": "owner"})
    user = ctx.auth.require_session()
    engine, _ = ctx.connections.engine(user, created.json()["id"])
    table = f"{source.schema}.{source.table}"
    with pytest.raises(DBAPIError) as err, engine.begin() as conn:
        conn.execute(text(f"INSERT INTO {table} (id, full_name) VALUES (999999, 'should not be written')"))
    assert "read" in str(err.value).lower()  # "read-only transaction" / "READ ONLY"
