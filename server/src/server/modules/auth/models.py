from uuid import UUID, uuid4

from sqlmodel import Field, SQLModel

from server.shared.columns import datetime, timestamp


class RefreshToken(SQLModel, table=True):
    """Single-use refresh tokens. Each refresh rotates to a new token in the same family;
    presenting an already-used token revokes the whole family (theft detection)."""

    __tablename__ = "refresh_tokens"

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    family_id: UUID = Field(index=True)
    user_id: UUID = Field(foreign_key="users.id", index=True)
    device_id: UUID = Field(foreign_key="devices.id", index=True)
    token_hash: str = Field(max_length=64, unique=True, index=True)
    created_at: datetime = timestamp()
    expires_at: datetime = timestamp(default_now=False)
    used_at: datetime | None = timestamp(nullable=True)
    revoked_at: datetime | None = timestamp(nullable=True)
