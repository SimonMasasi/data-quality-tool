"""Sign-in, token refresh (with rotation) and sign-out."""

from datetime import datetime, timedelta
from uuid import UUID, uuid4

from fastapi import HTTPException, status
from sqlalchemy import update
from sqlmodel import col, select
from sqlmodel.ext.asyncio.session import AsyncSession

from dq_contracts import (
    DeviceInfo,
    InstitutionSummary,
    LeaseClaims,
    LoginRequest,
    RefreshRequest,
    TokenResponse,
    UserProfile,
)
from server.core.config import get_settings
from server.core.security import (
    hash_refresh_token,
    issue_access_token,
    issue_offline_lease,
    new_refresh_token,
    verify_password,
)
from server.modules.auth.models import RefreshToken
from server.modules.devices.models import Device
from server.modules.institutions.models import Institution
from server.modules.users.models import User
from server.shared.time import utcnow

INVALID_CREDENTIALS = HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid email or password")
INVALID_REFRESH = HTTPException(status.HTTP_401_UNAUTHORIZED, "Session expired, please sign in again")


async def login(session: AsyncSession, req: LoginRequest) -> TokenResponse:
    user = (await session.exec(select(User).where(User.email == req.email.lower()))).first()
    if not verify_password(user.password_hash if user else None, req.password) or user is None:
        raise INVALID_CREDENTIALS

    institution = await session.get(Institution, user.institution_id)
    _ensure_active(user, institution)
    assert institution is not None
    device = await _register_device(session, req.device, user)

    now = utcnow()
    user.last_login_at = now
    response = await _issue_tokens(session, user, institution, device, family_id=uuid4(), now=now)
    await session.commit()
    return response


async def refresh(session: AsyncSession, req: RefreshRequest) -> TokenResponse:
    now = utcnow()
    token = (
        await session.exec(
            select(RefreshToken)
            .where(RefreshToken.token_hash == hash_refresh_token(req.refresh_token))
            .with_for_update()
        )
    ).first()
    if token is None or token.device_id != req.device_id:
        raise INVALID_REFRESH
    if token.used_at is not None or token.revoked_at is not None:
        # A used token came back: someone holds a copy. Kill the whole family.
        await _revoke_family(session, token.family_id, now)
        await session.commit()
        raise INVALID_REFRESH
    if token.expires_at <= now:
        raise INVALID_REFRESH

    user = await session.get(User, token.user_id)
    institution = await session.get(Institution, user.institution_id) if user else None
    device = await session.get(Device, token.device_id)
    assert user is not None and device is not None
    _ensure_active(user, institution)
    assert institution is not None
    if device.revoked_at is not None:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "This device has been revoked by your administrator")

    token.used_at = now
    device.last_seen_at = now
    response = await _issue_tokens(session, user, institution, device, family_id=token.family_id, now=now)
    await session.commit()
    return response


async def logout(session: AsyncSession, refresh_token: str) -> None:
    token = (
        await session.exec(select(RefreshToken).where(RefreshToken.token_hash == hash_refresh_token(refresh_token)))
    ).first()
    if token is not None:
        await _revoke_family(session, token.family_id, utcnow())
        await session.commit()


async def get_profile(session: AsyncSession, user_id: UUID) -> UserProfile:
    user = await session.get(User, user_id)
    institution = await session.get(Institution, user.institution_id) if user else None
    _ensure_active(user, institution)
    assert user is not None and institution is not None
    return _profile(user, institution)


def _ensure_active(user: User | None, institution: Institution | None) -> None:
    if user is None or institution is None:
        raise INVALID_CREDENTIALS
    if not user.is_active:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Your account has been disabled")
    if not institution.is_active:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Your institution's access has been suspended")


async def _register_device(session: AsyncSession, info: DeviceInfo, user: User) -> Device:
    now = utcnow()
    device = await session.get(Device, info.id)
    if device is None:
        device = Device(
            id=info.id,
            institution_id=user.institution_id,
            last_user_id=user.id,
            name=info.name,
            platform=info.platform,
            app_version=info.app_version,
        )
        session.add(device)
        await session.flush()
        return device
    if device.institution_id != user.institution_id:
        raise HTTPException(status.HTTP_409_CONFLICT, "This installation is registered to a different institution")
    if device.revoked_at is not None:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "This device has been revoked by your administrator")
    device.last_user_id = user.id
    device.name, device.platform, device.app_version = info.name, info.platform, info.app_version
    device.last_seen_at = now
    return device


async def _issue_tokens(
    session: AsyncSession, user: User, institution: Institution, device: Device, *, family_id: UUID, now: datetime
) -> TokenResponse:
    settings = get_settings()
    access, access_exp = issue_access_token(
        user_id=user.id, institution_id=institution.id, device_id=device.id, role=user.role, now=now
    )
    refresh_plain, refresh_hash = new_refresh_token()
    refresh_exp = now + timedelta(days=settings.refresh_token_days)
    session.add(
        RefreshToken(
            family_id=family_id,
            user_id=user.id,
            device_id=device.id,
            token_hash=refresh_hash,
            expires_at=refresh_exp,
        )
    )
    lease_exp = now + timedelta(days=institution.offline_grace_days)
    lease = issue_offline_lease(
        LeaseClaims(
            sub=user.id,
            email=user.email,
            name=user.full_name,
            role=user.role,
            institution_id=institution.id,
            institution_name=institution.name,
            device_id=device.id,
            iat=int(now.timestamp()),
            exp=int(lease_exp.timestamp()),
        )
    )
    return TokenResponse(
        access_token=access,
        access_expires_at=access_exp,
        refresh_token=refresh_plain,
        refresh_expires_at=refresh_exp,
        offline_lease=lease,
        offline_lease_expires_at=lease_exp,
        user=_profile(user, institution),
    )


async def _revoke_family(session: AsyncSession, family_id: UUID, now: datetime) -> None:
    await session.exec(
        update(RefreshToken)
        .where(col(RefreshToken.family_id) == family_id, col(RefreshToken.revoked_at).is_(None))
        .values(revoked_at=now)
    )


def _profile(user: User, institution: Institution) -> UserProfile:
    return UserProfile(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        role=user.role,
        institution=InstitutionSummary(id=institution.id, name=institution.name),
    )
