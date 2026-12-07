from uuid import UUID, uuid4

from sqlalchemy import String
from sqlmodel import Field, SQLModel

from dq_contracts import Role
from server.shared.columns import datetime, timestamp


class User(SQLModel, table=True):
    __tablename__ = "users"

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    institution_id: UUID = Field(foreign_key="institutions.id", index=True)
    email: str = Field(max_length=320, unique=True, index=True, description="stored lower-case")
    full_name: str = Field(max_length=200)
    password_hash: str = Field(max_length=255)
    role: Role = Field(sa_type=String(20))
    is_platform_admin: bool = False
    is_active: bool = True
    created_at: datetime = timestamp()
    last_login_at: datetime | None = timestamp(nullable=True)
