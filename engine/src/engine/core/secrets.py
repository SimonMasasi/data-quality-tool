"""Secrets (refresh tokens, database passwords) live in the OS keychain, never in SQLite."""

import threading
from typing import Protocol

import keyring
from keyring.errors import KeyringError, PasswordDeleteError


class SecretStore(Protocol):
    def get(self, key: str) -> str | None: ...
    def set(self, key: str, value: str) -> None: ...
    def delete(self, key: str) -> None: ...


class KeyringSecretStore:
    """macOS Keychain, Windows Credential Manager, or the Secret Service on Linux."""

    def __init__(self, service: str) -> None:
        self.service = service

    def get(self, key: str) -> str | None:
        return keyring.get_password(self.service, key)

    def set(self, key: str, value: str) -> None:
        keyring.set_password(self.service, key, value)

    def delete(self, key: str) -> None:
        try:
            keyring.delete_password(self.service, key)
        except (PasswordDeleteError, KeyringError):
            pass


class MemorySecretStore:
    """For tests."""

    def __init__(self) -> None:
        self._data: dict[str, str] = {}
        self._lock = threading.Lock()

    def get(self, key: str) -> str | None:
        with self._lock:
            return self._data.get(key)

    def set(self, key: str, value: str) -> None:
        with self._lock:
            self._data[key] = value

    def delete(self, key: str) -> None:
        with self._lock:
            self._data.pop(key, None)
