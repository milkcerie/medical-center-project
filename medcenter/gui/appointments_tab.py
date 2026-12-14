from datetime import date, timedelta
from tkinter import messagebox, ttk

from .. import auth
from ..models import Appointment, Patient
from ..models.appointment import TYPES
from . import common
from .common import Table, buttons, guarded


class AppointmentsTab(ttk.Frame):
    def __init__(self, parent, user):
        super().__init__(parent)
        self.user = user
        items = [("Refresh", self.refresh)]
        if user.can("appt.manage"):
            items += [("New appointment", self.new), ("Reschedule", self.reschedule), ("Cancel appointment", self.cancel)]
        items += [("Set status", self.set_status), ("Send due reminders (mock)", self.send_reminders)]
        buttons(self, items)
        self.table = Table(self, [("id", "ID", 80), ("start", "Start", 130), ("min", "Min", 40), ("patient", "Patient", 150),
                                  ("doc", "Specialist", 130), ("type", "Type", 90), ("status", "Status", 90),
                                  ("rem", "Reminder", 150)], height=20)
        self.table.pack(fill="both", expand=True)
        self.refresh()

    @guarded
    def refresh(self):
        self.table.fill([(a.appointment_id, a.start, a.duration_min, a.patient_name, a.specialist_name, a.appt_type,
                          a.status, f"{a.reminder_method} {a.reminder_hours}h before: {a.reminder_status}")
                         for a in Appointment.list(self.user)])

    def current(self):
        return Appointment.get(self.table.selected())

    @guarded
    def new(self):
        patients = {f"{p.patient_id} {p.full_name}": p.patient_id for p in Patient.search(self.user)}
        doctors = {f"{d.user_id} - {d.display_name()}": d.user_id for d in auth.specialists()}
        tomorrow = (date.today() + timedelta(days=1)).isoformat()
        data = common.ask(self, "New appointment", [
            ("p", "Patient", "choice", list(patients), ""), ("d", "Specialist", "choice", list(doctors), ""),
            ("s", "Start (YYYY-MM-DD HH:MM)", "text", None, tomorrow + " 10:00"), ("m", "Minutes", "text", None, "30"),
            ("t", "Type", "choice", TYPES, "Consultation"), ("h", "Reminder hours before", "text", None, "24"),
            ("r", "Reminder by", "choice", ["EMAIL", "SMS"], "EMAIL")])
        if data:
            Appointment.create(self.user, patients.get(data["p"]), doctors.get(data["d"]), data["s"], data["m"], data["t"],
                               data["h"], data["r"])
            self.refresh()

    @guarded
    def reschedule(self):
        apt = self.current()
        data = common.ask(self, "Reschedule", [("s", "New start (YYYY-MM-DD HH:MM)", "text", None, apt.start),
                                               ("m", "Minutes", "text", None, str(apt.duration_min))])
        if data:
            apt.reschedule(self.user, data["s"], data["m"])
            self.refresh()

    @guarded
    def cancel(self):
        self.current().set_status(self.user, "CANCELLED")
        self.refresh()

    @guarded
    def set_status(self):
        apt = self.current()
        data = common.ask(self, "Appointment status", [("s", "Status", "choice",
                                                        ["CONFIRMED", "COMPLETED", "MISSED", "CANCELLED"], "")])
        if data:
            apt.set_status(self.user, data["s"])
            self.refresh()

    @guarded
    def send_reminders(self):
        messagebox.showinfo("Reminders", f"{Appointment.send_due_reminders()} reminder(s) written to data/outbox.log (mock).")
        self.refresh()
