from .. import db
from ..exceptions import PermissionDenied, ValidationError
from .audit_log import AuditLog
from .base import Entity


class FinancialTransaction(Entity):
    """ACTUAL_COST (by the specialist), INVOICE and PAYMENT (by finance). Estimates live in TreatmentPlan."""
    TABLE, KEY = "transactions", "txn_id"
    FIELDS = ("txn_id", "case_id", "type", "amount", "txn_date", "reference", "note", "recorded_by")
    TYPES = ("ACTUAL_COST", "INVOICE", "PAYMENT")

    @staticmethod
    def summary(case_id=None, patient_id=None):
        """Estimated, actual, invoiced, paid and outstanding for one case or for all cases of a patient."""
        cond, args = ("c.case_id = ?", (case_id,)) if case_id else ("c.patient_id = ?", (patient_id,))
        est = db.one(f"SELECT COALESCE(SUM(p.estimated_cost), 0) FROM cases c JOIN treatment_plans p ON p.case_id = c.case_id "
                     f"WHERE {cond}", args)[0]
        sums = {r["type"]: r["s"] for r in db.query(
            f"SELECT t.type, SUM(t.amount) AS s FROM transactions t JOIN cases c ON c.case_id = t.case_id "
            f"WHERE {cond} GROUP BY t.type", args)}
        actual, invoiced, paid = (round(sums.get(t, 0), 2) for t in FinancialTransaction.TYPES)
        return {"estimated": round(est, 2), "actual": actual, "invoiced": invoiced, "paid": paid,
                "outstanding": round(invoiced - paid, 2), "variance": round(actual - est, 2) if est else 0.0}

    @classmethod
    def record(cls, user, case, kind, amount, reference="", note=""):
        value = db.amount(amount)
        if kind == "ACTUAL_COST":
            user.require("cost.record")
            if not user.can_access_case(case):
                raise PermissionDenied("This is not your case.")
        elif kind in ("INVOICE", "PAYMENT"):
            user.require("billing")
        else:
            raise ValidationError("Unknown transaction type.")
        with db.transaction():
            case = type(case).get(case.case_id)                      # fresh data (audit status may have changed)
            s = cls.summary(case_id=case.case_id)
            if kind == "ACTUAL_COST" and case.audit_status == "APPROVED":
                raise ValidationError("Finance has already approved the costs of this case; they can no longer change.")
            if kind == "INVOICE":
                if case.audit_status != "APPROVED":
                    raise ValidationError("Only costs approved by the finance audit can be invoiced.")
                if value > round(s["actual"] - s["invoiced"], 2) + 0.001:
                    raise ValidationError(f"You can invoice at most {s['actual'] - s['invoiced']:.2f} more (approved actual costs).")
            if kind == "PAYMENT" and value > s["outstanding"] + 0.001:
                raise ValidationError(f"The payment exceeds the outstanding balance ({s['outstanding']:.2f}).")
            txn_id = db.next_id("TXN")
            db.run("INSERT INTO transactions (txn_id, case_id, type, amount, txn_date, reference, note, recorded_by) "
                   "VALUES (?,?,?,?,?,?,?,?)", (txn_id, case.case_id, kind, value, db.today(), reference.strip(),
                                                note.strip(), user.user_id))
            AuditLog.write(user, "Transaction", txn_id, f"RECORD {kind}", new=f"{value:.2f} ({case.case_id})")
        return txn_id

    @classmethod
    def for_case(cls, user, case_id):
        if not user.can_any("finance.view", "cost.record"):
            raise PermissionDenied("You are not allowed to see financial data.")
        return cls.where("case_id = ?", (case_id,), order="txn_date, txn_id")
