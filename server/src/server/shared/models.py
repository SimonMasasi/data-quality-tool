"""Import every module that defines tables, so `metadata` is complete.

Alembic's env.py and the test suite import this module.
"""

from server.modules.auth.models import RefreshToken
from server.modules.devices.models import Device
from server.modules.institutions.models import Institution
from server.modules.sync.models import AuditEventRecord
from server.modules.users.models import User

__all__ = ["AuditEventRecord", "Device", "Institution", "RefreshToken", "User"]
