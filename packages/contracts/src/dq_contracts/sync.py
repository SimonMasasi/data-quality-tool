"""Audit-log sync: the engine uploads its hash-chained audit log to the server.

Each device keeps its own chain: event ``n`` stores the hash of event ``n-1`` in
``prev_hash`` and its own hash in ``hash``. :func:`compute_event_hash` is the one
definition of that hash, so the engine (writer) and server (verifier) always agree.
"""

import hashlib
import json
from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import Field

from dq_contracts.base import ApiModel

GENESIS_HASH = "0" * 64


class AuditEvent(ApiModel):
    id: UUID
    device_id: UUID
    seq: int = Field(ge=1, description="1-based position in this device's chain")
    occurred_at: datetime
    user_id: UUID | None
    institution_id: UUID | None
    action: str = Field(max_length=100, description="dotted verb, e.g. connection.created")
    entity_type: str | None = Field(default=None, max_length=100)
    entity_id: str | None = Field(default=None, max_length=200)
    details: dict[str, Any] = Field(default_factory=dict)
    prev_hash: str = Field(min_length=64, max_length=64)
    hash: str = Field(min_length=64, max_length=64)

    def hashed_payload(self) -> dict[str, Any]:
        return self.model_dump(mode="json", by_alias=False, exclude={"hash"})


def compute_event_hash(payload: dict[str, Any]) -> str:
    """SHA-256 over canonical JSON of every field except ``hash`` (which includes ``prev_hash``)."""
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


class AuditBatch(ApiModel):
    device_id: UUID
    events: list[AuditEvent] = Field(max_length=1000)


class AuditSyncAck(ApiModel):
    accepted: int
    duplicates: int
    last_seq: int = Field(description="highest seq the server now holds for this device")
    chain_ok: bool = Field(description="false if the uploaded events did not continue the stored chain")
