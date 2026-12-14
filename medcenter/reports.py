"""Case-level and period-based financial reports (SRS 4.5). Each returns (headers, rows)."""
import csv
from datetime import date

from . import db
from .exceptions import ValidationError
from .models import Case


def case_report(user):
    user.require("reports")
    rows = []
    for c in Case.all(user):
        m = c.financials
        patient = db.one("SELECT first_name || ' ' || last_name FROM patients WHERE patient_id = ?", (c.patient_id,))[0]
        rows.append((c.case_id, patient, c.status, c.audit_status, m["estimated"], m["actual"], m["variance"],
                     m["invoiced"], m["paid"], m["outstanding"], c.variance_note))
    return ("Case", "Patient", "Status", "Audit", "Estimated", "Actual", "Variance", "Invoiced", "Paid",
            "Outstanding", "Variance explanation"), rows


def period_report(user, start, end):
    user.require("reports")
    try:
        date.fromisoformat(start), date.fromisoformat(end)
    except ValueError:
        raise ValidationError("Dates must look like 2026-12-31.") from None
    rows = [(r["type"], r["n"], round(r["s"], 2)) for r in db.query(
        "SELECT type, COUNT(*) n, SUM(amount) s FROM transactions WHERE txn_date BETWEEN ? AND ? GROUP BY type", (start, end))]
    pay = db.one("SELECT COUNT(*), COALESCE(SUM(amount), 0) FROM specialist_payments WHERE calculated_on BETWEEN ? AND ?",
                 (start, end))
    rows.append(("SPECIALIST PAYMENTS (calculated)", pay[0], round(pay[1], 2)))
    return ("Item", "Count", "Total"), rows


def to_csv(headers, rows, path):
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.writer(f)
        writer.writerow(headers)
        writer.writerows(rows)
