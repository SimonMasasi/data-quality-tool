from typing import Any
from uuid import UUID

from sqlalchemy import Column, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import Field, SQLModel

from server.shared.columns import datetime, timestamp


class AuditEventRecord(SQLModel, table=True):
    """Audit events uploaded by desktop installs. Append-only; ids are the client's UUIDs."""

    __tablename__ = "audit_events"
    __table_args__ = (UniqueConstraint("device_id", "seq", name="uq_audit_events_device_seq"),)

    id: UUID = Field(primary_key=True)
    device_id: UUID = Field(foreign_key="devices.id", index=True)
    institution_id: UUID | None = Field(default=None, foreign_key="institutions.id", index=True)
    user_id: UUID | None = Field(default=None, foreign_key="users.id", index=True)
    seq: int
    occurred_at: datetime = timestamp(default_now=False)
    received_at: datetime = timestamp()
    action: str = Field(max_length=100, index=True)
    entity_type: str | None = Field(default=None, max_length=100)
    entity_id: str | None = Field(default=None, max_length=200)
    details: dict[str, Any] = Field(default_factory=dict, sa_column=Column(JSONB, nullable=False))
    prev_hash: str = Field(max_length=64)
    hash: str = Field(max_length=64)
    chain_ok: bool = True
