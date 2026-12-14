from .user import User


class SystemAdministrator(User):
    """Accounts, configuration and backups. Deliberately no access to patient data."""
    ROLE = "SYSTEM_ADMIN"
    LABEL = "System administrator"
    PERMISSIONS = frozenset({"users.manage", "system.manage", "audit.view"})
