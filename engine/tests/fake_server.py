"""In-memory stand-in for the central server (httpx MockTransport).

Signs real Ed25519 offline leases so the engine's verification code runs for
real. Flip `online = False` to simulate losing the network.
"""

import json
import secrets
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

import httpx
import jwt
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from dq_contracts import GENESIS_HASH, AuditEvent, LeaseClaims, Role, compute_event_hash

PASSWORD = "s3cret-pass"


class FakeServer:
    def __init__(self) -> None:
        self.key = Ed25519PrivateKey.generate()
        self.kid = "test-key"
        self.online = True
        self.grace_days = 7
        self.access_minutes = 15
        self.user_id = uuid4()
        self.institution_id = uuid4()
        self.email = "analyst@bank.test"
        self.role = Role.ANALYST
        self.disabled = False
        self.refresh_tokens: dict[str, bool] = {}  # token -> still valid
        self.audit: list[AuditEvent] = []
        self.calls: list[str] = []

    def transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self.handle)

    def handle(self, request: httpx.Request) -> httpx.Response:
        self.calls.append(request.url.path)
        if not self.online:
            raise httpx.ConnectError("network down", request=request)
        body = json.loads(request.content) if request.content else {}
        match request.url.path:
            case "/api/auth/jwks":
                return httpx.Response(200, json={"keys": [self._jwk()]})
            case "/api/auth/login":
                if body["email"] != self.email or body["password"] != PASSWORD:
                    return httpx.Response(401, json={"detail": "Invalid email or password"})
                if self.disabled:
                    return httpx.Response(403, json={"detail": "Your account has been disabled"})
                return httpx.Response(200, json=self._tokens(UUID(body["device"]["id"])))
            case "/api/auth/refresh":
                token = body["refreshToken"]
                if not self.refresh_tokens.get(token):
                    return httpx.Response(401, json={"detail": "Session expired"})
                self.refresh_tokens[token] = False
                if self.disabled:
                    return httpx.Response(403, json={"detail": "Your account has been disabled"})
                return httpx.Response(200, json=self._tokens(UUID(body["deviceId"])))
            case "/api/auth/logout":
                self.refresh_tokens[body["refreshToken"]] = False
                return httpx.Response(204)
            case "/api/sync/audit":
                if self.disabled:
                    return httpx.Response(403, json={"detail": "This device has been revoked by your administrator"})
                if not request.headers.get("authorization", "").startswith("Bearer access-"):
                    return httpx.Response(401, json={"detail": "bad token"})
                return httpx.Response(200, json=self._ingest(body))
        return httpx.Response(404, json={"detail": "not found"})

    def _ingest(self, body: dict[str, Any]) -> dict[str, Any]:
        known = {e.id for e in self.audit}
        accepted = dup = 0
        chain_ok = True
        for raw in body["events"]:
            event = AuditEvent.model_validate(raw)
            if event.id in known:
                dup += 1
                continue
            prev = self.audit[-1].hash if self.audit else GENESIS_HASH
            if event.prev_hash != prev or compute_event_hash(event.hashed_payload()) != event.hash:
                chain_ok = False
            self.audit.append(event)
            accepted += 1
        last = self.audit[-1].seq if self.audit else 0
        return {"accepted": accepted, "duplicates": dup, "lastSeq": last, "chainOk": chain_ok}

    def _jwk(self) -> dict[str, Any]:
        jwk: dict[str, Any] = json.loads(jwt.algorithms.OKPAlgorithm.to_jwk(self.key.public_key()))
        return jwk | {"kid": self.kid, "alg": "EdDSA", "use": "sig"}

    def _tokens(self, device_id: UUID) -> dict[str, Any]:
        now = datetime.now(UTC)
        lease_exp = now + timedelta(days=self.grace_days)
        claims = LeaseClaims(
            sub=self.user_id,
            email=self.email,
            name="Ana Lyst",
            role=self.role,
            institution_id=self.institution_id,
            institution_name="Test Bank",
            device_id=device_id,
            iat=int(now.timestamp()),
            exp=int(lease_exp.timestamp()),
        )
        lease = jwt.encode(
            claims.model_dump(mode="json") | {"typ": "offline_lease"}, self.key, "EdDSA", headers={"kid": self.kid}
        )
        refresh = secrets.token_urlsafe(16)
        self.refresh_tokens[refresh] = True
        return {
            "accessToken": f"access-{secrets.token_hex(4)}",
            "accessExpiresAt": (now + timedelta(minutes=self.access_minutes)).isoformat(),
            "refreshToken": refresh,
            "refreshExpiresAt": (now + timedelta(days=30)).isoformat(),
            "offlineLease": lease,
            "offlineLeaseExpiresAt": lease_exp.isoformat(),
            "user": {
                "id": str(self.user_id),
                "email": self.email,
                "fullName": "Ana Lyst",
                "role": self.role.value,
                "institution": {"id": str(self.institution_id), "name": "Test Bank"},
            },
        }
