from typing import Annotated

from fastapi import APIRouter, Depends
from sqlmodel.ext.asyncio.session import AsyncSession

from dq_contracts import AuditBatch, AuditSyncAck
from server.core.database import get_session
from server.modules.auth.deps import CurrentPrincipal
from server.modules.sync import services

router = APIRouter(prefix="/sync", tags=["sync"])


@router.post("/audit", response_model=AuditSyncAck)
async def upload_audit(
    batch: AuditBatch, principal: CurrentPrincipal, session: Annotated[AsyncSession, Depends(get_session)]
) -> AuditSyncAck:
    """Append a batch of the device's audit events (idempotent, chain-verified)."""
    return await services.ingest_audit(session, principal, batch)
