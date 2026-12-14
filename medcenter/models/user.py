from abc import ABC, abstractmethod

from ..exceptions import PermissionDenied
from .base import Entity


class User(Entity, ABC):
    """abstract base of every account, each role lists the permissions it has."""
    TABLE, KEY = "users", "user_id"
    FIELDS = ("user_id", "name", "email", "role", "active", "specialty_id", "payment_rule_id")
    PERMISSIONS = frozenset()
    LABEL = ""
    is_specialist = False

    @property
    @abstractmethod
    def ROLE(self):
        """Role name stored in the database."""

    def display_name(self):
        return self.name

    def can(self, permission):
        return permission in self.PERMISSIONS

    def can_any(self, *permissions):
        return any(p in self.PERMISSIONS for p in permissions)

    def require(self, permission):
        if not self.can(permission):
            raise PermissionDenied(f"Your role ({self.LABEL}) is not allowed to do this.")

    def can_access_case(self, case):
        """Administrative roles see case summaries; clinical content is limited by the Specialist class."""
        return True
