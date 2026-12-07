from fastapi import APIRouter

from server.modules.auth.views import router as auth_router
from server.modules.sync.views import router as sync_router

api_router = APIRouter(prefix="/api")
api_router.include_router(auth_router)
api_router.include_router(sync_router)
