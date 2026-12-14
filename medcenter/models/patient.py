import re
from datetime import date

from .. import db
from ..exceptions import PermissionDenied, ValidationError
from .audit_log import AuditLog
from .base import Entity
from .record_lock import RecordLock


class Patient(Entity):
    TABLE, KEY = "patients", "patient_id"
    EDITABLE = ("first_name", "last_name", "date_of_birth", "phone", "email", "address",
                "emergency_contact", "medical_notes")
    FIELDS = ("patient_id",) + EDITABLE + ("registered_on",)

    @property
    def full_name(self):
        return f"{self.first_name} {self.last_name}"

    def visible_notes(self, user):
        """General medical notes are hidden from roles without 'patient.medical' (e.g. finance)."""
        return self.medical_notes if user.can("patient.medical") else "(not visible for your role)"

    @staticmethod
    def _clean(data):
        d = {k: (data.get(k) or "").strip() for k in Patient.EDITABLE}
        errors = []
        if not d["first_name"] or not d["last_name"]:
            errors.append("First and last name are required.")
        try:
            if date.fromisoformat(d["date_of_birth"]) > date.today():
                errors.append("The date of birth cannot be in the future.")
        except ValueError:
            errors.append("Date of birth must look like 1990-04-25.")
        if d["phone"] and not re.fullmatch(r"\+?[0-9 ()-]{6,20}", d["phone"]):
            errors.append("The phone number is not valid.")
        if d["email"] and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", d["email"]):
            errors.append("The e-mail address is not valid.")
        if errors:
            raise ValidationError("\n".join(errors))
        return d

    @classmethod
    def register(cls, user, data):
        user.require("patient.register")
        d = cls._clean(data)
        with db.transaction():
            if db.one("SELECT 1 FROM patients WHERE lower(first_name) = lower(?) AND lower(last_name) = lower(?) "
                      "AND date_of_birth = ?", (d["first_name"], d["last_name"], d["date_of_birth"])):
                raise ValidationError("A patient with this name and date of birth is already registered.")
            pid = db.next_id("PAT")
            db.run(f"INSERT INTO patients (patient_id, {', '.join(cls.EDITABLE)}, registered_on) "
                   f"VALUES (?{', ?' * len(cls.EDITABLE)}, ?)",
                   (pid, *[d[k] for k in cls.EDITABLE], db.today()))
            AuditLog.write(user, "Patient", pid, "REGISTER")
        return cls.get(pid)

    @classmethod
    def search(cls, user, text=""):
        user.require("patient.view")
        like = f"%{text.strip()}%"
        return cls.where("patient_id LIKE ? OR first_name LIKE ? OR last_name LIKE ? OR phone LIKE ? OR email LIKE ?",
                         (like,) * 5, order="last_name, first_name")

    def update(self, user, data):
        """Needs the record lock. Receptionists edit everything; clinicians only the general medical notes."""
        if user.can("patient.edit"):
            allowed = self.EDITABLE
        elif user.can("patient.medical"):
            allowed = ("medical_notes",)
        else:
            raise PermissionDenied(f"Your role ({user.LABEL}) is not allowed to edit patients.")
        merged = {k: (data[k] if k in allowed and k in data else getattr(self, k)) for k in self.EDITABLE}
        clean = self._clean(merged)
        with db.transaction():
            RecordLock.require(user, self.patient_id)
            for key in allowed:
                old = getattr(self, key)
                if clean[key] != old:
                    db.run(f"UPDATE patients SET {key} = ? WHERE patient_id = ?", (clean[key], self.patient_id))
                    AuditLog.write(user, "Patient", self.patient_id, f"UPDATE {key}", old, clean[key])
        return Patient.get(self.patient_id)
