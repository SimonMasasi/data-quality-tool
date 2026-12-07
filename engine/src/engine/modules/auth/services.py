"""Sign-in for the desktop app, online and offline.

Online (first sign-in on a device, or whenever the server is reachable):
  the server checks the password and returns tokens plus a signed offline
  lease. We verify the lease against the server's JWKS, store an Argon2id
  verifier of the password and the lease locally, and the refresh token in
  the OS keychain.

Offline (server unreachable):
  the password is checked against the local verifier and the cached lease
  must still be valid (signature checked with the cached JWKS, and not
  expired). Roles come from the lease.

While a session is open, `access_token()` refreshes in the background when
the server comes back, which also renews the lease (and turns an offline
session into an online one). A 403 from the server (user disabled, device
revoked) ends the session and wipes the local lease.
"""

import json
import logging
import platform
import socket
import threading
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from sqlalchemy import select

from dq_contracts import DeviceInfo, LeaseClaims, Role, TokenResponse
from engine import __version__
from engine.core.db import LocalDb, utcnow
from engine.core.errors import Forbidden, InvalidCredentials, SignInRequired, Unavailable
from engine.core.secrets import SecretStore
from engine.modules.audit.services import AuditLog
from engine.modules.auth.dtos import AuthState, KnownUser, SessionInfo, SessionMode, SessionUser
from engine.modules.auth.models import AppSetting, LocalUser
from engine.modules.auth.server_client import ServerClient, ServerRejected, ServerUnreachable

logger = logging.getLogger(__name__)

_hasher = PasswordHasher()
ACCESS_TOKEN_MARGIN = timedelta(seconds=60)


@dataclass
class ActiveSession:
    user: SessionUser
    mode: SessionMode
    lease_expires_at: datetime | None
    access_token: str | None = None
    access_expires_at: datetime | None = None
    needs_reauth: bool = False  # refresh token rejected: works offline, cannot sync until next sign-in


def refresh_key(user_id: str) -> str:
    return f"refresh:{user_id}"


class AuthManager:
    def __init__(
        self,
        db: LocalDb,
        secrets: SecretStore,
        audit: AuditLog,
        device_id: UUID,
        make_client: "ClientFactory",
        default_server_url: str,
    ) -> None:
        self._db = db
        self._secrets = secrets
        self._audit = audit
        self.device_id = device_id
        self._make_client = make_client
        self._default_server_url = default_server_url
        self._session: ActiveSession | None = None
        self._notice: str | None = None
        self._lock = threading.RLock()  # guards _session
        self._refresh_lock = threading.Lock()  # refresh tokens are single-use: never refresh twice at once

    # ---- state ---------------------------------------------------------------------------

    @property
    def server_url(self) -> str:
        return get_setting(self._db, "server_url") or self._default_server_url

    def set_server_url(self, url: str) -> None:
        set_setting(self._db, "server_url", url.rstrip("/"))

    def client(self) -> ServerClient:
        return self._make_client(self.server_url)

    def state(self) -> AuthState:
        now = utcnow()
        with self._db.session() as s:
            users = s.scalars(select(LocalUser).order_by(LocalUser.last_online_at.desc())).all()
            known = [
                KnownUser(
                    email=u.email,
                    full_name=u.full_name,
                    institution_name=u.institution_name,
                    offline_available=bool(u.lease_expires_at and u.lease_expires_at > now),
                )
                for u in users
            ]
        return AuthState(
            server_url=self.server_url,
            device_id=str(self.device_id),
            session=self.session_info(),
            known_users=known,
            notice=self._notice,
        )

    def session_info(self) -> SessionInfo | None:
        with self._lock:
            s = self._session
            if s is None:
                return None
            return SessionInfo(
                user=s.user, mode=s.mode, lease_expires_at=s.lease_expires_at, can_sync=not s.needs_reauth
            )

    def require_session(self, *roles: Role) -> SessionUser:
        with self._lock:
            if self._session is None:
                raise SignInRequired("Sign in to continue")
            if self._session.lease_expires_at and self._session.lease_expires_at <= utcnow():
                if self._session.mode is SessionMode.OFFLINE:
                    self._end_session("Offline access has expired. Connect to the internet and sign in again.")
                    raise SignInRequired("Offline access has expired. Connect to the internet and sign in again.")
            if roles and self._session.user.role not in roles:
                raise Forbidden("Your role does not allow this action")
            return self._session.user

    # ---- sign-in / sign-out --------------------------------------------------------------

    def login(self, email: str, password: str) -> SessionInfo:
        email = email.lower()
        device = DeviceInfo(
            id=self.device_id,
            name=socket.gethostname()[:200],
            platform=platform.platform(terse=True)[:100],
            app_version=__version__,
        )
        try:
            tokens = self.client().login(email, password, device)
        except ServerUnreachable as exc:
            logger.info("server unreachable (%s); trying offline sign-in", exc)
            return self._login_offline(email, password)
        except ServerRejected as exc:
            if exc.status == 401:
                self._record_failure(email, "invalid_credentials")
                raise InvalidCredentials("Invalid email or password") from exc
            if exc.status == 403:
                self._forget_user(email)
            raise Forbidden(exc.detail) from exc

        return self._login_online(tokens, password)

    def logout(self) -> None:
        """Lock the app for this user.

        The refresh token stays in the OS keychain: it is only ever used after
        the password has been checked again (online or offline), and keeping it
        lets an offline unlock reconnect and sync once the network is back.
        """
        with self._lock:
            s = self._session
            if s is None:
                return
            self._audit.record("auth.signed_out", user_id=s.user.id, institution_id=s.user.institution_id)
            self._session = None
            self._notice = None

    def _login_online(self, tokens: TokenResponse, password: str) -> SessionInfo:
        try:
            # Just issued by the server: check who it is for, not how long it lasts
            # (an institution may allow zero days offline).
            claims = self._verify_lease(tokens.offline_lease, refresh_jwks=True, check_expiry=False)
        except jwt.InvalidTokenError as exc:
            raise Unavailable(f"The server returned an offline lease that failed verification: {exc}") from exc
        if claims.sub != tokens.user.id:
            raise Unavailable("The server returned an inconsistent offline lease")
        user_id = str(tokens.user.id)
        now = utcnow()
        with self._db.session() as s:
            existing = s.scalar(select(LocalUser).where(LocalUser.email == tokens.user.email))
            if existing is not None and existing.id != user_id:
                s.delete(existing)  # email moved to a different account on the server
                s.flush()
            local = s.get(LocalUser, user_id) or LocalUser(id=user_id)
            local.email = tokens.user.email
            local.full_name = tokens.user.full_name
            local.role = tokens.user.role.value
            local.institution_id = str(tokens.user.institution.id)
            local.institution_name = tokens.user.institution.name
            local.password_verifier = _hasher.hash(password)
            local.lease = tokens.offline_lease
            local.lease_expires_at = tokens.offline_lease_expires_at
            local.last_online_at = now
            s.merge(local)
        self._secrets.set(refresh_key(user_id), tokens.refresh_token)

        user = SessionUser(
            id=user_id,
            email=tokens.user.email,
            full_name=tokens.user.full_name,
            role=tokens.user.role,
            institution_id=str(tokens.user.institution.id),
            institution_name=tokens.user.institution.name,
        )
        with self._lock:
            self._session = ActiveSession(
                user=user,
                mode=SessionMode.ONLINE,
                lease_expires_at=tokens.offline_lease_expires_at,
                access_token=tokens.access_token,
                access_expires_at=tokens.access_expires_at,
            )
            self._notice = None
        self._audit.record(
            "auth.signed_in", user_id=user.id, institution_id=user.institution_id, details={"mode": "online"}
        )
        info = self.session_info()
        assert info is not None
        return info

    def _login_offline(self, email: str, password: str) -> SessionInfo:
        with self._db.session() as s:
            local = s.scalar(select(LocalUser).where(LocalUser.email == email))
            if local is None:
                raise Unavailable(
                    "Can't reach the server. The first sign-in on this device needs an internet connection.",
                    code="offline_first_signin",
                )
            if local.lease is None:
                raise Unavailable(
                    "Can't reach the server, and offline access for this account was withdrawn. "
                    "Connect to the internet to sign in.",
                    code="offline_access_withdrawn",
                )
            verifier, lease, local_id = local.password_verifier, local.lease, local.id
        try:
            _hasher.verify(verifier, password)
        except (VerificationError, InvalidHashError) as exc:
            self._record_failure(email, "invalid_credentials", user_id=local_id)
            raise InvalidCredentials("Invalid email or password") from exc

        try:
            claims = self._verify_lease(lease, refresh_jwks=False)
        except jwt.ExpiredSignatureError as exc:
            raise Unavailable(
                "Offline access for this account has expired. Connect to the internet to sign in.",
                code="offline_lease_expired",
            ) from exc
        except jwt.InvalidTokenError as exc:
            logger.warning("stored offline lease failed verification: %s", exc)
            raise Unavailable(
                "Stored offline access is invalid. Connect to the internet to sign in.", code="offline_lease_invalid"
            ) from exc
        if str(claims.sub) != local_id:
            raise Unavailable("Stored offline access is invalid. Connect to the internet to sign in.")

        user = SessionUser(
            id=local_id,
            email=claims.email,
            full_name=claims.name,
            role=claims.role,
            institution_id=str(claims.institution_id),
            institution_name=claims.institution_name,
        )
        lease_exp = datetime.fromtimestamp(claims.exp, UTC)
        with self._lock:
            self._session = ActiveSession(user=user, mode=SessionMode.OFFLINE, lease_expires_at=lease_exp)
            self._notice = None
        self._audit.record(
            "auth.signed_in", user_id=user.id, institution_id=user.institution_id, details={"mode": "offline"}
        )
        info = self.session_info()
        assert info is not None
        return info

    # ---- access tokens (used by sync) ----------------------------------------------------

    def access_token(self, *, force_refresh: bool = False) -> str | None:
        """A valid access token for the signed-in user, refreshing if needed.

        Returns None when offline, signed out, or re-authentication is needed.
        """
        with self._lock:
            s = self._session
            if s is None or s.needs_reauth:
                return None
            if (
                not force_refresh
                and s.access_token
                and s.access_expires_at
                and s.access_expires_at - ACCESS_TOKEN_MARGIN > utcnow()
            ):
                return s.access_token
            user_id = s.user.id

        with self._refresh_lock:
            # Another thread may have refreshed while we waited.
            with self._lock:
                s = self._session
                if s is None or s.user.id != user_id:
                    return None
                if (
                    not force_refresh
                    and s.access_token
                    and s.access_expires_at
                    and s.access_expires_at - ACCESS_TOKEN_MARGIN > utcnow()
                ):
                    return s.access_token
            token = self._secrets.get(refresh_key(user_id))
            if token is None:
                self._mark_needs_reauth(user_id)
                return None
            try:
                tokens = self.client().refresh(token, self.device_id)
            except ServerUnreachable:
                return None
            except ServerRejected as exc:
                if exc.status == 403:
                    self._revoke_locally(user_id, exc.detail)
                else:
                    self._secrets.delete(refresh_key(user_id))
                    self._mark_needs_reauth(user_id)
                return None
            return self._apply_refresh(user_id, tokens)

    def access_revoked(self, reason: str) -> None:
        """The server refused the signed-in user or this device (403): lock the app and drop offline access."""
        with self._lock:
            user_id = self._session.user.id if self._session else None
        if user_id:
            self._revoke_locally(user_id, reason)

    def _apply_refresh(self, user_id: str, tokens: TokenResponse) -> str | None:
        try:
            self._verify_lease(tokens.offline_lease, refresh_jwks=True, check_expiry=False)
        except (jwt.InvalidTokenError, ServerUnreachable, ServerRejected):
            logger.warning("refreshed lease failed verification; keeping the previous one")
            return None
        self._secrets.set(refresh_key(user_id), tokens.refresh_token)
        with self._db.session() as s:
            local = s.get(LocalUser, user_id)
            if local is not None:
                local.lease = tokens.offline_lease
                local.lease_expires_at = tokens.offline_lease_expires_at
                local.role = tokens.user.role.value
                local.last_online_at = utcnow()
        with self._lock:
            s2 = self._session
            if s2 is None or s2.user.id != user_id:
                return None
            went_online = s2.mode is SessionMode.OFFLINE
            s2.mode = SessionMode.ONLINE
            s2.access_token = tokens.access_token
            s2.access_expires_at = tokens.access_expires_at
            s2.lease_expires_at = tokens.offline_lease_expires_at
            s2.user = s2.user.model_copy(update={"role": tokens.user.role})
        if went_online:
            self._audit.record("auth.reconnected", user_id=user_id, institution_id=s2.user.institution_id)
        return tokens.access_token

    # ---- helpers ---------------------------------------------------------------------------

    def _verify_lease(self, lease: str, *, refresh_jwks: bool, check_expiry: bool = True) -> LeaseClaims:
        jwks = self._jwks(refresh=refresh_jwks)
        header = jwt.get_unverified_header(lease)
        keys = [k for k in jwks.get("keys", []) if k.get("kid") == header.get("kid")]
        if not keys:
            raise jwt.InvalidTokenError("lease signed with an unknown key")
        payload = jwt.decode(
            lease,
            jwt.PyJWK(keys[0]).key,
            algorithms=["EdDSA"],
            options={"require": ["exp", "sub"], "verify_exp": check_expiry},
        )
        claims = LeaseClaims.model_validate(payload)
        if claims.device_id != self.device_id:
            raise jwt.InvalidTokenError("lease issued to another device")
        return claims

    def _jwks(self, *, refresh: bool) -> dict[str, Any]:
        cached = get_setting(self._db, "jwks")
        if refresh or cached is None:
            jwks = self.client().jwks()
            set_setting(self._db, "jwks", json.dumps(jwks))
            return jwks
        result: dict[str, Any] = json.loads(cached)
        return result

    def _mark_needs_reauth(self, user_id: str) -> None:
        with self._lock:
            if self._session and self._session.user.id == user_id:
                self._session.needs_reauth = True

    def _revoke_locally(self, user_id: str, reason: str) -> None:
        """The server refused us (disabled account / revoked device): drop offline access too."""
        logger.warning("server revoked access for %s: %s", user_id, reason)
        with self._db.session() as s:
            local = s.get(LocalUser, user_id)
            if local is not None:
                local.lease = None
                local.lease_expires_at = None
        self._secrets.delete(refresh_key(user_id))
        with self._lock:
            if self._session and self._session.user.id == user_id:
                self._end_session(reason)

    def _forget_user(self, email: str) -> None:
        with self._db.session() as s:
            local = s.scalar(select(LocalUser).where(LocalUser.email == email))
            if local is not None:
                local.lease = None
                local.lease_expires_at = None
                self._secrets.delete(refresh_key(local.id))

    def _end_session(self, notice: str) -> None:
        s = self._session
        if s is not None:
            self._audit.record(
                "auth.session_ended",
                user_id=s.user.id,
                institution_id=s.user.institution_id,
                details={"reason": notice},
            )
        self._session = None
        self._notice = notice

    def _record_failure(self, email: str, reason: str, user_id: str | None = None) -> None:
        institution_id = None
        if user_id:
            with self._db.session() as s:
                local = s.get(LocalUser, user_id)
                institution_id = local.institution_id if local else None
        self._audit.record(
            "auth.sign_in_failed",
            user_id=user_id,
            institution_id=institution_id,
            details={"email": email, "reason": reason},
        )


class ClientFactory:
    """Builds server clients for a base URL; tests swap in a fake transport."""

    def __init__(self, timeout: float, transport: Any = None) -> None:
        self._timeout = timeout
        self._transport = transport
        self._clients: dict[str, ServerClient] = {}
        self._lock = threading.Lock()

    def __call__(self, base_url: str) -> ServerClient:
        with self._lock:
            if base_url not in self._clients:
                self._clients[base_url] = ServerClient(base_url, self._timeout, self._transport)
            return self._clients[base_url]

    def close(self) -> None:
        for c in self._clients.values():
            c.close()


def get_setting(db: LocalDb, key: str) -> str | None:
    with db.session() as s:
        row = s.get(AppSetting, key)
        return row.value if row else None


def set_setting(db: LocalDb, key: str, value: str) -> None:
    with db.session() as s:
        s.merge(AppSetting(key=key, value=value))
