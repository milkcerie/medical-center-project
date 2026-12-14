import re
import shutil
from pathlib import Path

from .. import db
from ..exceptions import PermissionDenied, ValidationError
from .audit_log import AuditLog
from .base import Entity

ALLOWED = {".png", ".jpg", ".jpeg", ".gif", ".pdf", ".txt"}
MAX_BYTES = 10 * 1024 * 1024


class Attachment(Entity):
    """Image or document stored against a patient and case, with date, description and uploader."""
    TABLE, KEY = "attachments", "attachment_id"
    FIELDS = ("attachment_id", "patient_id", "case_id", "file_path", "file_type", "description",
              "uploaded_on", "uploaded_by")

    @classmethod
    def add(cls, user, case, source, description):
        source = Path(source)
        if source.suffix.lower() not in ALLOWED:
            raise ValidationError("Allowed file types: " + ", ".join(sorted(ALLOWED)))
        if not source.is_file() or source.stat().st_size > MAX_BYTES:
            raise ValidationError("The file does not exist or is larger than 10 MB.")
        if not description.strip():
            raise ValidationError("Please describe the file.")
        safe = re.sub(r"[^A-Za-z0-9._-]", "_", source.name)            # never trust the original name
        with db.transaction():
            case.check_editable(user)
            folder = db.ATTACH_DIR / case.patient_id / case.case_id
            folder.mkdir(parents=True, exist_ok=True)
            target = folder / f"{db.now():%Y%m%d%H%M%S}_{safe}"
            shutil.copyfile(source, target)
            cur = db.run("INSERT INTO attachments (patient_id, case_id, file_path, file_type, description, uploaded_on, "
                         "uploaded_by) VALUES (?,?,?,?,?,?,?)",
                         (case.patient_id, case.case_id, str(target.relative_to(db.ATTACH_DIR)),
                          source.suffix.lower().lstrip("."), description.strip(), db.stamp(), user.user_id))
            AuditLog.write(user, "Attachment", cur.lastrowid, "UPLOAD", new=case.case_id)

    @classmethod
    def for_case(cls, case_id):
        return cls.where("case_id = ?", (case_id,), order="attachment_id")

    def open_path(self, user, case):
        """Files are only handed out to users who may see the case's clinical data."""
        if not (user.can("clinical.edit") and user.can_access_case(case)):
            raise PermissionDenied("You are not allowed to open this file.")
        return db.ATTACH_DIR / self.file_path
