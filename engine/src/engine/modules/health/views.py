from fastapi import APIRouter

from dq_contracts import CONTRACTS_VERSION, HealthResponse, ServiceName
from engine import __version__

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse)
async def health() -> HealthResponse:
    return HealthResponse(service=ServiceName.ENGINE, version=__version__, contracts_version=CONTRACTS_VERSION)
