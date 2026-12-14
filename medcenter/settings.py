"""System configuration (system administrator only)."""
from . import db
from .exceptions import ValidationError
from .models import AuditLog, RecordLock


def set_lock_minutes(admin, minutes):
    admin.require("system.manage")
    try:
        value = int(minutes)
    except ValueError:
        raise ValidationError("Enter a whole number of minutes.") from None
    if not 1 <= value <= 240:
        raise ValidationError("The record-lock timeout must be between 1 and 240 minutes.")
    with db.transaction():
        old = db.setting("lock_minutes")
        db.run("UPDATE settings SET value = ? WHERE key = 'lock_minutes'", (str(value),))
        AuditLog.write(admin, "Settings", "lock_minutes", "UPDATE", old, value)


def active_locks(admin):
    admin.require("system.manage")
    return RecordLock.where("expires_on > ?", (db.stamp(),), order="acquired_on")
