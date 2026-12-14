"""Login and user accounts."""
import hashlib
import hmac
import secrets

from . import db
from .exceptions import AppError, ValidationError
from .models import ROLE_CLASSES, AuditLog, make_user

ITERATIONS = 100_000          # PBKDF2 rounds (tests lower it)


def _hash(password, salt):
    return hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), ITERATIONS).hex()


def login(email, password):
    row = db.one("SELECT * FROM users WHERE lower(email) = lower(?)", (email.strip(),))
    salt = row["salt"] if row else "00" * 16                    # same work whether or not the account exists
    good = hmac.compare_digest(_hash(password, salt), row["password_hash"] if row else "x")
    if not (row and good and row["active"]):
        raise AppError("Wrong e-mail or password, or the account is disabled.")
    user = make_user(row)
    AuditLog.write(user, "User", user.user_id, "LOGIN")
    return user


def insert_user(name, email, role, password, specialty_id=None):
    """Create an account without a permission check (used by the demo data; GUI uses create_user)."""
    if role not in ROLE_CLASSES:
        raise ValidationError("Unknown role.")
    if len(password) < 8:
        raise ValidationError("The password needs at least 8 characters.")
    if "@" not in email or not name.strip():
        raise ValidationError("Enter a name and a valid e-mail address.")
    if ROLE_CLASSES[role].is_specialist and not specialty_id:
        raise ValidationError("A specialist needs a specialty.")
    salt = secrets.token_hex(16)
    cur = db.run("INSERT INTO users (name, email, role, password_hash, salt, specialty_id) VALUES (?,?,?,?,?,?)",
                 (name.strip(), email.strip().lower(), role, _hash(password, salt), salt,
                  specialty_id if ROLE_CLASSES[role].is_specialist else None))
    return cur.lastrowid


def create_user(admin, name, email, role, password, specialty_id=None):
    admin.require("users.manage")
    with db.transaction():
        user_id = insert_user(name, email, role, password, specialty_id)
        AuditLog.write(admin, "User", user_id, "CREATE", new=f"{email} ({role})")
    return user_id


def set_active(admin, user_id, active):
    admin.require("users.manage")
    if user_id == admin.user_id:
        raise ValidationError("You cannot disable your own account.")
    with db.transaction():
        db.run("UPDATE users SET active = ? WHERE user_id = ?", (1 if active else 0, user_id))
        AuditLog.write(admin, "User", user_id, "ENABLE" if active else "DISABLE")


def change_password(user, old, new):
    row = db.one("SELECT salt, password_hash FROM users WHERE user_id = ?", (user.user_id,))
    if not hmac.compare_digest(_hash(old, row["salt"]), row["password_hash"]):
        raise AppError("The current password is wrong.")
    if len(new) < 8:
        raise ValidationError("The password needs at least 8 characters.")
    salt = secrets.token_hex(16)
    with db.transaction():
        db.run("UPDATE users SET password_hash = ?, salt = ? WHERE user_id = ?", (_hash(new, salt), salt, user.user_id))
        AuditLog.write(user, "User", user.user_id, "CHANGE PASSWORD")


def list_users(admin):
    admin.require("users.manage")
    return [make_user(r) for r in db.query("SELECT * FROM users ORDER BY role, name")]


def specialists():
    """Active specialists (anyone logged in may pick one when booking)."""
    return [make_user(r) for r in db.query("SELECT * FROM users WHERE specialty_id IS NOT NULL AND active = 1 ORDER BY name")]
