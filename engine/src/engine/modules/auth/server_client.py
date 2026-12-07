"""HTTP client for the central server."""

from typing import Any
from uuid import UUID

import httpx

from dq_contracts import AuditBatch, AuditSyncAck, DeviceInfo, LoginRequest, RefreshRequest, TokenResponse


class ServerUnreachable(Exception):
    """No network, DNS failure, timeout, or the server is down: treat as offline."""


class ServerRejected(Exception):
    def __init__(self, status: int, detail: str) -> None:
        super().__init__(f"{status}: {detail}")
        self.status = status
        self.detail = detail


class ServerClient:
    def __init__(self, base_url: str, timeout: float, transport: httpx.BaseTransport | None = None) -> None:
        self._client = httpx.Client(base_url=base_url.rstrip("/"), timeout=timeout, transport=transport)

    @property
    def base_url(self) -> str:
        return str(self._client.base_url)

    def close(self) -> None:
        self._client.close()

    def login(self, email: str, password: str, device: DeviceInfo) -> TokenResponse:
        req = LoginRequest(email=email, password=password, device=device)
        return TokenResponse.model_validate(self._post("/api/auth/login", req.model_dump(mode="json")))

    def refresh(self, refresh_token: str, device_id: UUID) -> TokenResponse:
        req = RefreshRequest(refresh_token=refresh_token, device_id=device_id)
        return TokenResponse.model_validate(self._post("/api/auth/refresh", req.model_dump(mode="json")))

    def logout(self, refresh_token: str) -> None:
        self._post("/api/auth/logout", {"refreshToken": refresh_token})

    def jwks(self) -> dict[str, Any]:
        body: dict[str, Any] = self._request("GET", "/api/auth/jwks")
        return body

    def upload_audit(self, batch: AuditBatch, access_token: str) -> AuditSyncAck:
        body = self._post("/api/sync/audit", batch.model_dump(mode="json"), access_token=access_token)
        return AuditSyncAck.model_validate(body)

    def _post(self, path: str, body: dict[str, Any], access_token: str | None = None) -> Any:
        return self._request("POST", path, json=body, access_token=access_token)

    def _request(self, method: str, path: str, *, access_token: str | None = None, **kwargs: Any) -> Any:
        headers = {"Authorization": f"Bearer {access_token}"} if access_token else {}
        try:
            res = self._client.request(method, path, headers=headers, **kwargs)
        except httpx.TransportError as exc:
            raise ServerUnreachable(str(exc) or type(exc).__name__) from exc
        if res.status_code >= 500:
            raise ServerUnreachable(f"server error {res.status_code}")
        if res.status_code >= 400:
            try:
                detail = res.json().get("detail", res.reason_phrase)
            except ValueError:
                detail = res.reason_phrase
            raise ServerRejected(res.status_code, str(detail))
        return res.json() if res.content else None
