from dataclasses import dataclass
from typing import Annotated
from uuid import UUID

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from dq_contracts import Role
from server.core.security import decode_access_token

_bearer = HTTPBearer(auto_error=False)


@dataclass(frozen=True)
class Principal:
    """The caller, as stated by a verified access token."""

    user_id: UUID
    institution_id: UUID
    device_id: UUID
    role: Role


def get_principal(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> Principal:
    if credentials is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Missing bearer token")
    try:
        claims = decode_access_token(credentials.credentials)
        return Principal(
            user_id=UUID(claims["sub"]),
            institution_id=UUID(claims["inst"]),
            device_id=UUID(claims["dev"]),
            role=Role(claims["role"]),
        )
    except (jwt.InvalidTokenError, KeyError, ValueError) as exc:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or expired access token") from exc


CurrentPrincipal = Annotated[Principal, Depends(get_principal)]
