import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from .. import auth, reports
from ..exceptions import AppError
from ..models import Budget, Case, FinancialTransaction, PaymentRule, SpecialistPayment
from . import common
from .common import Table, buttons, guarded


class ReportWindow(tk.Toplevel):
    def __init__(self, master, title, headers, rows):
        super().__init__(master)
        self.title(title)
        self.headers, self.rows = headers, rows
        table = Table(self, [("n", "#", 30)] + [(f"c{i}", h, 100) for i, h in enumerate(headers)], height=16)
        table.pack(fill="both", expand=True)
        table.fill([(i + 1, i + 1) + tuple(r) for i, r in enumerate(rows)])
        buttons(self, [("Export CSV", self.export)])

    @guarded
    def export(self):
        path = filedialog.asksaveasfilename(defaultextension=".csv")
        if path:
            reports.to_csv(self.headers, self.rows, path)
            messagebox.showinfo("Report", f"Saved to {path}")


class FinanceTab(ttk.Frame):
    """Budgets, plan approval, cost audit, invoices, payments, specialist pay and reports."""

    def __init__(self, parent, user):
        super().__init__(parent)
        self.user = user
        items = [("Refresh", self.refresh)]
        for perm, label, action in (("plan.approve", "Approve plan", self.approve_plan),
                                    ("budget.set", "Set patient budget", self.set_budget),
                                    ("audit.case", "Audit case costs", self.audit),
                                    ("billing", "Invoice", lambda: self.bill("INVOICE")),
                                    ("billing", "Record payment", lambda: self.bill("PAYMENT")),
                                    ("specialist.pay", "Calculate specialist payment", self.calculate),
                                    ("reports", "Case report", self.case_report),
                                    ("reports", "Period report", self.period_report)):
            if user.can(perm):
                items.append((label, action))
        buttons(self, items)
        self.cases = Table(self, [("id", "Case", 80), ("patient", "Patient", 130), ("doc", "Specialist", 120),
                                  ("status", "Status", 90), ("plan", "Plan", 80), ("audit", "Audit", 80),
                                  ("est", "Estimate", 70), ("act", "Actual", 70), ("inv", "Invoiced", 70),
                                  ("paid", "Paid", 70), ("out", "Outstanding", 80)], height=9)
        self.cases.pack(fill="x", padx=4)
        self.payments = None
        if user.can("specialist.pay"):
            ttk.Label(self, text="Specialist payments").pack(anchor="w", padx=4)
            buttons(self, [("Approve", self.approve_payment), ("Mark as paid", self.pay), ("New payment rule", self.new_rule),
                           ("Assign rule to specialist", self.assign_rule)])
            self.payments = Table(self, [("id", "ID", 40), ("case", "Case", 80), ("doc", "Specialist", 130),
                                         ("basis", "Basis", 70), ("rule", "Rule", 170), ("amount", "Amount", 70),
                                         ("status", "Status", 80), ("ref", "Reference", 100)], height=6)
            self.payments.pack(fill="x", padx=4)
        self.refresh()

    @guarded
    def refresh(self):
        rows = []
        for c in Case.all(self.user):
            m, plan = c.financials, c.plan
            rows.append((c.case_id, c.patient_name, c.specialist_name, c.status,
                         "none" if not plan else "approved" if plan.approved else "pending", c.audit_status,
                         f"{m['estimated']:.2f}", f"{m['actual']:.2f}", f"{m['invoiced']:.2f}", f"{m['paid']:.2f}",
                         f"{m['outstanding']:.2f}"))
        self.cases.fill(rows)
        if self.payments:
            self.payments.fill([(p.payment_id, p.case_id, p.specialist_name, f"{p.basis:.2f}", p.rule_label,
                                 f"{p.amount:.2f}", p.status, p.reference) for p in SpecialistPayment.all(self.user)])

    def case(self):
        return Case.get(self.cases.selected())

    def finish(self, patient_id):
        self.refresh()
        warnings = Budget.warnings(patient_id)
        if warnings:
            messagebox.showwarning("Budget warning", "\n".join(warnings))

    @guarded
    def approve_plan(self):
        case = self.case()
        if not case.plan:
            raise AppError("This case has no treatment plan yet.")
        case.plan.approve(self.user)
        self.finish(case.patient_id)

    @guarded
    def set_budget(self):
        case = self.case()
        old = Budget.for_patient(case.patient_id)
        data = common.ask(self, f"Budget of {case.patient_name}", [
            ("a", "Approved amount", "text", None, f"{old.approved_amount:.2f}" if old else "")])
        if data:
            Budget.set(self.user, case.patient_id, data["a"])
            self.finish(case.patient_id)

    @guarded
    def audit(self):
        case = self.case()
        data = common.ask(self, f"Audit {case.case_id}", [("r", "Decision", "choice", ["APPROVE", "REJECT"], ""),
                                                          ("n", "Note (needed when rejecting)", "text", None, "")])
        if data:
            case.audit(self.user, data["r"] == "APPROVE", data["n"])
            self.finish(case.patient_id)

    @guarded
    def bill(self, kind):
        case = self.case()
        data = common.ask(self, kind.title(), [("a", "Amount", "text", None, ""), ("r", "Reference", "text", None, "")])
        if data:
            FinancialTransaction.record(self.user, case, kind, data["a"], data["r"])
            self.finish(case.patient_id)

    @guarded
    def calculate(self):
        SpecialistPayment.calculate(self.user, self.case())
        self.refresh()

    @guarded
    def approve_payment(self):
        SpecialistPayment.get(self.payments.selected()).approve(self.user)
        self.refresh()

    @guarded
    def pay(self):
        payment = SpecialistPayment.get(self.payments.selected())
        data = common.ask(self, "Payment reference", [("r", "Reference", "text", None, "")])
        if data:
            payment.mark_paid(self.user, data["r"])
            self.refresh()

    @guarded
    def new_rule(self):
        data = common.ask(self, "New payment rule", [("n", "Name", "text", None, ""),
                                                     ("k", "Kind", "choice", ["PERCENTAGE", "FIXED"], "PERCENTAGE"),
                                                     ("v", "Percentage, or fee per procedure", "text", None, "")])
        if data:
            PaymentRule.create(self.user, data["n"], data["k"], data["v"])

    @guarded
    def assign_rule(self):
        doctors = {f"{d.user_id} - {d.display_name()}": d.user_id for d in auth.specialists()}
        rules = {r.name: r.rule_id for r in PaymentRule.all()}
        data = common.ask(self, "Assign rule", [("d", "Specialist", "choice", list(doctors), ""),
                                                ("r", "Rule", "choice", list(rules), "")])
        if data:
            PaymentRule.assign(self.user, doctors[data["d"]], rules[data["r"]])

    @guarded
    def case_report(self):
        headers, rows = reports.case_report(self.user)
        ReportWindow(self.winfo_toplevel(), "Case report", headers, rows)

    @guarded
    def period_report(self):
        data = common.ask(self, "Period report", [("a", "From (YYYY-MM-DD)", "text", None, ""),
                                                  ("b", "To (YYYY-MM-DD)", "text", None, "")])
        if data:
            headers, rows = reports.period_report(self.user, data["a"], data["b"])
            ReportWindow(self.winfo_toplevel(), "Period report", headers, rows)
