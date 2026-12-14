import tkinter as tk
from datetime import date
import webbrowser
from tkinter import filedialog, messagebox, ttk

from ..exceptions import LockError
from ..models import (Appointment, Attachment, Budget, Case, ClinicalRecord, FinancialTransaction, Patient,
                      RecordLock, Specialty, TreatmentPlan)
from . import common
from .common import Table, buttons, guarded, set_text

HEARTBEAT_MS = 60_000


class PatientWindow(tk.Toplevel):
    """One patient: details, cases, appointments, finance. Anyone may look; editing needs the record lock."""

    def __init__(self, master, user, patient_id):
        super().__init__(master)
        self.user, self.pid, self.closed = user, patient_id, False
        self.title(f"Patient {patient_id}")
        self.protocol("WM_DELETE_WINDOW", self.close)
        top = ttk.Frame(self)
        self.banner = ttk.Label(top, text="")
        self.banner.pack(side="left", padx=6)
        if user.can_any("patient.edit", "patient.medical", "clinical.edit"):
            ttk.Button(top, text="Start editing", command=self.start_editing).pack(side="left", padx=4)
            ttk.Button(top, text="Stop editing", command=self.stop_editing).pack(side="left")
        top.pack(fill="x", pady=4)
        self.info = tk.Text(self, width=110, height=12, state="disabled")
        self.info.pack(fill="x", padx=6)
        if user.can_any("patient.edit", "patient.medical"):
            buttons(self, [("Edit details", self.edit_details)] +
                    ([("Open new case", self.new_case)] if user.can("case.create") else []))
        elif user.can("case.create"):
            buttons(self, [("Open new case", self.new_case)])
        ttk.Label(self, text="Cases").pack(anchor="w", padx=6)
        self.cases = Table(self, [("id", "Case", 90), ("spec", "Specialty", 110), ("doc", "Specialist", 130),
                                  ("status", "Status", 100), ("audit", "Cost audit", 90), ("est", "Estimate", 80),
                                  ("act", "Actual", 80)], height=4)
        self.cases.pack(fill="x", padx=6)
        self.cases.on_select(self.show_case)
        if user.can("clinical.edit"):
            buttons(self, [("Diagnosis / status", self.diagnosis), ("Treatment plan", self.plan),
                           ("Add clinical record", self.add_record), ("Attach file", self.attach),
                           ("Open file", self.open_file), ("Record actual cost", self.cost),
                           ("Complete case", self.complete)])
        self.detail = tk.Text(self, width=110, height=14, state="disabled")
        self.detail.pack(fill="both", expand=True, padx=6, pady=4)
        self.refresh()
        self.after(HEARTBEAT_MS, self.heartbeat)

    # ---- lock handling
    @guarded
    def start_editing(self):
        lock, other = RecordLock.acquire(self.user, self.pid)
        if other:
            messagebox.showinfo("Record in use", other.describe() + ".\n\nYou can look at the record (read-only). "
                                "Next step: wait until they stop editing, or ask them or the system administrator "
                                "to release it. A forgotten lock ends by itself after its timeout.")
        self.refresh()

    def stop_editing(self):
        RecordLock.release(self.user, self.pid)
        self.refresh()

    def heartbeat(self):
        if self.closed:
            return
        holder = RecordLock.holder(self.pid)
        if holder and holder.user_id == self.user.user_id:
            try:
                RecordLock.renew(self.user, self.pid)
            except LockError as error:
                messagebox.showwarning("Editing ended", str(error))
        self.update_banner()
        self.after(HEARTBEAT_MS, self.heartbeat)

    def close(self):
        self.closed = True
        RecordLock.release(self.user, self.pid)
        self.destroy()

    def update_banner(self):
        holder = RecordLock.holder(self.pid)
        if holder is None:
            text = "View only. Press 'Start editing' to change this record."
        elif holder.user_id == self.user.user_id:
            text = f"You are editing this record (reserved until {holder.expires_on[11:16]}, renewed while the window is open)."
        else:
            text = "READ-ONLY: " + holder.describe()
        self.banner.configure(text=text)

    # ---- display
    @guarded
    def refresh(self):
        self.update_banner()
        p, u = Patient.get(self.pid), self.user
        lines = [f"{p.patient_id}   {p.full_name}   born {p.date_of_birth}   registered {p.registered_on}",
                 f"Phone: {p.phone}    E-mail: {p.email}    Address: {p.address}",
                 f"Emergency contact: {p.emergency_contact}",
                 f"General medical notes: {p.visible_notes(u)}"]
        if u.can("appt.view"):
            lines.append("Appointments: " + ("; ".join(f"{a.start} {a.appt_type} with {a.specialist_name} ({a.status})"
                                                        for a in Appointment.list(u) if a.patient_id == self.pid) or "none"))
        if u.can("finance.view"):
            s, b = FinancialTransaction.summary(patient_id=self.pid), Budget.for_patient(self.pid)
            lines.append(f"Money: budget {b.approved_amount:.2f}" if b else "Money: no budget set")
            lines[-1] += (f" | estimated {s['estimated']:.2f} | actual {s['actual']:.2f} | invoiced {s['invoiced']:.2f}"
                          f" | paid {s['paid']:.2f} | outstanding {s['outstanding']:.2f}")
            lines += ["WARNING: " + w for w in Budget.warnings(self.pid)]
        set_text(self.info, "\n".join(lines))
        shown = Case.for_patient(u, self.pid) if u.can("case.view") else []
        chosen = self.cases.tree.selection()
        self.cases.fill([(c.case_id, c.specialty_name, c.specialist_name, c.status, c.audit_status,
                          f"{c.financials['estimated']:.2f}", f"{c.financials['actual']:.2f}") for c in shown])
        if chosen and self.cases.tree.exists(chosen[0]):
            self.cases.tree.selection_set(chosen[0])             # keep the selected case after a refresh
        self.show_case()

    def show_case(self):
        chosen = self.cases.tree.selection()
        if not chosen:
            return set_text(self.detail, "Select a case to see its details.")
        case, u = Case.get(chosen[0]), self.user
        plan, money = case.plan, case.financials
        lines = [f"{case.case_id} | {case.specialty_name} | {case.specialist_name} | opened {case.opened_on} | {case.status}",
                 f"Diagnosis: {case.diagnosis or '-'}"]
        if plan:
            lines.append(f"Plan ({'approved' if plan.approved else 'waiting for approval'}): {plan.sessions} sessions, "
                         f"estimate {plan.estimated_cost:.2f}; procedures: {', '.join(plan.procedures.splitlines())}")
        lines.append(f"Estimate {money['estimated']:.2f} | actual {money['actual']:.2f} | difference {money['variance']:+.2f} "
                     f"| invoiced {money['invoiced']:.2f} | paid {money['paid']:.2f} | outstanding {money['outstanding']:.2f}")
        if case.variance_note:
            lines.append("Explanation of the difference: " + case.variance_note)
        if u.can("clinical.edit") and u.can_access_case(case):
            for r in ClinicalRecord.for_case(case.case_id):
                lines.append(f"Record {r.visit_date}: " + "; ".join(f"{k}: {v}" for k, v in r.values.items() if v)
                             + (f" | {r.observations}" if r.observations else ""))
            for a in Attachment.for_case(case.case_id):
                lines.append(f"File #{a.attachment_id}: {a.description} ({a.file_type}, {a.uploaded_on[:10]})")
        else:
            lines.append("(Clinical records and files are only visible to the responsible specialist.)")
        set_text(self.detail, "\n".join(lines))

    def case(self):
        return Case.get(self.cases.selected())

    # ---- actions
    @guarded
    def edit_details(self):
        from .patients_tab import PATIENT_FIELDS
        p = Patient.get(self.pid)
        data = common.ask(self, "Edit patient", [(k, label, kind, o, getattr(p, k)) for k, label, kind, o, _ in PATIENT_FIELDS])
        if data:
            p.update(self.user, data)
            self.refresh()

    @guarded
    def new_case(self):
        Case.open(self.user, self.pid)
        self.refresh()

    @guarded
    def diagnosis(self):
        case = self.case()
        data = common.ask(self, "Diagnosis", [("d", "Diagnosis", "multiline", None, case.diagnosis),
                                              ("s", "Status", "choice", ["OPEN", "IN_TREATMENT"], case.status)])
        if data:
            case.save_diagnosis(self.user, data["d"], data["s"])
            self.refresh()

    @guarded
    def plan(self):
        case, plan = self.case(), self.case().plan
        data = common.ask(self, "Treatment plan", [
            ("p", "Procedures (one per line)", "multiline", None, plan.procedures if plan else ""),
            ("n", "Sessions", "text", None, str(plan.sessions) if plan else "1"),
            ("c", "Estimated cost", "text", None, f"{plan.estimated_cost:.2f}" if plan else "")])
        if data:
            TreatmentPlan.save(self.user, case, data["p"], data["n"], data["c"])
            self.refresh()
            self.warn()

    @guarded
    def add_record(self):
        case = self.case()
        form = Specialty.get(case.specialty_id).form
        fields = [("_date", "Visit date (YYYY-MM-DD)", "text", None, date.today().isoformat())]
        fields += [(f"f{i}", f["label"], "choice" if f["type"] == "choice" else "text", f["options"], "")
                   for i, f in enumerate(form)]
        fields.append(("_obs", "Observations", "multiline", None, ""))
        data = common.ask(self, f"Clinical record - {case.specialty_name}", fields)
        if data:
            ClinicalRecord.add(self.user, case, data["_date"], {f["label"]: data[f"f{i}"] for i, f in enumerate(form)},
                               data["_obs"])
            self.refresh()

    @guarded
    def attach(self):
        case = self.case()
        path = filedialog.askopenfilename(title="Choose an image or document")
        if path:
            data = common.ask(self, "Describe the file", [("d", "Description", "text", None, "")])
            if data:
                Attachment.add(self.user, case, path, data["d"])
                self.refresh()

    @guarded
    def open_file(self):
        case = self.case()
        files = {f"#{a.attachment_id} {a.description}": a for a in Attachment.for_case(case.case_id)}
        data = common.ask(self, "Open file", [("f", "File", "choice", list(files), "")]) if files else None
        if data and data["f"]:
            webbrowser.open(files[data["f"]].open_path(self.user, case).as_uri())

    @guarded
    def cost(self):
        case = self.case()
        data = common.ask(self, "Actual cost", [("a", "Amount", "text", None, ""), ("n", "Note", "text", None, "")])
        if data:
            FinancialTransaction.record(self.user, case, "ACTUAL_COST", data["a"], note=data["n"])
            self.refresh()
            self.warn()

    @guarded
    def complete(self):
        case = self.case()
        data = common.ask(self, "Complete case", [("n", "Explain any difference between estimate and actual cost",
                                                   "multiline", None, "")])
        if data is not None:
            case.complete(self.user, data["n"])
            self.refresh()

    def warn(self):
        warnings = Budget.warnings(self.pid) if self.user.can("finance.view") else []
        if warnings:
            messagebox.showwarning("Budget warning", "\n".join(warnings))
