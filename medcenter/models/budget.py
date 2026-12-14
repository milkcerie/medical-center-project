from datetime import date

from .. import db
from ..exceptions import ValidationError
from .audit_log import AuditLog
from .base import Entity
from .financial_transaction import FinancialTransaction


class Budget(Entity):
    """The approved budget of a patient (one current budget; earlier values stay in the audit log)."""
    TABLE, KEY = "budgets", "patient_id"
    FIELDS = ("patient_id", "approved_amount", "effective_from", "approved_by")

    @classmethod
    def for_patient(cls, patient_id):
        rows = cls.where("patient_id = ?", (patient_id,))
        return rows[0] if rows else None

    @classmethod
    def set(cls, user, patient_id, approved_amount, effective_from=None):
        user.require("budget.set")
        value = db.amount(approved_amount)
        start = effective_from or db.today()
        try:
            date.fromisoformat(start)
        except ValueError:
            raise ValidationError("The date must look like 2026-12-31.") from None
        with db.transaction():
            old = cls.for_patient(patient_id)
            db.run("INSERT INTO budgets VALUES (?,?,?,?) ON CONFLICT(patient_id) DO UPDATE SET approved_amount=excluded.approved_amount, "
                   "effective_from=excluded.effective_from, approved_by=excluded.approved_by",
                   (patient_id, value, start, user.user_id))
            AuditLog.write(user, "Budget", patient_id, "SET", old.approved_amount if old else None, value)

    @classmethod
    def warnings(cls, patient_id):
        """Messages for authorised users when estimates or actual costs go beyond the budget or an estimate."""
        out, total = [], FinancialTransaction.summary(patient_id=patient_id)
        budget = cls.for_patient(patient_id)
        if budget and total["estimated"] > budget.approved_amount:
            out.append(f"Estimated costs ({total['estimated']:.2f}) exceed the approved budget ({budget.approved_amount:.2f}).")
        if budget and total["actual"] > budget.approved_amount:
            out.append(f"Actual costs ({total['actual']:.2f}) exceed the approved budget ({budget.approved_amount:.2f}).")
        for row in db.query("SELECT case_id FROM cases WHERE patient_id = ?", (patient_id,)):
            s = FinancialTransaction.summary(case_id=row["case_id"])
            if s["estimated"] and s["actual"] > s["estimated"]:
                out.append(f"{row['case_id']}: actual cost {s['actual']:.2f} is above its estimate {s['estimated']:.2f}.")
        return out
