from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import literal
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from dq_contracts import CONTRACTS_VERSION, HealthResponse, ServiceName
from server import __version__
from server.core.database import get_session

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse)
async def health() -> HealthResponse:
    """Liveness: the process is up."""
    return HealthResponse(service=ServiceName.SERVER, version=__version__, contracts_version=CONTRACTS_VERSION)


@router.get("/health/ready", response_model=HealthResponse)
async def ready(session: Annotated[AsyncSession, Depends(get_session)]) -> HealthResponse:
    """Readiness: the database answers."""
    try:
        await session.exec(select(literal(1)))
    except Exception as exc:
        raise HTTPException(status_code=503, detail="database unavailable") from exc
    return HealthResponse(service=ServiceName.SERVER, version=__version__, contracts_version=CONTRACTS_VERSION)
