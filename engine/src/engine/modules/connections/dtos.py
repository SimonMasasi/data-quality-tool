from datetime import datetime
from enum import StrEnum
from typing import Any

from pydantic import Field

from dq_contracts import ApiModel
from engine.shared.dialects import Dialect


class WriteAccess(StrEnum):
    """Whether the connection's account could modify data (we never do; read-only accounts are recommended)."""

    NONE = "none"
    DETECTED = "detected"
    UNKNOWN = "unknown"


class ConnectionParams(ApiModel):
    dialect: Dialect
    host: str = Field(min_length=1, max_length=255)
    port: int = Field(ge=1, le=65535)
    database: str = Field(min_length=1, max_length=255, description="database name; for Oracle, the service name")
    username: str = Field(min_length=1, max_length=255)


class ConnectionCreate(ConnectionParams):
    name: str = Field(min_length=1, max_length=200)
    password: str = Field(min_length=1, max_length=1024)
    options: dict[str, Any] = Field(default_factory=dict)


class ConnectionUpdate(ConnectionParams):
    name: str = Field(min_length=1, max_length=200)
    password: str | None = Field(default=None, max_length=1024, description="omit to keep the saved password")
    options: dict[str, Any] = Field(default_factory=dict)


class ConnectionTestRequest(ConnectionParams):
    password: str = Field(min_length=1, max_length=1024)


class ConnectionOut(ConnectionParams):
    id: str
    name: str
    options: dict[str, Any]
    created_at: datetime
    updated_at: datetime
    last_tested_at: datetime | None
    last_test_ok: bool | None
    write_access: WriteAccess | None


class ConnectionTestResult(ApiModel):
    ok: bool
    latency_ms: int | None = None
    server_version: str | None = None
    write_access: WriteAccess | None = None
    error: str | None = None
