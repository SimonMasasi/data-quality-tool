from fastapi import APIRouter, status
from starlette.concurrency import run_in_threadpool

from engine.core.context import Ctx
from engine.modules.auth.dtos import AuthState, LoginBody, ServerUrlBody, SessionInfo

router = APIRouter(prefix="/auth", tags=["auth"])


@router.get("/state", response_model=AuthState)
def state(ctx: Ctx) -> AuthState:
    """Everything the sign-in screen needs: server URL, current session, users known on this device."""
    return ctx.auth.state()


@router.post("/login", response_model=SessionInfo)
async def login(body: LoginBody, ctx: Ctx) -> SessionInfo:
    """Sign in online, or offline with a still-valid lease when the server can't be reached."""
    info = await run_in_threadpool(ctx.auth.login, str(body.email), body.password)
    ctx.sync.nudge()
    return info


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(ctx: Ctx) -> None:
    await run_in_threadpool(ctx.sync.sync_once)  # flush pending audit while we still hold a token
    await run_in_threadpool(ctx.auth.logout)


@router.put("/server", response_model=AuthState)
def set_server(body: ServerUrlBody, ctx: Ctx) -> AuthState:
    ctx.auth.set_server_url(body.server_url)
    return ctx.auth.state()
