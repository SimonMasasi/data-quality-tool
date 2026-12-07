from datetime import datetime

from sqlalchemy import String, Text
from sqlalchemy.orm import Mapped, mapped_column

from engine.core.db import Base, UTCDateTime


class AppSetting(Base):
    """Small key/value settings: device id, chosen server URL, cached JWKS."""

    __tablename__ = "app_settings"

    key: Mapped[str] = mapped_column(String(100), primary_key=True)
    value: Mapped[str] = mapped_column(Text)


class LocalUser(Base):
    """A user who has signed in on this device at least once while online.

    `password_verifier` is an Argon2id hash used only to unlock the app offline;
    `lease` is the server-signed offline lease that bounds how long that works.
    The refresh token is in the OS keychain, not here.
    """

    __tablename__ = "local_users"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    email: Mapped[str] = mapped_column(String(320), unique=True, index=True)
    full_name: Mapped[str] = mapped_column(String(200))
    role: Mapped[str] = mapped_column(String(20))
    institution_id: Mapped[str] = mapped_column(String(36))
    institution_name: Mapped[str] = mapped_column(String(200))
    password_verifier: Mapped[str] = mapped_column(String(255))
    lease: Mapped[str | None] = mapped_column(Text)
    lease_expires_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    last_online_at: Mapped[datetime] = mapped_column(UTCDateTime)
