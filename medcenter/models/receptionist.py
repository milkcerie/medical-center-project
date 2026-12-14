from .user import User


class Receptionist(User):
    """administrator / receptionist: patients, appointments, directory, plan and budget approval"""
    ROLE = "RECEPTIONIST"
    LABEL = "Receptionist / Administrator"
    PERMISSIONS = frozenset({
        "patient.view", "patient.register", "patient.edit", "patient.medical",
        "appt.view", "appt.manage", "directory.manage",
        "case.view", "plan.approve", "budget.set", "finance.view"})
