from fastapi import APIRouter

from engine.modules.auth.views import router as auth_router
from engine.modules.connections.views import router as connections_router
from engine.modules.metadata.views import router as metadata_router
from engine.modules.sync.views import router as sync_router
from engine.modules.system.views import router as system_router

# Feature routers are mounted under /api. /health is mounted at the root.
api_router = APIRouter(prefix="/api")
api_router.include_router(system_router)
api_router.include_router(auth_router)
api_router.include_router(sync_router)
api_router.include_router(connections_router)
api_router.include_router(metadata_router)
