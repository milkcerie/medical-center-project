from .. import db
from ..exceptions import ValidationError
from .audit_log import AuditLog
from .base import Entity
from .financial_transaction import FinancialTransaction
from .payment_rule import PaymentRule


class SpecialistPayment(Entity):
    """What the center owes a specialist for one completed, audited case. PENDING -> APPROVED -> PAID."""
    TABLE, KEY = "specialist_payments", "payment_id"
    FIELDS = ("payment_id", "specialist_id", "case_id", "basis", "rule_label", "amount", "status",
              "calculated_on", "approved_by", "reference")

    @property
    def specialist_name(self):
        return db.one("SELECT name FROM users WHERE user_id = ?", (self.specialist_id,))[0]

    @classmethod
    def calculate(cls, user, case):
        user.require("specialist.pay")
        with db.transaction():
            case = type(case).get(case.case_id)
            if case.status != "COMPLETED" or case.audit_status != "APPROVED":
                raise ValidationError("Only completed cases whose costs were approved by the finance audit are eligible.")
            rule_id = db.one("SELECT payment_rule_id FROM users WHERE user_id = ?", (case.specialist_id,))[0]
            if rule_id is None:
                raise ValidationError("This specialist has no payment rule yet. Assign one first.")
            rule = PaymentRule.load(rule_id)
            basis = FinancialTransaction.summary(case_id=case.case_id)["actual"]
            plan = case.plan
            amount = rule.calculate(basis, plan.procedure_count if plan else 1)
            old = cls.where("case_id = ?", (case.case_id,))
            if old and old[0].status != "PENDING":
                raise ValidationError("This payment is already approved or paid.")
            db.run("DELETE FROM specialist_payments WHERE case_id = ?", (case.case_id,))
            cur = db.run("INSERT INTO specialist_payments (specialist_id, case_id, basis, rule_label, amount, calculated_on) "
                         "VALUES (?,?,?,?,?,?)", (case.specialist_id, case.case_id, basis, rule.describe(), amount, db.today()))
            AuditLog.write(user, "SpecialistPayment", cur.lastrowid, "CALCULATE", new=f"{amount:.2f} ({case.case_id})")
        return cls.get(cur.lastrowid)

    def approve(self, user):
        user.require("specialist.pay")
        if self.status != "PENDING":
            raise ValidationError("Only a pending payment can be approved.")
        with db.transaction():
            db.run("UPDATE specialist_payments SET status='APPROVED', approved_by=? WHERE payment_id=?", (user.user_id, self.payment_id))
            AuditLog.write(user, "SpecialistPayment", self.payment_id, "APPROVE", new=self.amount)
        self.status = "APPROVED"

    def mark_paid(self, user, reference):
        user.require("specialist.pay")
        if self.status != "APPROVED":
            raise ValidationError("Approve the payment before marking it as paid.")
        if not reference.strip():
            raise ValidationError("Enter the payment reference.")
        with db.transaction():
            db.run("UPDATE specialist_payments SET status='PAID', reference=? WHERE payment_id=?", (reference.strip(), self.payment_id))
            AuditLog.write(user, "SpecialistPayment", self.payment_id, "PAID", new=reference.strip())
        self.status, self.reference = "PAID", reference.strip()

    @classmethod
    def all(cls, user):
        user.require("specialist.pay")
        return cls.where(order="payment_id")
