import json

from .. import db
from ..exceptions import ValidationError
from .audit_log import AuditLog
from .base import Entity


class Specialty(Entity):
    """A department. Its clinical form is stored as text, one field per line: label|type|options.

    type is text, number or choice (choice needs comma-separated options). A new specialty with its own
    form is therefore just data - no code change (SRS: maintainability).
    """
    TABLE, KEY = "specialties", "specialty_id"
    FIELDS = ("specialty_id", "name", "description", "template")
    TYPES = ("text", "number", "choice")

    @staticmethod
    def parse(template):
        fields, seen = [], set()
        for n, line in enumerate([ln for ln in template.splitlines() if ln.strip()], 1):
            parts = [p.strip() for p in line.split("|")]
            label, kind = parts[0], (parts[1] if len(parts) > 1 and parts[1] else "text")
            options = [o.strip() for o in parts[2].split(",") if o.strip()] if len(parts) > 2 else []
            if not label or label in seen:
                raise ValidationError(f"Form line {n}: the label is empty or repeated.")
            if kind not in Specialty.TYPES:
                raise ValidationError(f"Form line {n}: type must be text, number or choice.")
            if kind == "choice" and not options:
                raise ValidationError(f"Form line {n}: a choice field needs options (label|choice|a,b,c).")
            seen.add(label)
            fields.append({"label": label, "type": kind, "options": options})
        if not fields:
            raise ValidationError("The clinical form needs at least one field.")
        return fields

    @property
    def form(self):
        return self.parse(self.template)

    def check_values(self, values):
        """Validate and return the filled-in form as {label: text}."""
        clean = {}
        for f in self.form:
            v = str(values.get(f["label"], "")).strip()
            if v and f["type"] == "number":
                try:
                    float(v)
                except ValueError:
                    raise ValidationError(f"'{f['label']}' must be a number.") from None
            if v and f["type"] == "choice" and v not in f["options"]:
                raise ValidationError(f"'{f['label']}' must be one of: {', '.join(f['options'])}.")
            clean[f["label"]] = v
        if not any(clean.values()):
            raise ValidationError("Fill in at least one field of the form.")
        return clean

    @staticmethod
    def dumps(values):
        return json.dumps(values, ensure_ascii=False)

    @classmethod
    def create(cls, user, name, description, template):
        user.require("directory.manage")
        cls.parse(template)
        with db.transaction():
            cur = db.run("INSERT INTO specialties (name, description, template) VALUES (?, ?, ?)",
                         (name.strip(), description.strip(), template.strip()))
            AuditLog.write(user, "Specialty", cur.lastrowid, "CREATE", new=name)
        return cls.get(cur.lastrowid)

    def set_template(self, user, template):
        user.require("directory.manage")
        self.parse(template)
        with db.transaction():
            db.run("UPDATE specialties SET template = ? WHERE specialty_id = ?", (template.strip(), self.specialty_id))
            AuditLog.write(user, "Specialty", self.specialty_id, "UPDATE form", self.template, template.strip())

    @classmethod
    def all(cls):
        return cls.where(order="name")
