from fastapi import APIRouter, status
from starlette.concurrency import run_in_threadpool

from engine.core.context import Ctx
from engine.modules.connections.dtos import (
    ConnectionCreate,
    ConnectionOut,
    ConnectionTestRequest,
    ConnectionTestResult,
    ConnectionUpdate,
)

router = APIRouter(prefix="/connections", tags=["connections"])


@router.get("", response_model=list[ConnectionOut])
def list_connections(ctx: Ctx) -> list[ConnectionOut]:
    return ctx.connections.list(ctx.auth.require_session())


@router.post("", response_model=ConnectionOut, status_code=status.HTTP_201_CREATED)
def create_connection(body: ConnectionCreate, ctx: Ctx) -> ConnectionOut:
    return ctx.connections.create(ctx.auth.require_session(), body)


@router.post("/test", response_model=ConnectionTestResult)
async def test_unsaved(body: ConnectionTestRequest, ctx: Ctx) -> ConnectionTestResult:
    user = ctx.auth.require_session()
    return await run_in_threadpool(
        ctx.connections.test_params, user, body.dialect, body.host, body.port, body.database, body.username,
        body.password,
    )  # fmt: skip


@router.get("/{connection_id}", response_model=ConnectionOut)
def get_connection(connection_id: str, ctx: Ctx) -> ConnectionOut:
    return ctx.connections.get(ctx.auth.require_session(), connection_id)


@router.put("/{connection_id}", response_model=ConnectionOut)
def update_connection(connection_id: str, body: ConnectionUpdate, ctx: Ctx) -> ConnectionOut:
    return ctx.connections.update(ctx.auth.require_session(), connection_id, body)


@router.delete("/{connection_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_connection(connection_id: str, ctx: Ctx) -> None:
    ctx.connections.delete(ctx.auth.require_session(), connection_id)


@router.post("/{connection_id}/test", response_model=ConnectionTestResult)
async def test_saved(connection_id: str, ctx: Ctx) -> ConnectionTestResult:
    user = ctx.auth.require_session()
    return await run_in_threadpool(ctx.connections.test_saved, user, connection_id)
