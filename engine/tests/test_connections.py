import httpx
from sqlalchemy import text

from engine.core.context import EngineContext
from engine.modules.connections.services import password_key

PG = {
    "name": "Warehouse",
    "dialect": "postgresql",
    "host": "db.internal",
    "port": 5432,
    "database": "sales",
    "username": "reader",
    "password": "hunter2-pw",
}


async def test_connection_crud_keeps_password_out_of_sqlite(signed_in: httpx.AsyncClient, ctx: EngineContext) -> None:
    created = await signed_in.post("/api/connections", json=PG)
    assert created.status_code == 201, created.text
    conn = created.json()
    assert "password" not in conn
    assert ctx.secrets.get(password_key(conn["id"])) == "hunter2-pw"
    with ctx.db.engine.connect() as c:
        dump = "\n".join(c.connection.iterdump())  # type: ignore[attr-defined]
    assert "hunter2-pw" not in dump

    listed = (await signed_in.get("/api/connections")).json()
    assert [c["name"] for c in listed] == ["Warehouse"]

    updated = await signed_in.put(f"/api/connections/{conn['id']}", json=PG | {"name": "DW", "password": None})
    assert updated.json()["name"] == "DW"
    assert ctx.secrets.get(password_key(conn["id"])) == "hunter2-pw"  # kept

    assert (await signed_in.delete(f"/api/connections/{conn['id']}")).status_code == 204
    assert ctx.secrets.get(password_key(conn["id"])) is None
    assert (await signed_in.get(f"/api/connections/{conn['id']}")).status_code == 404


async def test_connection_changes_are_audited(signed_in: httpx.AsyncClient, ctx: EngineContext) -> None:
    conn = (await signed_in.post("/api/connections", json=PG)).json()
    await signed_in.delete(f"/api/connections/{conn['id']}")
    actions = [e.action for e in ctx.audit.pending(100)]
    assert actions[-2:] == ["connection.created", "connection.deleted"]
    details = ctx.audit.pending(100)[-1].details
    assert "hunter2-pw" not in str(details)


async def test_unreachable_database_reports_error_without_password(signed_in: httpx.AsyncClient) -> None:
    body = {k: PG[k] for k in ("dialect", "port", "database", "username", "password")} | {
        "host": "127.0.0.1",
        "port": 1,
    }
    res = await signed_in.post("/api/connections/test", json=body)
    assert res.status_code == 200
    result = res.json()
    assert result["ok"] is False and result["error"]
    assert "hunter2-pw" not in result["error"]


async def test_users_only_see_their_own_connections(signed_in: httpx.AsyncClient, ctx: EngineContext) -> None:
    conn = (await signed_in.post("/api/connections", json=PG)).json()
    with ctx.db.engine.begin() as c:
        c.execute(text("UPDATE connections SET owner_user_id = 'someone-else'"))
    assert (await signed_in.get("/api/connections")).json() == []
    assert (await signed_in.get(f"/api/connections/{conn['id']}")).status_code == 404
