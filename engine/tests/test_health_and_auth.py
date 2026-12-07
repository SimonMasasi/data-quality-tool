import httpx


async def test_health_is_public(client: httpx.AsyncClient) -> None:
    res = await client.get("/health")
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "ok"
    assert body["service"] == "engine"
    assert "contractsVersion" in body  # camelCase on the wire


async def test_api_requires_token(client: httpx.AsyncClient) -> None:
    del client.headers["Authorization"]
    assert (await client.get("/api/system/info")).status_code == 401
    bad = await client.get("/api/system/info", headers={"Authorization": "Bearer nope"})
    assert bad.status_code == 401


async def test_cors_preflight_passes_without_token(client: httpx.AsyncClient) -> None:
    res = await client.options(
        "/api/system/info",
        headers={"Origin": "tauri://localhost", "Access-Control-Request-Method": "GET"},
    )
    assert res.status_code == 200
    assert res.headers["access-control-allow-origin"] == "tauri://localhost"


async def test_system_info_runs_self_check(client: httpx.AsyncClient) -> None:
    res = await client.get("/api/system/info")
    assert res.status_code == 200
    libs = {lib["name"]: lib for lib in res.json()["libraries"]}
    failed = {name: lib["error"] for name, lib in libs.items() if not lib["ok"]}
    assert not failed, failed
    assert {"duckdb", "polars", "rapidfuzz", "oracledb"} <= libs.keys()
