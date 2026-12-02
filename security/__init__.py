"""Kompatybilny alias architektury: autoryzacja, zgody i uprawnienia.

Implementacja znajduje się w ``omnicomputer.security``.
"""

from omnicomputer.security import (
    ApprovalRequest,
    AuditLog,
    PermissionDenied,
    PermissionManager,
    action_category,
    load_or_create_token,
)

__all__ = [
    "ApprovalRequest", "AuditLog", "PermissionDenied",
    "PermissionManager", "action_category", "load_or_create_token",
]
