from uuid import UUID, uuid4

from sqlmodel import Field, SQLModel

from server.shared.columns import datetime, timestamp


class Institution(SQLModel, table=True):
    """A customer organisation. Every user belongs to exactly one; billing is per institution."""

    __tablename__ = "institutions"

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    name: str = Field(max_length=200)
    slug: str = Field(max_length=100, unique=True, index=True)
    offline_grace_days: int = Field(default=7, description="how long a desktop install may work without contacting us")
    seat_limit: int | None = Field(default=None, description="max active users; None = unlimited")
    findings_sync_enabled: bool = True
    is_active: bool = True
    created_at: datetime = timestamp()
