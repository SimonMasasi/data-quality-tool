"""Session-token guard for the localhost API.

The engine listens on 127.0.0.1 only, but any local process could still reach
that port. Every request must carry the per-launch token the desktop shell
generated, so only our webview can drive the engine.
"""

import hmac

from starlette.types import ASGIApp, Receive, Scope, Send

# Paths reachable without the token. /health exposes nothing sensitive and lets
# tooling probe liveness.
PUBLIC_PATHS = frozenset({"/health"})


class SessionTokenMiddleware:
    def __init__(self, app: ASGIApp, token: str) -> None:
        self.app = app
        self._expected = f"Bearer {token}".encode()

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope["path"] in PUBLIC_PATHS or scope["method"] == "OPTIONS":
            await self.app(scope, receive, send)
            return

        presented = dict(scope["headers"]).get(b"authorization", b"")
        if hmac.compare_digest(presented, self._expected):
            await self.app(scope, receive, send)
            return

        await send(
            {
                "type": "http.response.start",
                "status": 401,
                "headers": [(b"content-type", b"application/json"), (b"www-authenticate", b"Bearer")],
            }
        )
        await send({"type": "http.response.body", "body": b'{"detail":"Invalid or missing session token"}'})
