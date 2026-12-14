from datetime import datetime, timedelta

from .. import db
from ..exceptions import PermissionDenied, ValidationError
from .audit_log import AuditLog
from .base import Entity

TYPES = ("Consultation", "Treatment", "Follow-up", "Check-up")
FORMAT = "%Y-%m-%d %H:%M"
NEXT = {"PENDING": {"CONFIRMED", "CANCELLED", "MISSED", "COMPLETED"},
        "CONFIRMED": {"COMPLETED", "CANCELLED", "MISSED"},
        "COMPLETED": set(), "CANCELLED": set(), "MISSED": set()}


class Appointment(Entity):
    TABLE, KEY = "appointments", "appointment_id"
    FIELDS = ("appointment_id", "patient_id", "specialist_id", "specialty_id", "start", "duration_min", "appt_type",
              "status", "reminder_hours", "reminder_method", "reminder_status", "reminder_sent_on")

    @property
    def specialist_name(self):
        return db.one("SELECT name FROM users WHERE user_id = ?", (self.specialist_id,))[0]

    @property
    def patient_name(self):
        return db.one("SELECT first_name || ' ' || last_name FROM patients WHERE patient_id = ?", (self.patient_id,))[0]

    @property
    def end(self):
        return datetime.strptime(self.start, FORMAT) + timedelta(minutes=self.duration_min)

    @staticmethod
    def _check(start, duration, specialist_id, ignore_id=None):
        try:
            begin = datetime.strptime(start.strip(), FORMAT)
            minutes = int(duration)
        except ValueError:
            raise ValidationError("Use the date format 2026-12-31 14:30 and a whole number of minutes.") from None
        if begin < db.now():
            raise ValidationError("The appointment must be in the future.")
        if not 5 <= minutes <= 480:
            raise ValidationError("The duration must be between 5 and 480 minutes.")
        end = begin + timedelta(minutes=minutes)
        for other in Appointment.where("specialist_id = ? AND status <> 'CANCELLED' AND appointment_id <> ?",
                                       (specialist_id, ignore_id or "")):
            if datetime.strptime(other.start, FORMAT) < end and begin < other.end:
                raise ValidationError(f"The specialist already has an appointment from {other.start[11:]} "
                                      f"to {other.end:%H:%M} on {other.start[:10]}.")
        return begin.strftime(FORMAT), minutes

    @classmethod
    def create(cls, user, patient_id, specialist_id, start, duration, appt_type, reminder_hours=24, method="EMAIL"):
        user.require("appt.manage")
        spec = db.one("SELECT specialty_id FROM users WHERE user_id = ? AND active = 1", (specialist_id,))
        if spec is None or spec[0] is None:
            raise ValidationError("Choose a specialist.")
        if appt_type not in TYPES or method not in ("EMAIL", "SMS"):
            raise ValidationError("Choose an appointment type and a reminder method.")
        try:
            hours = int(reminder_hours)
        except ValueError:
            raise ValidationError("Reminder hours must be a whole number.") from None
        if not 1 <= hours <= 168:
            raise ValidationError("Reminders can be sent 1 to 168 hours before.")
        with db.transaction():
            begin, minutes = cls._check(start, duration, specialist_id)
            apt_id = db.next_id("APT")
            db.run("INSERT INTO appointments (appointment_id, patient_id, specialist_id, specialty_id, start, duration_min, "
                   "appt_type, reminder_hours, reminder_method) VALUES (?,?,?,?,?,?,?,?,?)",
                   (apt_id, patient_id, specialist_id, spec[0], begin, minutes, appt_type, hours, method))
            AuditLog.write(user, "Appointment", apt_id, "CREATE", new=begin)
        return cls.get(apt_id)

    def reschedule(self, user, start, duration):
        user.require("appt.manage")
        if self.status in ("COMPLETED", "CANCELLED", "MISSED"):
            raise ValidationError("This appointment is closed.")
        with db.transaction():
            begin, minutes = self._check(start, duration, self.specialist_id, self.appointment_id)
            db.run("UPDATE appointments SET start=?, duration_min=?, reminder_status='PENDING', reminder_sent_on=NULL "
                   "WHERE appointment_id=?", (begin, minutes, self.appointment_id))
            AuditLog.write(user, "Appointment", self.appointment_id, "RESCHEDULE", self.start, begin)

    def set_status(self, user, status):
        if not (user.can("appt.manage") or (user.can("appt.status") and self.specialist_id == user.user_id)):
            raise PermissionDenied("You may not change this appointment.")
        if status not in NEXT.get(self.status, ()):
            raise ValidationError(f"An appointment that is {self.status.lower()} cannot become {status.lower()}.")
        with db.transaction():
            db.run("UPDATE appointments SET status = ? WHERE appointment_id = ?", (status, self.appointment_id))
            AuditLog.write(user, "Appointment", self.appointment_id, "STATUS", self.status, status)
        self.status = status

    @classmethod
    def list(cls, user):
        user.require("appt.view")
        if user.is_specialist:
            return cls.where("specialist_id = ?", (user.user_id,), order="start")
        return cls.where(order="start")

    @classmethod
    def send_due_reminders(cls):
        """Mock notification module: writes the message to data/outbox.log and records the status."""
        sent = 0
        rows = db.query("SELECT a.*, p.first_name || ' ' || p.last_name AS patient, p.email, p.phone, u.name AS doctor "
                        "FROM appointments a JOIN patients p USING (patient_id) JOIN users u ON u.user_id = a.specialist_id "
                        "WHERE a.reminder_status = 'PENDING' AND a.status IN ('PENDING', 'CONFIRMED')")
        with db.transaction():
            for r in rows:
                begin = datetime.strptime(r["start"], FORMAT)
                if begin <= db.now():
                    db.run("UPDATE appointments SET reminder_status='NOT_SENT' WHERE appointment_id=?", (r["appointment_id"],))
                elif begin - timedelta(hours=r["reminder_hours"]) <= db.now():
                    target = r["email"] if r["reminder_method"] == "EMAIL" else r["phone"]
                    with open(db.DATA_DIR / "outbox.log", "a", encoding="utf-8") as out:
                        out.write(f"[{db.stamp()}] MOCK {r['reminder_method']} to {r['patient']} <{target}>: "
                                  f"reminder, appointment {r['appointment_id']} with Dr. {r['doctor']} on {r['start']}\n")
                    db.run("UPDATE appointments SET reminder_status='SENT', reminder_sent_on=? WHERE appointment_id=?",
                           (db.stamp(), r["appointment_id"]))
                    sent += 1
        return sent
