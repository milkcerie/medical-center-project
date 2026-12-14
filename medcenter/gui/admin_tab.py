from tkinter import filedialog, messagebox, ttk
import tkinter as tk

from .. import auth, backup, settings
from ..models import AuditLog, RecordLock, Specialty
from . import common
from .common import Table, buttons, guarded


class AdminTab(ttk.Frame):
    """System administrator: accounts, record-lock timeout, active locks, backup."""

    def __init__(self, parent, user):
        super().__init__(parent)
        self.user = user
        buttons(self, [("Refresh", self.refresh), ("New user", self.new_user), ("Enable / disable", self.toggle),
                       ("Set lock timeout", self.set_timeout), ("Release selected lock", self.release),
                       ("Back up now", self.backup)])
        self.users = Table(self, [("id", "ID", 40), ("name", "Name", 150), ("email", "E-mail", 200),
                                  ("role", "Role", 150), ("active", "Active", 60)], height=10)
        self.users.pack(fill="x", padx=4)
        ttk.Label(self, text="Records currently being edited (select one to release it)").pack(anchor="w", padx=4)
        self.locks = Table(self, [("pid", "Patient", 90), ("who", "Edited by", 150), ("since", "Since", 140),
                                  ("until", "Reserved until", 140)], height=6)
        self.locks.pack(fill="x", padx=4)
        self.refresh()

    @guarded
    def refresh(self):
        self.users.fill([(u.user_id, u.name, u.email, u.LABEL, "yes" if u.active else "no") for u in auth.list_users(self.user)])
        self.locks.fill([(l.patient_id, l.user_name, l.acquired_on, l.expires_on) for l in settings.active_locks(self.user)])

    @guarded
    def new_user(self):
        from ..models import ROLE_CLASSES
        roles = {c.LABEL: r for r, c in ROLE_CLASSES.items()}
        specialties = {s.name: s.specialty_id for s in Specialty.all()}
        data = common.ask(self, "New user", [("n", "Name", "text", None, ""), ("e", "E-mail", "text", None, ""),
                                             ("r", "Role", "choice", list(roles), ""),
                                             ("s", "Specialty (specialists only)", "choice", list(specialties), ""),
                                             ("p", "Password (min. 8 characters)", "password", None, "")])
        if data:
            auth.create_user(self.user, data["n"], data["e"], roles.get(data["r"], ""), data["p"], specialties.get(data["s"]))
            self.refresh()

    @guarded
    def toggle(self):
        uid = int(self.users.selected())
        active = self.users.tree.item(str(uid), "values")[4] == "yes"
        auth.set_active(self.user, uid, not active)
        self.refresh()

    @guarded
    def set_timeout(self):
        from .. import db
        data = common.ask(self, "Record lock timeout", [("m", "Minutes", "text", None, db.setting("lock_minutes"))])
        if data:
            settings.set_lock_minutes(self.user, data["m"])

    @guarded
    def release(self):
        RecordLock.force_release(self.user, self.locks.selected())
        self.refresh()

    @guarded
    def backup(self):
        folder = filedialog.askdirectory(title="Where should the backup go?")
        if folder:
            messagebox.showinfo("Backup", f"Created {backup.create(self.user, folder)}")


class DirectoryTab(ttk.Frame):
    """Departments / specialties and their clinical forms."""

    def __init__(self, parent, user):
        super().__init__(parent)
        self.user = user
        buttons(self, [("New specialty", self.new), ("Edit its form", self.edit_form)])
        self.table = Table(self, [("id", "ID", 40), ("name", "Specialty", 150), ("desc", "Description", 200),
                                  ("fields", "Form fields", 400)], height=8)
        self.table.pack(fill="x", padx=4)
        ttk.Label(self, text="Form format: one field per line:  label | text, number or choice | options (for choice, comma separated)"
                  ).pack(anchor="w", padx=4)
        self.refresh()

    @guarded
    def refresh(self):
        self.table.fill([(s.specialty_id, s.name, s.description, ", ".join(f["label"] for f in s.form))
                         for s in Specialty.all()])

    @guarded
    def new(self):
        data = common.ask(self, "New specialty", [("n", "Name", "text", None, ""), ("d", "Description", "text", None, ""),
                                                  ("f", "Clinical form", "multiline", None, "Notes|text")])
        if data:
            Specialty.create(self.user, data["n"], data["d"], data["f"])
            self.refresh()

    @guarded
    def edit_form(self):
        specialty = Specialty.get(self.table.selected())
        data = common.ask(self, f"Form of {specialty.name}", [("f", "Clinical form", "multiline", None, specialty.template)])
        if data:
            specialty.set_template(self.user, data["f"])
            self.refresh()


class AuditTab(ttk.Frame):
    def __init__(self, parent, user):
        super().__init__(parent)
        self.user = user
        bar = ttk.Frame(self)
        self.query = tk.StringVar(value="")
        ttk.Entry(bar, textvariable=self.query, width=30).pack(side="left", padx=4)
        ttk.Button(bar, text="Search", command=self.refresh).pack(side="left")
        bar.pack(fill="x", pady=4)
        self.table = Table(self, [("id", "#", 50), ("ts", "When", 130), ("who", "Who", 120), ("entity", "Entity", 110),
                                  ("rec", "Record", 90), ("action", "Action", 150), ("old", "Old", 130), ("new", "New", 130)],
                           height=22)
        self.table.pack(fill="both", expand=True)
        self.refresh()

    @guarded
    def refresh(self):
        self.table.fill([(a.audit_id, a.ts, a.user_name, a.entity, a.record_id, a.action, a.old_value or "", a.new_value or "")
                         for a in AuditLog.search(self.user, self.query.get())])
