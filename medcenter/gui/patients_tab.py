import tkinter as tk
from tkinter import ttk

from ..models import Patient
from . import common
from .common import Table, guarded
from .patient_window import PatientWindow

PATIENT_FIELDS = [("first_name", "First name", "text", None, ""), ("last_name", "Last name", "text", None, ""),
                  ("date_of_birth", "Date of birth (YYYY-MM-DD)", "text", None, ""), ("phone", "Phone", "text", None, ""),
                  ("email", "E-mail", "text", None, ""), ("address", "Address", "text", None, ""),
                  ("emergency_contact", "Emergency contact", "text", None, ""),
                  ("medical_notes", "General medical notes", "multiline", None, "")]


class PatientsTab(ttk.Frame):
    def __init__(self, parent, user):
        super().__init__(parent)
        self.user = user
        bar = ttk.Frame(self)
        self.query = tk.StringVar(value="")
        entry = ttk.Entry(bar, textvariable=self.query, width=30)
        entry.pack(side="left", padx=4)
        entry.bind("<Return>", lambda event: self.refresh())
        ttk.Button(bar, text="Search", command=self.refresh).pack(side="left")
        ttk.Button(bar, text="Open patient", command=self.open).pack(side="left", padx=8)
        if user.can("patient.register"):
            ttk.Button(bar, text="Register new patient", command=self.register).pack(side="left")
        bar.pack(fill="x", pady=4)
        self.table = Table(self, [("id", "ID", 80), ("name", "Name", 200), ("dob", "Born", 90), ("phone", "Phone", 130),
                                  ("email", "E-mail", 220)], height=18)
        self.table.pack(fill="both", expand=True)
        self.table.tree.bind("<Double-1>", lambda event: self.open())
        self.refresh()

    @guarded
    def refresh(self):
        self.table.fill([(p.patient_id, p.full_name, p.date_of_birth, p.phone, p.email)
                         for p in Patient.search(self.user, self.query.get())])

    @guarded
    def register(self):
        data = common.ask(self, "Register patient", PATIENT_FIELDS)
        if data:
            patient = Patient.register(self.user, data)
            self.refresh()
            PatientWindow(self.winfo_toplevel(), self.user, patient.patient_id)

    @guarded
    def open(self):
        PatientWindow(self.winfo_toplevel(), self.user, self.table.selected())
