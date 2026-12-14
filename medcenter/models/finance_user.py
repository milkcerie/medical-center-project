from .user import User


class FinanceUser(User):
    """Finance / accountant: audits costs, invoices, payments, specialist pay, reports. No medical notes."""
    ROLE = "FINANCE"
    LABEL = "Finance / Accountant"
    PERMISSIONS = frozenset({
        "patient.view", "case.view", "finance.view", "billing", "budget.set", "audit.case",
        "specialist.pay", "reports", "audit.view"})
