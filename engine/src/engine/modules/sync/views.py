from fastapi import APIRouter
from starlette.concurrency import run_in_threadpool

from engine.core.context import Ctx
from engine.modules.sync.dtos import SyncStatus

router = APIRouter(prefix="/sync", tags=["sync"])


@router.get("/status", response_model=SyncStatus)
def status(ctx: Ctx) -> SyncStatus:
    return ctx.sync.status()


@router.post("/run", response_model=SyncStatus)
async def run_now(ctx: Ctx) -> SyncStatus:
    """Upload pending audit events now (e.g. from a "Sync now" button)."""
    ctx.auth.require_session()
    return await run_in_threadpool(ctx.sync.sync_once)
