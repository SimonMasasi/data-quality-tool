"""Password hashing and token issuing/verification."""

import hashlib
import secrets
from datetime import datetime, timedelta
from typing import Any
from uuid import UUID

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

from dq_contracts import ACCESS_TOKEN_TYPE, LEASE_TOKEN_TYPE, LeaseClaims, Role
from server.core.config import get_settings
from server.core.keys import get_signing_key

_hasher = PasswordHasher()
# Verified against when the email is unknown, so a miss costs the same time as a hit.
_DUMMY_HASH = _hasher.hash("timing-equaliser")


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password_hash: str | None, password: str) -> bool:
    try:
        return _hasher.verify(password_hash or _DUMMY_HASH, password) and password_hash is not None
    except (VerificationError, InvalidHashError):
        return False


def new_refresh_token() -> tuple[str, str]:
    """Return (token for the client, sha256 hex stored server-side)."""
    token = secrets.token_urlsafe(48)
    return token, hash_refresh_token(token)


def hash_refresh_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _sign(claims: dict[str, Any]) -> str:
    key = get_signing_key()
    return jwt.encode(claims, key.private_key, algorithm="EdDSA", headers={"kid": key.kid})


def issue_access_token(
    *, user_id: UUID, institution_id: UUID, device_id: UUID, role: Role, now: datetime
) -> tuple[str, datetime]:
    settings = get_settings()
    expires = now + timedelta(minutes=settings.access_token_minutes)
    token = _sign(
        {
            "iss": settings.issuer,
            "typ": ACCESS_TOKEN_TYPE,
            "sub": str(user_id),
            "inst": str(institution_id),
            "dev": str(device_id),
            "role": Role(role).value,
            "iat": int(now.timestamp()),
            "exp": int(expires.timestamp()),
        }
    )
    return token, expires


def issue_offline_lease(claims: LeaseClaims) -> str:
    payload = claims.model_dump(mode="json") | {"iss": get_settings().issuer, "typ": LEASE_TOKEN_TYPE}
    return _sign(payload)


def decode_access_token(token: str) -> dict[str, Any]:
    """Verify signature, expiry, issuer and token type. Raises jwt.InvalidTokenError."""
    key = get_signing_key()
    claims: dict[str, Any] = jwt.decode(
        token,
        key.public_key,
        algorithms=["EdDSA"],
        issuer=get_settings().issuer,
        options={"require": ["exp", "iat", "sub", "typ"]},
    )
    if claims.get("typ") != ACCESS_TOKEN_TYPE:
        raise jwt.InvalidTokenError("not an access token")
    return claims
