import tkinter as tk
from tkinter import ttk

from .. import auth
from ..models import Appointment, RecordLock
from . import common
from .admin_tab import AdminTab, AuditTab, DirectoryTab
from .appointments_tab import AppointmentsTab
from .common import guarded
from .finance_tab import FinanceTab
from .patients_tab import PatientsTab


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Medical Center Management System")
        self.geometry("1050x680")
        self.user = None
        self.show_login()

    def clear(self):
        for child in self.winfo_children():
            child.destroy()

    def show_login(self):
        self.clear()
        frame = ttk.Frame(self)
        frame.place(relx=0.5, rely=0.4, anchor="center")
        ttk.Label(frame, text="Medical Center Management System", font=("TkDefaultFont", 16, "bold")).grid(columnspan=2, pady=10)
        ttk.Label(frame, text="E-mail").grid(row=1, column=0, sticky="e")
        ttk.Label(frame, text="Password").grid(row=2, column=0, sticky="e")
        self.email = ttk.Entry(frame, width=32)
        self.password = ttk.Entry(frame, width=32, show="*")
        self.email.grid(row=1, column=1, padx=4, pady=3)
        self.password.grid(row=2, column=1, padx=4, pady=3)
        self.password.bind("<Return>", lambda event: self.login())
        ttk.Button(frame, text="Log in", command=self.login).grid(row=3, columnspan=2, pady=8)
        ttk.Label(frame, text="Demo: reception@ / arunkumar@ / li@ / huang@ / dhal@ / admin@medcenter.test, password demo1234"
                  ).grid(row=4, columnspan=2)

    @guarded
    def login(self):
        self.user = auth.login(self.email.get(), self.password.get())
        Appointment.send_due_reminders()
        self.show_main()

    def show_main(self):
        self.clear()
        u = self.user
        bar = ttk.Frame(self)
        ttk.Label(bar, text=f"{u.display_name()}  -  {u.LABEL}").pack(side="left", padx=6)
        ttk.Button(bar, text="Log out", command=self.logout).pack(side="right", padx=4)
        ttk.Button(bar, text="Change password", command=self.change_password).pack(side="right")
        bar.pack(fill="x", pady=3)
        notebook = ttk.Notebook(self)
        for permission, title, tab in (("patient.view", "Patients", PatientsTab), ("appt.view", "Appointments", AppointmentsTab),
                                       ("finance.view", "Finance", FinanceTab), ("directory.manage", "Departments", DirectoryTab),
                                       ("audit.view", "Audit log", AuditTab), ("users.manage", "System", AdminTab)):
            if u.can(permission):
                notebook.add(tab(notebook, u), text=title)
        self.notebook = notebook
        notebook.pack(fill="both", expand=True)

    def logout(self):
        RecordLock.release_all(self.user)
        self.user = None
        self.show_login()

    @guarded
    def change_password(self):
        data = common.ask(self, "Change password", [("o", "Current password", "password", None, ""),
                                                    ("n", "New password", "password", None, "")])
        if data:
            auth.change_password(self.user, data["o"], data["n"])
