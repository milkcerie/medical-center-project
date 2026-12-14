import json
from datetime import date

from .. import db
from ..exceptions import ValidationError
from .audit_log import AuditLog
from .base import Entity
from .specialty import Specialty


class ClinicalRecord(Entity):
    """One visit/examination, filled in with the specialty's own form."""
    TABLE, KEY = "clinical_records", "record_id"
    FIELDS = ("record_id", "case_id", "visit_date", "fields", "observations", "created_by")

    @property
    def values(self):
        return json.loads(self.fields)

    @classmethod
    def add(cls, user, case, visit_date, values, observations=""):
        try:
            date.fromisoformat(visit_date)
        except ValueError:
            raise ValidationError("The visit date must look like 2026-12-31.") from None
        clean = Specialty.get(case.specialty_id).check_values(values)
        with db.transaction():
            case.check_editable(user)
            cur = db.run("INSERT INTO clinical_records (case_id, visit_date, fields, observations, created_by) "
                         "VALUES (?,?,?,?,?)", (case.case_id, visit_date, Specialty.dumps(clean),
                                                observations.strip(), user.user_id))
            AuditLog.write(user, "ClinicalRecord", cur.lastrowid, "ADD", new=case.case_id)

    @classmethod
    def for_case(cls, case_id):
        return cls.where("case_id = ?", (case_id,), order="visit_date, record_id")
