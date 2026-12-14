# Medical Center Management System

Program Design final project. Python 3, Tkinter and SQLite, standard library only. All data is fictitious,
reminders are mocked (`data/outbox.log`) and no real payments happen.

## Run

```bash
python main.py                 # first start creates data/ with demo data
python main.py --reset-demo    # start again from the demo data
python main.py --restore backup.zip
python -m unittest discover -s tests
```

Needs Python 3.9+ with Tkinter (`sudo apt install python3-tk` on Debian/Ubuntu).
Demo logins, password `demo1234`: `reception@`, `arunkumar@` (dentist), `li@` (podiatrist), `huang@` (dermatology),
`finance@`, `admin@` + `medcenter.test`.

**Try the record lock:** run `python main.py` twice, log in as `arunkumar@` in one and `reception@` in the other, open the
same patient (PAT-0002) in both and press *Start editing* in both. The second user gets a message saying who is editing,
and cannot save anything.

## Structure

```
main.py              start-up
medcenter/
  db.py              schema (all tables), connection, transactions, ids
  auth.py            login, user accounts      reports.py  backup.py  settings.py  seed.py (demo data)
  models/            one class per file: User > Receptionist, FinanceUser, SystemAdministrator,
                     Specialist (abstract) > Dentist, Podiatrist, OtherSpecialist; Patient, Specialty, Case,
                     TreatmentPlan, ClinicalRecord, Attachment, Appointment, Budget, FinancialTransaction,
                     PaymentRule (abstract) > PercentageRule, FixedFeeRule; SpecialistPayment, AuditLog, RecordLock
  gui/               Tkinter screens
tests/               42 tests (rules + headless GUI smoke test), docs/diagrams/  the four diagrams
```

The models contain the business rules (permissions, validation, locking, audit); the GUI only calls them.

## Where the SRS requirements are

| SRS | Where |
|---|---|
| 3 roles, permissions, privacy | `models/*user*.py`, `receptionist.py` ... (permission sets); `user.require()` in every model method; finance never sees medical notes; sysadmin has no patient access; specialists only see their own cases |
| 4.1 patients | `patient.py` (unique `PAT-0001` ids, validation, duplicate check, search); patient window shows appointments, cases, finance |
| 4.2 specialties, cases, forms, files | `specialty.py` (form stored as text per specialty - a new specialty needs no code), `case.py`, `clinical_record.py`, `attachment.py` |
| 4.3 appointments, reminders | `appointment.py` (status flow, conflict check per specialist, reminder hours/method/status, mock sender) |
| 4.4 budget, costs | `budget.py`, `financial_transaction.py`, `treatment_plan.py` (estimate vs actual, invoiced, paid, outstanding, warnings, variance must be explained when completing a case) |
| 4.5 specialist payment, audit | `payment_rule.py` + two subclasses, `specialist_payment.py` (completed + approved cases only; pending > approved > paid), `audit_log.py`, `reports.py` |
| 4.6 record lock | `record_lock.py` |
| 5 non-functional | PBKDF2 passwords, CHECK/UNIQUE/FK constraints in `db.py`, append-only audit table, backup zip (`backup.py`), attachment name sanitising |

## Design decisions

- **Locking (4.6).** One row per patient in `record_locks` with the patient id as PRIMARY KEY, so the database refuses a
  second lock. It has an expiry (default 15 minutes, set by the system administrator) that the open window renews every minute, so
  abandoned sessions free themselves. Every write to a patient record checks the lock inside its own transaction
  (`RecordLock.require`), so no one can overwrite another user's changes. **Read-only viewing is allowed while someone edits**;
  the user is told who holds the lock and can wait or ask that person or the administrator, who can force-release it.
  Not locked: appointments and finance, which do not edit the clinical record.
- **Estimate vs actual.** A treatment plan holds the estimate; actual costs are separate transactions. Finance audits a case before
  anything is invoiced, and costs cannot change after approval.
- **Specialists share one `users` table** (a `specialty_id` column). The subclasses differ in role, not in data.
- **Money** is stored as rounded two-decimal numbers (a real system would use integer cents).
- **Simplifications:** no rooms (the SRS makes them optional), no login lockout, no separate "request access" queue,
  dates are typed as `YYYY-MM-DD`.
- **Testing limit:** Tkinter was not available where this was built, so the GUI was only tested headless
  (`tests/fake_tk.py`). Run the app once and check the layout.

Diagrams are regenerated with `python docs/generate_diagrams.py` (needs matplotlib and Graphviz).
