from .user import User


class Specialist(User):
    """Abstract clinician. Belongs to one specialty and only sees clinical data of their own cases."""
    is_specialist = True
    PERMISSIONS = frozenset({
        "patient.view", "patient.medical", "appt.view", "appt.status",
        "case.view", "case.create", "clinical.edit", "cost.record"})

    def display_name(self):
        return f"Dr. {self.name}"

    def can_access_case(self, case):
        return case.specialist_id == self.user_id
