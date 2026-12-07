"""Models shared between the local engine and the central server.

Anything that crosses the engine ⇄ server boundary (sign-in, sync batches,
audit events, findings) is defined here once so both sides validate the same shape.
"""

from dq_contracts.auth import (
    ACCESS_TOKEN_TYPE,
    LEASE_TOKEN_TYPE,
    DeviceInfo,
    Email,
    InstitutionSummary,
    LeaseClaims,
    LoginRequest,
    LogoutRequest,
    RefreshRequest,
    Role,
    TokenResponse,
    UserProfile,
)
from dq_contracts.base import ApiModel
from dq_contracts.health import HealthResponse, ServiceName
from dq_contracts.sync import GENESIS_HASH, AuditBatch, AuditEvent, AuditSyncAck, compute_event_hash

CONTRACTS_VERSION = "0.2.0"

__all__ = [
    "ACCESS_TOKEN_TYPE",
    "CONTRACTS_VERSION",
    "GENESIS_HASH",
    "LEASE_TOKEN_TYPE",
    "ApiModel",
    "AuditBatch",
    "AuditEvent",
    "AuditSyncAck",
    "DeviceInfo",
    "Email",
    "HealthResponse",
    "InstitutionSummary",
    "LeaseClaims",
    "LoginRequest",
    "LogoutRequest",
    "RefreshRequest",
    "Role",
    "ServiceName",
    "TokenResponse",
    "UserProfile",
    "compute_event_hash",
]
