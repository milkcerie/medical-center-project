from datetime import timedelta

from .. import db
from ..exceptions import LockError
from .audit_log import AuditLog
from .base import Entity


class RecordLock(Entity):
    """Only one user may edit a patient record at a time (SRS 4.6).

    The lock is a database row with the patient id as PRIMARY KEY, so the database - not the GUI -
    refuses a second lock. It carries an expiry (lease) so abandoned sessions free themselves.
    Every write to a patient record calls require() inside its own transaction.
    Viewing is always allowed: a locked record is simply read-only for everybody else.
    """
    TABLE, KEY = "record_locks", "patient_id"
    FIELDS = ("patient_id", "user_id", "user_name", "acquired_on", "expires_on")

    def describe(self):
        return (f"{self.user_name} is editing this record (since {self.acquired_on[11:16]}, "
                f"reserved until {self.expires_on[11:16]})")

    @classmethod
    def holder(cls, patient_id):
        """The current valid lock, or None."""
        row = db.one("SELECT * FROM record_locks WHERE patient_id = ? AND expires_on > ?", (patient_id, db.stamp()))
        return cls(row) if row else None

    @classmethod
    def acquire(cls, user, patient_id):
        """Reserve the record. Returns (lock, None) on success, (None, other_lock) if someone else has it."""
        with db.transaction():
            db.run("DELETE FROM record_locks WHERE patient_id = ? AND expires_on <= ?", (patient_id, db.stamp()))
            current = cls.holder(patient_id)
            if current and current.user_id != user.user_id:
                return None, current
            expires = db.stamp(db.now() + timedelta(minutes=int(db.setting("lock_minutes"))))
            db.run("INSERT INTO record_locks VALUES (?, ?, ?, ?, ?) "
                   "ON CONFLICT(patient_id) DO UPDATE SET expires_on = excluded.expires_on",
                   (patient_id, user.user_id, user.name, db.stamp(), expires))
        return cls.holder(patient_id), None

    @classmethod
    def renew(cls, user, patient_id):
        """Heartbeat from an open editing window."""
        expires = db.stamp(db.now() + timedelta(minutes=int(db.setting("lock_minutes"))))
        done = db.run("UPDATE record_locks SET expires_on = ? WHERE patient_id = ? AND user_id = ? AND expires_on > ?",
                      (expires, patient_id, user.user_id, db.stamp()))
        if done.rowcount == 0:
            raise LockError("Your editing session has ended (timeout). Press 'Start editing' again.")

    @classmethod
    def release(cls, user, patient_id):
        db.run("DELETE FROM record_locks WHERE patient_id = ? AND user_id = ?", (patient_id, user.user_id))

    @classmethod
    def release_all(cls, user):
        db.run("DELETE FROM record_locks WHERE user_id = ?", (user.user_id,))

    @classmethod
    def force_release(cls, admin, patient_id):
        admin.require("system.manage")
        with db.transaction():
            db.run("DELETE FROM record_locks WHERE patient_id = ?", (patient_id,))
            AuditLog.write(admin, "RecordLock", patient_id, "FORCE RELEASE")

    @classmethod
    def require(cls, user, patient_id):
        """Raise unless this user holds a valid lock. Call inside the writing transaction."""
        current = cls.holder(patient_id)
        if current is None:
            raise LockError("This record is not reserved for you. Press 'Start editing' first.")
        if current.user_id != user.user_id:
            raise LockError(current.describe() + ". Wait until they finish, or ask them or the system "
                            "administrator to release it. You can still view it read-only.")
