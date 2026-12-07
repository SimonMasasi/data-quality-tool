"""Engine entrypoint.

Startup handshake with the desktop shell:
1. Bind 127.0.0.1 on an OS-assigned port (no race between picking and binding).
2. Once the app has started, print one line to stdout:
   `DQ_ENGINE_READY {"port": <port>, "pid": <pid>, "version": "<version>"}`
3. The shell reads that line, then hands the port and token to the webview.
"""

import argparse
import json
import logging
import os
import socket
import sys
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from engine import __version__
from engine.core.config import EngineSettings
from engine.core.context import EngineContext
from engine.core.errors import install_error_handlers
from engine.core.lifecycle import exit_when_stdin_closes
from engine.core.logging import configure_logging
from engine.core.security import SessionTokenMiddleware
from engine.modules.health.views import router as health_router
from engine.shared.routes import api_router

logger = logging.getLogger("engine")

READY_PREFIX = "DQ_ENGINE_READY"


def create_app(settings: EngineSettings, port: int | None = None, ctx: EngineContext | None = None) -> FastAPI:
    """Build the app. Tests pass a prebuilt `ctx` (fake keychain, fake server)."""

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        settings.data_dir.mkdir(parents=True, exist_ok=True)
        if getattr(app.state, "ctx", None) is None:
            app.state.ctx = EngineContext.build(settings)
            app.state.ctx.start()
        if port is not None:
            ready = {"port": port, "pid": os.getpid(), "version": __version__}
            print(f"{READY_PREFIX} {json.dumps(ready)}", flush=True)
        logger.info("engine %s ready (data dir: %s)", __version__, settings.data_dir)
        yield
        logger.info("engine shutting down")
        app.state.ctx.close()

    app = FastAPI(title="Data Quality Engine", version=__version__, lifespan=lifespan)
    app.state.settings = settings
    app.state.ctx = ctx
    app.include_router(health_router)
    app.include_router(api_router)
    install_error_handlers(app)

    # Middleware added last runs first: CORS must answer preflights before the
    # token check (browsers never send Authorization on a preflight).
    app.add_middleware(SessionTokenMiddleware, token=settings.token.get_secret_value())
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.allowed_origins,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    return app


def _print_self_check() -> int:
    from engine.modules.system.self_check import run_self_check

    results = run_self_check()
    for r in results:
        print(f"{'OK  ' if r.ok else 'FAIL'} {r.name:<14} {r.version or r.error}")
    return 0 if all(r.ok for r in results) else 1


def run() -> None:
    parser = argparse.ArgumentParser(prog="dq-engine")
    parser.add_argument("--port", type=int, default=0, help="port on 127.0.0.1 (0 = let the OS pick)")
    parser.add_argument("--watch-stdin", action="store_true", help="exit when stdin closes (set by the desktop shell)")
    parser.add_argument("--self-check", action="store_true", help="exercise every native library and exit")
    args = parser.parse_args()

    if args.self_check:
        sys.exit(_print_self_check())

    settings = EngineSettings()  # token comes from DQ_ENGINE_TOKEN
    configure_logging(settings.log_level, settings.logs_dir)
    if args.watch_stdin:
        exit_when_stdin_closes()

    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind(("127.0.0.1", args.port))
    port = sock.getsockname()[1]

    app = create_app(settings, port=port)
    server = uvicorn.Server(uvicorn.Config(app, log_config=None, access_log=False, lifespan="on"))
    server.run(sockets=[sock])


if __name__ == "__main__":
    run()
