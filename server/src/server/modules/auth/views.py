from typing import Annotated, Any

from fastapi import APIRouter, Depends, status
from sqlmodel.ext.asyncio.session import AsyncSession

from dq_contracts import LoginRequest, LogoutRequest, RefreshRequest, TokenResponse, UserProfile
from server.core.database import get_session
from server.core.keys import get_signing_key
from server.modules.auth import services
from server.modules.auth.deps import CurrentPrincipal

router = APIRouter(prefix="/auth", tags=["auth"])
Session = Annotated[AsyncSession, Depends(get_session)]


@router.post("/login", response_model=TokenResponse)
async def login(req: LoginRequest, session: Session) -> TokenResponse:
    """Sign in from a desktop install. Registers the device on first use and returns an offline lease."""
    return await services.login(session, req)


@router.post("/refresh", response_model=TokenResponse)
async def refresh(req: RefreshRequest, session: Session) -> TokenResponse:
    """Rotate the refresh token, issue a new access token and renew the offline lease."""
    return await services.refresh(session, req)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(req: LogoutRequest, session: Session) -> None:
    await services.logout(session, req.refresh_token)


@router.get("/me", response_model=UserProfile)
async def me(principal: CurrentPrincipal, session: Session) -> UserProfile:
    return await services.get_profile(session, principal.user_id)


@router.get("/jwks")
async def jwks() -> dict[str, Any]:
    """Public key(s) for verifying offline leases on the device."""
    return {"keys": [get_signing_key().jwk()]}
