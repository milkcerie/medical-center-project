from .. import db
from .base import Entity


class AuditLog(Entity):
    """Who changed what, when. Append-only (database triggers refuse update and delete)."""
    TABLE, KEY = "audit_log", "audit_id"
    FIELDS = ("audit_id", "ts", "user_name", "entity", "record_id", "action", "old_value", "new_value")

    @staticmethod
    def write(user, entity, record_id, action, old=None, new=None):
        db.run("INSERT INTO audit_log (ts, user_id, user_name, entity, record_id, action, old_value, new_value) "
               "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
               (db.stamp(), user.user_id if user else None, user.name if user else "system", entity,
                str(record_id), action, None if old is None else str(old), None if new is None else str(new)))

    @classmethod
    def search(cls, user, text="", limit=500):
        user.require("audit.view")
        like = f"%{text}%"
        return cls.where("entity LIKE ? OR record_id LIKE ? OR user_name LIKE ? OR action LIKE ?",
                         (like, like, like, like), order=f"audit_id DESC LIMIT {int(limit)}")
