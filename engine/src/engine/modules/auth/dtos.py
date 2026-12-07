from datetime import datetime
from enum import StrEnum

from pydantic import Field

from dq_contracts import ApiModel, Email, Role


class SessionMode(StrEnum):
    ONLINE = "online"
    OFFLINE = "offline"


class SessionUser(ApiModel):
    id: str
    email: str
    full_name: str
    role: Role
    institution_id: str
    institution_name: str


class SessionInfo(ApiModel):
    user: SessionUser
    mode: SessionMode
    lease_expires_at: datetime | None = Field(description="offline access ends at this time unless renewed online")
    can_sync: bool = Field(description="false when the server needs the user to sign in again before syncing")


class KnownUser(ApiModel):
    email: str
    full_name: str
    institution_name: str
    offline_available: bool


class AuthState(ApiModel):
    server_url: str
    device_id: str
    session: SessionInfo | None
    known_users: list[KnownUser]
    notice: str | None = Field(default=None, description="why the last session ended, if it was ended for the user")


class LoginBody(ApiModel):
    email: Email
    password: str = Field(min_length=1, max_length=1024)


class ServerUrlBody(ApiModel):
    server_url: str = Field(pattern=r"^https?://", max_length=500)
