from datetime import datetime

from dq_contracts import ApiModel


class SyncStatus(ApiModel):
    pending: int
    last_synced_at: datetime | None
    last_attempt_at: datetime | None
    last_error: str | None
    server_reachable: bool | None
