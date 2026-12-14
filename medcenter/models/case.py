from .. import db
from ..exceptions import PermissionDenied, ValidationError
from .audit_log import AuditLog
from .base import Entity
from .financial_transaction import FinancialTransaction
from .patient import Patient
from .record_lock import RecordLock
from .treatment_plan import TreatmentPlan


class Case(Entity):
    """One course of treatment: one patient, one specialty, one responsible specialist.

    The same patient can have several cases with different specialists at the same time.
    """
    TABLE, KEY = "cases", "case_id"
    FIELDS = ("case_id", "patient_id", "specialty_id", "specialist_id", "diagnosis", "status", "opened_on",
              "closed_on", "audit_status", "audit_note", "variance_note")

    @property
    def specialist_name(self):
        return db.one("SELECT name FROM users WHERE user_id = ?", (self.specialist_id,))[0]

    @property
    def specialty_name(self):
        return db.one("SELECT name FROM specialties WHERE specialty_id = ?", (self.specialty_id,))[0]

    @property
    def patient_name(self):
        return db.one("SELECT first_name || ' ' || last_name FROM patients WHERE patient_id = ?", (self.patient_id,))[0]

    @property
    def plan(self):
        return TreatmentPlan.for_case(self.case_id)

    @property
    def financials(self):
        return FinancialTransaction.summary(case_id=self.case_id)

    # ---- queries
    @classmethod
    def for_patient(cls, user, patient_id):
        user.require("case.view")
        return [c for c in cls.where("patient_id = ?", (patient_id,), order="case_id") if user.can_access_case(c)]

    @classmethod
    def all(cls, user):
        user.require("case.view")
        return [c for c in cls.where(order="case_id") if user.can_access_case(c)]

    # ---- changes
    def check_editable(self, user):
        """Common guard for clinical changes. Call inside the writing transaction."""
        user.require("clinical.edit")
        if not user.can_access_case(self):
            raise PermissionDenied("This case belongs to another specialist.")
        if db.one("SELECT status FROM cases WHERE case_id = ?", (self.case_id,))["status"] == "COMPLETED":
            raise ValidationError("A completed case is read-only.")
        RecordLock.require(user, self.patient_id)

    @classmethod
    def open(cls, user, patient_id):
        """The specialist opens a case for a patient in their own specialty."""
        user.require("case.create")
        Patient.get(patient_id)
        with db.transaction():
            RecordLock.require(user, patient_id)
            case_id = db.next_id("CASE")
            db.run("INSERT INTO cases (case_id, patient_id, specialty_id, specialist_id, opened_on) VALUES (?,?,?,?,?)",
                   (case_id, patient_id, user.specialty_id, user.user_id, db.today()))
            AuditLog.write(user, "Case", case_id, "OPEN", new=patient_id)
        return cls.get(case_id)

    def save_diagnosis(self, user, diagnosis, status):
        if status not in ("OPEN", "IN_TREATMENT"):
            raise ValidationError("Use 'Complete case' to finish a case.")
        with db.transaction():
            self.check_editable(user)
            db.run("UPDATE cases SET diagnosis = ?, status = ? WHERE case_id = ?", (diagnosis.strip(), status, self.case_id))
            AuditLog.write(user, "Case", self.case_id, "UPDATE diagnosis/status", f"{self.diagnosis} / {self.status}",
                           f"{diagnosis.strip()} / {status}")

    def complete(self, user, variance_note=""):
        with db.transaction():
            self.check_editable(user)
            fresh = Case.get(self.case_id)
            if not fresh.diagnosis.strip():
                raise ValidationError("A diagnosis is required before the case can be completed.")
            plan, money = fresh.plan, fresh.financials
            if plan and abs(money["actual"] - plan.estimated_cost) > 0.005 and not variance_note.strip():
                raise ValidationError(f"Actual cost ({money['actual']:.2f}) differs from the estimate "
                                      f"({plan.estimated_cost:.2f}). Please explain the difference.")
            db.run("UPDATE cases SET status = 'COMPLETED', closed_on = ?, variance_note = ? WHERE case_id = ?",
                   (db.today(), variance_note.strip(), self.case_id))
            AuditLog.write(user, "Case", self.case_id, "COMPLETE", new=variance_note.strip())

    def audit(self, user, approved, note=""):
        """Finance reviews the actual costs of the case."""
        user.require("audit.case")
        if self.financials["actual"] <= 0:
            raise ValidationError("There are no actual costs to audit yet.")
        if not approved and not note.strip():
            raise ValidationError("Please give a reason when rejecting the costs.")
        with db.transaction():
            db.run("UPDATE cases SET audit_status = ?, audit_note = ? WHERE case_id = ?",
                   ("APPROVED" if approved else "REJECTED", note.strip(), self.case_id))
            AuditLog.write(user, "Case", self.case_id, "AUDIT", self.audit_status, "APPROVED" if approved else "REJECTED")
