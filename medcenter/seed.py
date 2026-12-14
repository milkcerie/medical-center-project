"""Demo data: the SRS section 8 scenario, all fictitious. Demo password for every account: demo1234."""
from contextlib import contextmanager
from datetime import timedelta

from . import auth, db
from .models import (Appointment, Attachment, Budget, Case, ClinicalRecord, FinancialTransaction, Patient,
                     RecordLock, SpecialistPayment, TreatmentPlan, make_user)

PASSWORD = "demo1234"
ACCOUNTS = [("Receptionist / Administrator", "reception@medcenter.test"), ("Dentist", "arunkumar@medcenter.test"),
            ("Podiatrist", "li@medcenter.test"), ("Other specialist (dermatology)", "huang@medcenter.test"),
            ("Finance", "dhal@medcenter.test"), ("System administrator", "admin@medcenter.test")]

DENTAL = "Affected teeth|text\nTreatment type|choice|Examination,Cleaning,Filling,Root canal,Extraction\nPain level (0-10)|number"
PODIATRY = "Affected foot|choice|Left,Right,Both\nAssessment|text\nFootwear advice|text"
DERMA = "Affected area|text\nSkin type|choice|I,II,III,IV,V,VI\nLesion size (mm)|number"


def user(email):
    return make_user(db.one("SELECT * FROM users WHERE email = ?", (email,)))


@contextmanager
def editing(who, patient_id):
    RecordLock.acquire(who, patient_id)
    try:
        yield
    finally:
        RecordLock.release(who, patient_id)


def seed():
    ids = {}
    with db.transaction():
        for name, desc, tpl in (("Dentistry", "Teeth and mouth", DENTAL), ("Podiatry", "Feet", PODIATRY),
                                ("Dermatology", "Skin", DERMA)):
            cur = db.run("INSERT INTO specialties (name, description, template) VALUES (?,?,?)", (name, desc, tpl))
            ids[name] = cur.lastrowid
        for name, kind, value in (("60% of approved case cost", "PERCENTAGE", 60), ("40 per procedure", "FIXED", 40)):
            db.run("INSERT INTO payment_rules (name, kind, value) VALUES (?,?,?)", (name, kind, value))
        auth.insert_user("Ann Zhao", "admin@medcenter.test", "SYSTEM_ADMIN", PASSWORD)
        auth.insert_user("Mira Sridhar", "reception@medcenter.test", "RECEPTIONIST", PASSWORD)
        auth.insert_user("Varnika Arunkumar", "arunkumar@medcenter.test", "DENTIST", PASSWORD, ids["Dentistry"])
        auth.insert_user("Effie Li", "li@medcenter.test", "PODIATRIST", PASSWORD, ids["Podiatry"])
        auth.insert_user("Mia Huang", "huang@medcenter.test", "OTHER_SPECIALIST", PASSWORD, ids["Dermatology"])
        auth.insert_user("Anish Dhal", "dhal@medcenter.test", "FINANCE", PASSWORD)
        db.run("UPDATE users SET payment_rule_id = 1 WHERE email IN ('arunkumar@medcenter.test', 'li@medcenter.test')")
        db.run("UPDATE users SET payment_rule_id = 2 WHERE email = 'huang@medcenter.test'")

    rec, arunkumar, li, huang, dhal = (user(f"{n}@medcenter.test") for n in ("reception", "arunkumar", "li", "huang", "finance"))
    today = db.now().date()
    people = [dict(first_name="John", last_name="Smith", date_of_birth="1980-05-14", phone="+34 600 111 222",
                   email="john.smith@example.com", address="Madrid", emergency_contact="Anna Smith +34 600 333 444",
                   medical_notes="Allergic to penicillin."),
              dict(first_name="Mary", last_name="Jones", date_of_birth="1992-11-03", phone="+34 600 555 666",
                   email="mary.jones@example.com", address="Toledo", emergency_contact="Tom Jones +34 600 777 888"),
              dict(first_name="Peter", last_name="White", date_of_birth="1975-02-20", phone="+34 600 999 000",
                   email="peter.white@example.com")]
    john, mary, peter = (Patient.register(rec, p) for p in people)

    # John Smith: a completed dental case and a completed podiatry case (SRS Appendix E / F)
    for who, ptext, est, costs, diag, note, rec_vals in (
            (arunkumar, "Examination\nFilling\nCleaning", 200, (100, 80), "Caries on two molars", "Cleaning needed less time",
             {"Affected teeth": "36, 37", "Treatment type": "Filling", "Pain level (0-10)": "4"}),
            (li, "Assessment\nCustom orthotics", 140, (120,), "Plantar fasciitis", "Fewer sessions were needed",
             {"Affected foot": "Right", "Assessment": "Heel pain in the morning"})):
        with editing(who, john.patient_id):
            case = Case.open(who, john.patient_id)
            case.save_diagnosis(who, diag, "IN_TREATMENT")
            TreatmentPlan.save(who, case, ptext, 3, est)
            ClinicalRecord.add(who, case, str(today - timedelta(days=30)), rec_vals, "First visit")
        placeholder = db.DATA_DIR / "xray.txt"
        placeholder.write_text("Demo image placeholder")
        with editing(who, john.patient_id):
            Attachment.add(who, case, placeholder, "Initial x-ray (demo file)")
        TreatmentPlan.for_case(case.case_id).approve(rec)
        for c in costs:
            FinancialTransaction.record(who, case, "ACTUAL_COST", c)
        with editing(who, john.patient_id):
            case.complete(who, note)
        case.audit(dhal, True)
        FinancialTransaction.record(dhal, case, "INVOICE", sum(costs))
    Budget.set(rec, john.patient_id, 350)
    cases = Case.for_patient(dhal, john.patient_id)
    FinancialTransaction.record(dhal, cases[0], "PAYMENT", 180, "BANK-001")
    FinancialTransaction.record(dhal, cases[1], "PAYMENT", 70, "BANK-002")
    pay = SpecialistPayment.calculate(dhal, cases[0])
    pay.approve(dhal)
    SpecialistPayment.calculate(dhal, cases[1])

    # Mary Jones: open dental case that is above her budget (shows the warnings)
    with editing(arunkumar, mary.patient_id):
        case = Case.open(arunkumar, mary.patient_id)
        case.save_diagnosis(arunkumar, "Wisdom tooth impaction", "IN_TREATMENT")
        TreatmentPlan.save(arunkumar, case, "Examination\nExtraction", 2, 450)
    Budget.set(rec, mary.patient_id, 300)
    FinancialTransaction.record(arunkumar, case, "ACTUAL_COST", 120)
    # Peter White: open dermatology case
    with editing(huang, peter.patient_id):
        Case.open(huang, peter.patient_id)

    for patient, doctor, days, hour, kind in ((mary, arunkumar, 1, 10, "Treatment"), (peter, huang, 3, 9, "Consultation"),
                                              (john, li, 7, 16, "Follow-up")):
        day = (today + timedelta(days=days)).isoformat()
        Appointment.create(rec, patient.patient_id, doctor.user_id, f"{day} {hour:02d}:00", 30, kind)
    db.run("INSERT INTO appointments (appointment_id, patient_id, specialist_id, specialty_id, start, duration_min, appt_type, status, "
           "reminder_status) VALUES ('APT-0000', ?, ?, ?, ?, 30, 'Consultation', 'COMPLETED', 'SENT')",
           (john.patient_id, arunkumar.user_id, arunkumar.specialty_id, f"{today - timedelta(days=30)} 09:00"))
    Appointment.send_due_reminders()
