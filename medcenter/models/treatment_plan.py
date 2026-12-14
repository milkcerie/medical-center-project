from .. import db
from ..exceptions import ValidationError
from .audit_log import AuditLog
from .base import Entity


class TreatmentPlan(Entity):
    """Proposed procedures and the ESTIMATED cost (kept apart from actual costs)."""
    TABLE, KEY = "treatment_plans", "plan_id"
    FIELDS = ("plan_id", "case_id", "procedures", "sessions", "estimated_cost", "approved", "approved_by")

    @property
    def procedure_count(self):
        return len([ln for ln in self.procedures.splitlines() if ln.strip()])

    @classmethod
    def for_case(cls, case_id):
        rows = cls.where("case_id = ?", (case_id,))
        return rows[0] if rows else None

    @classmethod
    def save(cls, user, case, procedures, sessions, estimated_cost):
        """Create or change the plan of a case (clinician, needs the patient lock). Any change needs new approval."""
        if not procedures.strip():
            raise ValidationError("List at least one procedure.")
        try:
            sessions = int(sessions)
        except ValueError:
            raise ValidationError("Sessions must be a whole number.") from None
        if sessions < 1:
            raise ValidationError("Sessions must be at least 1.")
        cost = db.amount(estimated_cost)
        with db.transaction():
            case.check_editable(user)
            old = cls.for_case(case.case_id)
            if old:
                db.run("UPDATE treatment_plans SET procedures=?, sessions=?, estimated_cost=?, approved=0, approved_by=NULL "
                       "WHERE case_id=?", (procedures.strip(), sessions, cost, case.case_id))
            else:
                db.run("INSERT INTO treatment_plans (case_id, procedures, sessions, estimated_cost) VALUES (?,?,?,?)",
                       (case.case_id, procedures.strip(), sessions, cost))
            AuditLog.write(user, "TreatmentPlan", case.case_id, "SAVE ESTIMATE", old.estimated_cost if old else None, cost)
        return cls.for_case(case.case_id)

    def approve(self, user):
        user.require("plan.approve")
        if self.approved:
            raise ValidationError("This plan is already approved.")
        with db.transaction():
            db.run("UPDATE treatment_plans SET approved=1, approved_by=? WHERE plan_id=?", (user.user_id, self.plan_id))
            AuditLog.write(user, "TreatmentPlan", self.case_id, "APPROVE", new=self.estimated_cost)
