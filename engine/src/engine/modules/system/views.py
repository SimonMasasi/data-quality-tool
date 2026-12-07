import platform
import sys

from fastapi import APIRouter, Request
from starlette.concurrency import run_in_threadpool

from engine import __version__
from engine.modules.system.dtos import SystemInfo
from engine.modules.system.self_check import run_self_check

router = APIRouter(prefix="/system", tags=["system"])


@router.get("/info", response_model=SystemInfo)
async def system_info(request: Request) -> SystemInfo:
    """Engine diagnostics: versions and a live check of each native library."""
    libraries = await run_in_threadpool(run_self_check)
    return SystemInfo(
        engine_version=__version__,
        python_version=sys.version.split()[0],
        platform=platform.platform(),
        data_dir=str(request.app.state.settings.data_dir),
        libraries=libraries,
    )
