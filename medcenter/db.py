"""SQLite access: one shared connection, the schema and a few helpers."""
from __future__ import annotations

import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

from .exceptions import ValidationError

DATA_DIR = Path(os.environ.get("MEDCENTER_DATA") or Path(__file__).resolve().parent.parent / "data")
ATTACH_DIR = DATA_DIR / "attachments"
_conn = None
_depth = 0
_fixed_now = None

SCHEMA = """
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS counters (name TEXT PRIMARY KEY, value INTEGER NOT NULL);

CREATE TABLE IF NOT EXISTS payment_rules (
    rule_id INTEGER PRIMARY KEY AUTOINCREMENT,
    name    TEXT NOT NULL UNIQUE,
    kind    TEXT NOT NULL CHECK (kind IN ('PERCENTAGE', 'FIXED')),
    value   REAL NOT NULL CHECK (value >= 0));

CREATE TABLE IF NOT EXISTS specialties (
    specialty_id INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT NOT NULL UNIQUE CHECK (trim(name) <> ''),
    description TEXT NOT NULL DEFAULT '',
    template    TEXT NOT NULL DEFAULT '');   -- one form field per line: label|type|options

CREATE TABLE IF NOT EXISTS users (
    user_id  INTEGER PRIMARY KEY AUTOINCREMENT,
    name     TEXT NOT NULL CHECK (trim(name) <> ''),
    email    TEXT NOT NULL UNIQUE,
    role     TEXT NOT NULL CHECK (role IN ('RECEPTIONIST', 'DENTIST', 'PODIATRIST', 'OTHER_SPECIALIST', 'FINANCE', 'SYSTEM_ADMIN')),
    password_hash TEXT NOT NULL,
    salt     TEXT NOT NULL,
    active   INTEGER NOT NULL DEFAULT 1,
    specialty_id    INTEGER REFERENCES specialties,
    payment_rule_id INTEGER REFERENCES payment_rules,
    CHECK ((role IN ('DENTIST', 'PODIATRIST', 'OTHER_SPECIALIST')) = (specialty_id IS NOT NULL)));

CREATE TABLE IF NOT EXISTS patients (
    patient_id TEXT PRIMARY KEY,
    first_name TEXT NOT NULL CHECK (trim(first_name) <> ''),
    last_name  TEXT NOT NULL CHECK (trim(last_name) <> ''),
    date_of_birth TEXT NOT NULL,
    phone TEXT NOT NULL DEFAULT '', email TEXT NOT NULL DEFAULT '', address TEXT NOT NULL DEFAULT '',
    emergency_contact TEXT NOT NULL DEFAULT '',
    medical_notes TEXT NOT NULL DEFAULT '',
    registered_on TEXT NOT NULL,
    UNIQUE (first_name, last_name, date_of_birth));

CREATE TABLE IF NOT EXISTS cases (
    case_id TEXT PRIMARY KEY,
    patient_id   TEXT NOT NULL REFERENCES patients,
    specialty_id INTEGER NOT NULL REFERENCES specialties,
    specialist_id INTEGER NOT NULL REFERENCES users,
    diagnosis TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'OPEN' CHECK (status IN ('OPEN', 'IN_TREATMENT', 'COMPLETED')),
    opened_on TEXT NOT NULL, closed_on TEXT,
    audit_status TEXT NOT NULL DEFAULT 'PENDING' CHECK (audit_status IN ('PENDING', 'APPROVED', 'REJECTED')),
    audit_note TEXT NOT NULL DEFAULT '',
    variance_note TEXT NOT NULL DEFAULT '');

CREATE TABLE IF NOT EXISTS treatment_plans (
    plan_id INTEGER PRIMARY KEY AUTOINCREMENT,
    case_id TEXT NOT NULL UNIQUE REFERENCES cases,
    procedures TEXT NOT NULL,                 -- one procedure per line
    sessions INTEGER NOT NULL CHECK (sessions >= 1),
    estimated_cost REAL NOT NULL CHECK (estimated_cost >= 0),
    approved INTEGER NOT NULL DEFAULT 0,
    approved_by INTEGER REFERENCES users);

CREATE TABLE IF NOT EXISTS clinical_records (
    record_id INTEGER PRIMARY KEY AUTOINCREMENT,
    case_id TEXT NOT NULL REFERENCES cases,
    visit_date TEXT NOT NULL,
    fields TEXT NOT NULL,                     -- JSON, laid out by the specialty's form
    observations TEXT NOT NULL DEFAULT '',
    created_by INTEGER NOT NULL REFERENCES users);

CREATE TABLE IF NOT EXISTS attachments (
    attachment_id INTEGER PRIMARY KEY AUTOINCREMENT,
    patient_id TEXT NOT NULL REFERENCES patients,
    case_id    TEXT NOT NULL REFERENCES cases,
    file_path TEXT NOT NULL, file_type TEXT NOT NULL,
    description TEXT NOT NULL CHECK (trim(description) <> ''),
    uploaded_on TEXT NOT NULL,
    uploaded_by INTEGER NOT NULL REFERENCES users);

CREATE TABLE IF NOT EXISTS appointments (
    appointment_id TEXT PRIMARY KEY,
    patient_id TEXT NOT NULL REFERENCES patients,
    specialist_id INTEGER NOT NULL REFERENCES users,
    specialty_id  INTEGER NOT NULL REFERENCES specialties,
    start TEXT NOT NULL,                      -- YYYY-MM-DD HH:MM
    duration_min INTEGER NOT NULL CHECK (duration_min BETWEEN 5 AND 480),
    appt_type TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'PENDING' CHECK (status IN ('PENDING', 'CONFIRMED', 'COMPLETED', 'CANCELLED', 'MISSED')),
    reminder_hours INTEGER NOT NULL DEFAULT 24 CHECK (reminder_hours BETWEEN 1 AND 168),
    reminder_method TEXT NOT NULL DEFAULT 'EMAIL' CHECK (reminder_method IN ('EMAIL', 'SMS')),
    reminder_status TEXT NOT NULL DEFAULT 'PENDING' CHECK (reminder_status IN ('PENDING', 'SENT', 'NOT_SENT')),
    reminder_sent_on TEXT);

CREATE TABLE IF NOT EXISTS budgets (
    patient_id TEXT PRIMARY KEY REFERENCES patients,
    approved_amount REAL NOT NULL CHECK (approved_amount >= 0),
    effective_from TEXT NOT NULL,
    approved_by INTEGER NOT NULL REFERENCES users);

CREATE TABLE IF NOT EXISTS transactions (
    txn_id TEXT PRIMARY KEY,
    case_id TEXT NOT NULL REFERENCES cases,
    type TEXT NOT NULL CHECK (type IN ('ACTUAL_COST', 'INVOICE', 'PAYMENT')),
    amount REAL NOT NULL CHECK (amount > 0),
    txn_date TEXT NOT NULL,
    reference TEXT NOT NULL DEFAULT '', note TEXT NOT NULL DEFAULT '',
    recorded_by INTEGER NOT NULL REFERENCES users);

CREATE TABLE IF NOT EXISTS specialist_payments (
    payment_id INTEGER PRIMARY KEY AUTOINCREMENT,
    specialist_id INTEGER NOT NULL REFERENCES users,
    case_id TEXT NOT NULL UNIQUE REFERENCES cases,
    basis REAL NOT NULL, rule_label TEXT NOT NULL,
    amount REAL NOT NULL CHECK (amount >= 0),
    status TEXT NOT NULL DEFAULT 'PENDING' CHECK (status IN ('PENDING', 'APPROVED', 'PAID')),
    calculated_on TEXT NOT NULL,
    approved_by INTEGER REFERENCES users,
    reference TEXT NOT NULL DEFAULT '');

CREATE TABLE IF NOT EXISTS audit_log (
    audit_id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TEXT NOT NULL, user_id INTEGER, user_name TEXT NOT NULL,
    entity TEXT NOT NULL, record_id TEXT NOT NULL, action TEXT NOT NULL,
    old_value TEXT, new_value TEXT);
CREATE TRIGGER IF NOT EXISTS audit_no_update BEFORE UPDATE ON audit_log BEGIN SELECT RAISE(ABORT, 'audit log is append-only'); END;
CREATE TRIGGER IF NOT EXISTS audit_no_delete BEFORE DELETE ON audit_log BEGIN SELECT RAISE(ABORT, 'audit log is append-only'); END;

-- One row per patient: the PRIMARY KEY is what makes a second lock impossible.
CREATE TABLE IF NOT EXISTS record_locks (
    patient_id TEXT PRIMARY KEY REFERENCES patients,
    user_id INTEGER NOT NULL REFERENCES users,
    user_name TEXT NOT NULL,
    acquired_on TEXT NOT NULL,
    expires_on TEXT NOT NULL);

INSERT OR IGNORE INTO settings VALUES ('lock_minutes', '15');
"""


def connect(data_dir=None):
    """Open (and create if needed) the database in data_dir."""
    global _conn, DATA_DIR, ATTACH_DIR
    close()
    if data_dir:
        DATA_DIR = Path(data_dir)
        ATTACH_DIR = DATA_DIR / "attachments"
    ATTACH_DIR.mkdir(parents=True, exist_ok=True)
    _conn = sqlite3.connect(DATA_DIR / "medcenter.db", timeout=10, isolation_level=None)
    _conn.row_factory = sqlite3.Row
    _conn.execute("PRAGMA foreign_keys = ON")
    _conn.execute("PRAGMA journal_mode = WAL")
    _conn.executescript(SCHEMA)


def close():
    global _conn
    if _conn is not None:
        _conn.close()
        _conn = None


def query(sql, args=()):
    return _conn.execute(sql, args).fetchall()


def one(sql, args=()):
    return _conn.execute(sql, args).fetchone()


def run(sql, args=()):
    try:
        return _conn.execute(sql, args)
    except sqlite3.IntegrityError as e:          # constraint messages are not for end users
        raise ValidationError(f"The data is not valid or already exists ({e}).") from e


@contextmanager
def transaction():
    """BEGIN IMMEDIATE ... COMMIT; nested use joins the outer transaction."""
    global _depth
    outer = _depth == 0
    if outer:
        _conn.execute("BEGIN IMMEDIATE")
    _depth += 1
    try:
        yield
    except BaseException:
        _depth -= 1
        if outer:
            _conn.execute("ROLLBACK")
        raise
    else:
        _depth -= 1
        if outer:
            _conn.execute("COMMIT")


def next_id(prefix, width=4):
    """PAT-0001, CASE-0002 ...  Call inside a transaction."""
    run("INSERT OR IGNORE INTO counters VALUES (?, 0)", (prefix,))
    run("UPDATE counters SET value = value + 1 WHERE name = ?", (prefix,))
    return f"{prefix}-{one('SELECT value FROM counters WHERE name = ?', (prefix,))[0]:0{width}d}"


def setting(key):
    return one("SELECT value FROM settings WHERE key = ?", (key,))[0]


# ---- time (can be fixed in tests) and money
def now():
    return _fixed_now or datetime.now().replace(microsecond=0)


def set_now(value):
    global _fixed_now
    _fixed_now = value


def stamp(dt=None):
    return (dt or now()).strftime("%Y-%m-%d %H:%M:%S")


def today():
    return now().date().isoformat()


def amount(value):
    """Parse a money amount (> 0, two decimals)."""
    try:
        number = round(float(str(value).replace(",", ".").replace("€", "").strip()), 2)
    except ValueError:
        raise ValidationError("Enter the amount as a number, for example 120.50.") from None
    if not number > 0 or number > 10_000_000:
        raise ValidationError("The amount must be greater than 0.")
    return number
