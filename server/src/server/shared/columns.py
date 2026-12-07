"""Column helpers for SQLModel tables."""

from datetime import datetime
from typing import Any

from sqlalchemy import DateTime
from sqlmodel import Field

from server.shared.time import utcnow


def timestamp(*, nullable: bool = False, default_now: bool = True, **kwargs: Any) -> Any:
    """A timezone-aware timestamp column (always stored as UTC)."""
    if default_now and not nullable:
        return Field(default_factory=utcnow, sa_type=DateTime(timezone=True), nullable=False, **kwargs)
    return Field(default=None, sa_type=DateTime(timezone=True), nullable=nullable, **kwargs)


__all__ = ["datetime", "timestamp"]
