"""Backup = one zip with a consistent copy of the database and all attachments."""
import shutil
import sqlite3
import tempfile
import zipfile
from pathlib import Path

from . import db
from .exceptions import ValidationError
from .models import AuditLog


def create(user, folder):
    user.require("system.manage")
    target = Path(folder) / f"medcenter-backup-{db.now():%Y%m%d-%H%M%S}.zip"
    with tempfile.TemporaryDirectory() as tmp:
        copy = Path(tmp) / "medcenter.db"
        dest = sqlite3.connect(copy)
        db._conn.backup(dest)                                       # safe even while others use the database
        dest.close()
        with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as z:
            z.write(copy, "medcenter.db")
            for f in db.ATTACH_DIR.rglob("*"):
                if f.is_file():
                    z.write(f, "attachments/" + f.relative_to(db.ATTACH_DIR).as_posix())
    AuditLog.write(user, "System", "backup", "BACKUP", new=target.name)
    return target


def restore(archive, data_dir):
    """Replace the data in data_dir with a backup (run while the program is closed: main.py --restore)."""
    try:
        z = zipfile.ZipFile(archive)
    except zipfile.BadZipFile:
        raise ValidationError("This is not a backup file.") from None
    with z:
        if "medcenter.db" not in z.namelist():
            raise ValidationError("This zip does not contain a medcenter.db.")
        data = Path(data_dir)
        shutil.rmtree(data / "attachments", ignore_errors=True)
        for leftover in data.glob("medcenter.db*"):
            leftover.unlink()
        for name in z.namelist():
            if name.startswith("/") or ".." in name:
                raise ValidationError("Unsafe file name in the backup.")
        z.extractall(data)
