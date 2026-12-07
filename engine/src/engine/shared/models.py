"""Import every module that defines local tables, so `Base.metadata` is complete for Alembic."""

from engine.modules.audit.models import AuditLogEntry
from engine.modules.auth.models import AppSetting, LocalUser
from engine.modules.connections.models import SourceConnection

__all__ = ["AppSetting", "AuditLogEntry", "LocalUser", "SourceConnection"]
