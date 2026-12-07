import logging

import uvicorn
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from server import __version__
from server.core.config import ServerSettings, get_settings
from server.modules.health.views import router as health_router
from server.shared.routes import api_router


def create_app(settings: ServerSettings | None = None) -> FastAPI:
    settings = settings or get_settings()
    logging.basicConfig(level=settings.log_level.upper())

    app = FastAPI(title="Data Quality Server", version=__version__)
    app.include_router(health_router)
    app.include_router(api_router)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    return app


app = create_app()


def run() -> None:
    settings = get_settings()
    uvicorn.run("server.main:app", host=settings.host, port=settings.port)


if __name__ == "__main__":
    run()
