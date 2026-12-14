"""Regenerates the four diagrams in docs/diagrams/ (PNG).

    python docs/generate_diagrams.py

Needs matplotlib (pip install matplotlib) and the Graphviz `dot` program. The class diagram and the ERD
are built from the real code (classes) and the real schema (tables), so they cannot drift from the program.
"""
from __future__ import annotations

import html
import inspect
import re
import sqlite3
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "docs" / "diagrams"
sys.path.insert(0, str(ROOT))

BOX = "#DCE6F2"       # light blue-grey class boxes, like the examples
LINE = "#2F3B4C"
GREEN = "#7CC576"


# ------------------------------------------------------------------ class diagram (Graphviz)
def class_label(cls):
    abstract = inspect.isabstract(cls)
    attrs = [f"- {f}" for f in vars(cls).get("FIELDS", ())]
    methods = []
    for name, value in vars(cls).items():
        if name.startswith("_") or name in ("TABLE", "KEY", "FIELDS", "ROLE", "LABEL", "PERMISSIONS", "EDITABLE", "TYPES", "STATUSES"):
            continue
        if isinstance(value, (staticmethod, classmethod, property)) or inspect.isfunction(value):
            methods.append(f"+ {name}()")
    title = html.escape(cls.__name__)
    head = f'<I><B>{title}</B></I>' if abstract else f'<B>{title}</B>'
    rows = [f'<TR><TD ALIGN="CENTER" BORDER="0">{"&lt;&lt;abstract&gt;&gt;<BR/>" if abstract else ""}{head}</TD></TR>']
    if attrs:
        rows.append('<HR/><TR><TD ALIGN="LEFT" BORDER="0">' + '<BR ALIGN="LEFT"/>'.join(html.escape(a) for a in attrs)
                    + '<BR ALIGN="LEFT"/></TD></TR>')
    if methods[:6]:
        rows.append('<HR/><TR><TD ALIGN="LEFT" BORDER="0">' + '<BR ALIGN="LEFT"/>'.join(html.escape(m) for m in methods[:6])
                    + ('<BR ALIGN="LEFT"/>...' if len(methods) > 6 else "") + '<BR ALIGN="LEFT"/></TD></TR>')
    return '<<TABLE BORDER="1" CELLBORDER="0" CELLSPACING="0" CELLPADDING="4" BGCOLOR="%s">%s</TABLE>>' % (BOX, "".join(rows))


def class_diagram():
    from medcenter import models as m
    names = ["User", "Receptionist", "FinanceUser", "SystemAdministrator", "Specialist", "Dentist", "Podiatrist",
             "OtherSpecialist", "Patient", "Specialty", "Case", "TreatmentPlan", "ClinicalRecord", "Attachment",
             "Appointment", "Budget", "FinancialTransaction", "SpecialistPayment", "PaymentRule", "PercentageRule",
             "FixedFeeRule", "AuditLog", "RecordLock"]
    g = ['digraph G {', 'rankdir=TB; nodesep=0.45; ranksep=0.7; splines=polyline; bgcolor="white"; pad=0.3;',
         'node [shape=plain, fontname="DejaVu Sans", fontsize=10]; edge [fontname="DejaVu Sans", fontsize=9, color="%s", fontcolor="%s"];' % (LINE, LINE)]
    for n in names:
        g.append(f'{n} [label={class_label(getattr(m, n))}];')
    inh = [("Receptionist", "User"), ("FinanceUser", "User"), ("SystemAdministrator", "User"), ("Specialist", "User"),
           ("Dentist", "Specialist"), ("Podiatrist", "Specialist"), ("OtherSpecialist", "Specialist"),
           ("PercentageRule", "PaymentRule"), ("FixedFeeRule", "PaymentRule")]
    for a, b in inh:
        g.append(f'{a} -> {b} [arrowhead=onormal, arrowsize=1.2];')
    comp = [("Case", "TreatmentPlan", "1", "0..1", ""), ("Case", "ClinicalRecord", "1", "0..*", ""),
            ("Case", "Attachment", "1", "0..*", ""), ("Case", "FinancialTransaction", "1", "0..*", "")]
    for a, b, ma, mb, lab in comp:
        g.append(f'{a} -> {b} [arrowtail=diamond, dir=back, taillabel="{ma}", headlabel="{mb}", label="{lab}", labeldistance=1.6];')
    assoc = [("Patient", "Case", "1", "0..*", "has"), ("Specialist", "Case", "1", "0..*", "treats"),
             ("Specialty", "Specialist", "1", "0..*", "department of"), ("Specialty", "Case", "1", "0..*", ""),
             ("Patient", "Appointment", "1", "0..*", "books"), ("Specialist", "Appointment", "1", "0..*", "attends"),
             ("Patient", "Budget", "1", "0..1", ""), ("Case", "SpecialistPayment", "1", "0..1", "earns"),
             ("Specialist", "PaymentRule", "0..*", "0..1", "paid by"), ("Patient", "RecordLock", "1", "0..1", "locked by"),
             ("User", "RecordLock", "1", "0..*", "holds"), ("User", "AuditLog", "1", "0..*", "writes")]
    for a, b, ma, mb, lab in assoc:
        g.append(f'{a} -> {b} [arrowhead=vee, taillabel="{ma}", headlabel="{mb}", label="{lab}", labeldistance=1.6];')
    g.append("}")
    render("\n".join(g), OUT / "class_diagram.png")


# ------------------------------------------------------------------ ERD (Graphviz, from schema.sql)
def erd():
    con = sqlite3.connect(":memory:")
    from medcenter import db
    con.executescript(db.SCHEMA)
    tables = [r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name")]
    skip = {"counters", "settings", "sqlite_sequence"}
    g = ['digraph ERD {', 'rankdir=LR; nodesep=0.4; ranksep=1.2; splines=true; pad=0.3; bgcolor="white";',
         f'node [shape=plain, fontname="DejaVu Sans", fontsize=10]; edge [color="{LINE}", arrowhead=crow, arrowtail=tee, dir=both, fontsize=8, fontname="DejaVu Sans"];']
    for t in tables:
        if t in skip:
            continue
        fks = {r[3] for r in con.execute(f"PRAGMA foreign_key_list({t})")}
        rows = ""
        for _, col, typ, notnull, _, pk in con.execute(f"PRAGMA table_info({t})"):
            tag = "PK" if pk else ("FK" if col in fks else "")
            bold = "<B>%s</B>" % col if pk else col
            rows += f'<TR><TD ALIGN="LEFT" PORT="{col}">{tag}</TD><TD ALIGN="LEFT">{bold}</TD><TD ALIGN="LEFT">{typ.lower()}</TD></TR>'
        g.append(f'{t} [label=<<TABLE BORDER="1" CELLBORDER="0" CELLSPACING="0" CELLPADDING="3" BGCOLOR="{BOX}">'
                 f'<TR><TD COLSPAN="3" BGCOLOR="#9DB4D0"><B>{t}</B></TD></TR>{rows}</TABLE>>];')
    for t in tables:
        if t in skip:
            continue
        for r in con.execute(f"PRAGMA foreign_key_list({t})"):
            if r[2] in skip:
                continue
            g.append(f'{r[2]} -> {t} [taillabel="1", headlabel="*", labeldistance=2];')
    g.append("}")
    render("\n".join(g), OUT / "erd.png")


def render(dot_source: str, target: Path):
    subprocess.run(["dot", "-Tpng", "-Gdpi=130", "-o", str(target)], input=dot_source.encode(), check=True)


# ------------------------------------------------------------------ sequence diagram (matplotlib)
def sequence_diagram():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import Rectangle, FancyBboxPatch, Ellipse

    W, H = 17, 25
    fig, ax = plt.subplots(figsize=(W, H))
    ax.set_xlim(0, W); ax.set_ylim(H, 0); ax.axis("off")
    X = {"user": 2.4, "gui": 6.8, "svc": 11.2, "db": 15.0}
    top, bottom = 2.6, H - 0.6
    ax.text(W / 2, 0.45, "Medical Center Management System - Application Flow Sequence Diagram", ha="center",
            fontsize=17, fontweight="bold", color=LINE)

    def head(key, label, color=BOX, w=3.2, h=1.1):
        ax.add_patch(FancyBboxPatch((X[key] - w / 2, top - h), w, h, boxstyle="round,pad=0.02", fc=color, ec=LINE, lw=1.6))
        ax.text(X[key], top - h / 2, label, ha="center", va="center", fontsize=11, fontweight="bold", color=LINE)
    head("user", "Staff user\n(Receptionist, Specialist,\nFinance, SysAdmin)", h=1.4)
    head("gui", "Tkinter GUI\n(LoginFrame, MainFrame,\nPatientWindow)", h=1.4)
    head("svc", "Models\n(permissions, record lock,\nvalidation, audit)", GREEN, h=1.4)
    # database cylinder (y grows downwards on screen)
    cx, cw = X["db"], 2.4
    yt, yb = top - 1.05, top - 0.25            # y of top and bottom ellipse centres
    ax.add_patch(Rectangle((cx - cw / 2, yt), cw, yb - yt, fc=BOX, ec="none", zorder=1))
    ax.add_patch(Ellipse((cx, yb), cw, 0.4, fc=BOX, ec=LINE, lw=1.6, zorder=1))
    ax.add_patch(Rectangle((cx - cw / 2 + 0.01, yt), cw - 0.02, yb - yt, fc=BOX, ec="none", zorder=2))
    ax.plot([cx - cw / 2] * 2, [yt, yb], color=LINE, lw=1.6, zorder=3); ax.plot([cx + cw / 2] * 2, [yt, yb], color=LINE, lw=1.6, zorder=3)
    ax.add_patch(Ellipse((cx, yt), cw, 0.4, fc=BOX, ec=LINE, lw=1.6, zorder=3))
    ax.text(cx, (yt + yb) / 2 + 0.12, "SQLite\nmedcenter.db", ha="center", va="center", fontsize=10.5, fontweight="bold", color=LINE, zorder=4)

    n = [0]
    y = [top + 0.9]

    def msg(a, b, text, tag="", dashed=False, dy=0.85):
        n[0] += 1
        yy = y[0]
        x1, x2 = X[a], X[b]
        if a == b:   # self call
            ax.annotate("", xy=(x1 + 0.02, yy + 0.38), xytext=(x1 + 0.02, yy), arrowprops=dict(arrowstyle="->", color=LINE, lw=1.4, connectionstyle="arc3,rad=-1.6"))
            ax.text(x1 + 0.7, yy + 0.19, f"{n[0]}. {text}", fontsize=9.5, va="center", color=LINE)
            y[0] += dy
            return
        ax.annotate("", xy=(x2, yy), xytext=(x1, yy), arrowprops=dict(arrowstyle="->", color=LINE, lw=1.4, ls="--" if dashed else "-"))
        mid = (x1 + x2) / 2
        ax.text(mid, yy - 0.12, f"{n[0]}. {text}", ha="center", va="bottom", fontsize=9.5, color=LINE,
                bbox=dict(fc="white", ec="none", pad=1.2, alpha=0.9), zorder=5)
        if tag:
            ax.text(mid, yy + 0.09, tag, ha="center", va="top", fontsize=8.5, color="#B03A2E", style="italic")
        y[0] += dy

    def frame(y0, y1, label, x0=0.35, x1=W - 0.35, color="#8895A7"):
        ax.add_patch(Rectangle((x0, y0), x1 - x0, y1 - y0, fc="none", ec=color, lw=1.4, zorder=0))
        ax.add_patch(Rectangle((x0, y0), 2.7, 0.42, fc="#EEF2F7", ec=color, lw=1.4))
        ax.text(x0 + 0.1, y0 + 0.21, label, va="center", fontsize=9.5, fontweight="bold", color=LINE)

    def divider(label):
        yy = y[0] - 0.35
        ax.plot([0.35, W - 0.35], [yy, yy], ls=(0, (6, 3)), color="#8895A7", lw=1.2)
        ax.text(0.5, yy + 0.18, label, va="top", fontsize=9.5, fontweight="bold", color=LINE, bbox=dict(fc="white", ec="none", pad=1.5), zorder=5)
        y[0] += 0.25

    # ---- 1. login
    s = y[0] - 0.35
    msg("user", "gui", "Enter e-mail and password", "[All roles]")
    msg("gui", "svc", "auth.login(email, password)")
    msg("svc", "db", "SELECT user by e-mail")
    msg("db", "svc", "user row", dashed=True)
    a0 = y[0] - 0.5
    y[0] += 0.25
    msg("svc", "db", "INSERT audit_log (LOGIN)")
    msg("svc", "gui", "return role-specific User object", dashed=True)
    msg("gui", "user", "show only the tabs the role may use", dashed=True)
    divider("[ wrong password or disabled account ]")
    msg("svc", "db", "no match: refuse login")
    msg("gui", "user", "error: wrong e-mail or password", dashed=True)
    frame(a0, y[0] - 0.3, "alt  [ valid credentials ]")
    y[0] += 0.3
    # ---- 2. registration
    msg("user", "gui", "Fill in the patient registration form", "[Receptionist]")
    msg("gui", "svc", "Patient.register(user, data)")
    msg("svc", "db", "validate; INSERT patient (PAT-xxxx) + audit")
    msg("svc", "gui", "return the new Patient", dashed=True)
    # ---- 3. appointment
    msg("user", "gui", "Book appointment", "[Receptionist]")
    msg("gui", "svc", "Appointment.create(...)")
    msg("svc", "db", "check overlap for the specialist")
    a1 = y[0] - 0.55
    y[0] += 0.25
    msg("svc", "db", "INSERT appointment + reminder + audit")
    msg("svc", "gui", "confirmation", dashed=True)
    divider("[ time slot already taken ]")
    msg("svc", "gui", "BusinessRuleError: slot taken", dashed=True)
    frame(a1, y[0] - 0.3, "alt  [ no scheduling conflict ]")
    y[0] += 0.3
    # ---- 4. record lock + clinical record
    msg("user", "gui", "Open patient, press \"Start editing\"", "[Specialist]")
    msg("gui", "svc", "RecordLock.acquire(patient)")
    msg("svc", "db", "INSERT record_locks (1 row per patient)")
    a2 = y[0] - 0.55
    y[0] += 0.25
    msg("svc", "gui", "lock granted (expires in 15 min)", dashed=True)
    msg("user", "gui", "Fill in specialty form, save")
    msg("gui", "svc", "ClinicalRecord.add(case, form data)")
    msg("svc", "db", "BEGIN; lock.require(user); INSERT + audit")
    divider("[ locked by another user, or lock expired ]")
    msg("svc", "gui", "locked by X: read-only, wait or ask", dashed=True)
    frame(a2, y[0] - 0.3, "alt  [ lock granted ]")
    y[0] += 0.3
    msg("gui", "svc", "release: stop, close window, logout")
    msg("svc", "db", "DELETE record_locks row")
    # ---- 5. finance
    msg("user", "gui", "Audit costs, invoice, record payment", "[Finance]")
    msg("gui", "svc", "case.audit / record(INVOICE, PAYMENT)")
    msg("svc", "db", "budget / outstanding check; INSERT transaction")
    msg("svc", "gui", "updated case and patient financial summary", dashed=True)
    msg("user", "gui", "Calculate and approve specialist payment", "[Finance]")
    msg("gui", "svc", "SpecialistPayment.calculate(case)")
    msg("svc", "db", "case COMPLETED + audit APPROVED; INSERT payment")
    msg("svc", "gui", "payment PENDING -> APPROVED -> PAID", dashed=True)
    end = y[0] + 0.3
    for key in X:
        ax.plot([X[key]] * 2, [top, end], ls=(0, (5, 4)), color="#7A8798", lw=1.2, zorder=0)
    ax.set_ylim(end + 0.3, 0)
    fig.savefig(OUT / "sequence_diagram.png", dpi=110, bbox_inches="tight", facecolor="white")
    plt.close(fig)


# ------------------------------------------------------------------ use-case diagram (matplotlib)
def use_case_diagram():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import Ellipse, Rectangle, Circle

    W, H = 30, 28
    fig, ax = plt.subplots(figsize=(W * 0.6, H * 0.6))
    ax.set_xlim(0, W); ax.set_ylim(H, 0); ax.set_aspect("equal"); ax.axis("off")
    ax.text(W / 2, 0.5, "Medical Center Management System - Use Case Diagram", ha="center", fontsize=17, fontweight="bold", color=LINE)
    ax.add_patch(Rectangle((7.0, 4.6), 16.0, 22.4, fc="#FAFBFD", ec=LINE, lw=1.8))
    ax.text(15, 5.2, "Medical Center Management System", ha="center", fontsize=12, fontweight="bold", color=LINE)

    uc = {}

    def usecase(key, label, x, y, w=4.6, h=1.0):
        ax.add_patch(Ellipse((x, y), w, h, fc=BOX, ec=LINE, lw=1.3, zorder=3))
        ax.text(x, y, label, ha="center", va="center", fontsize=8.6, color=LINE, zorder=4, linespacing=1.15)
        uc[key] = (x, y, w / 2, h / 2)

    def actor(key, label, x, y, label_side=None):
        ax.add_patch(Circle((x, y - 0.55), 0.22, fc="white", ec=LINE, lw=1.5, zorder=3))
        ax.plot([x, x], [y - 0.33, y + 0.15], color=LINE, lw=1.5)
        ax.plot([x - 0.35, x + 0.35], [y - 0.15, y - 0.15], color=LINE, lw=1.5)
        ax.plot([x, x - 0.3], [y + 0.15, y + 0.6], color=LINE, lw=1.5); ax.plot([x, x + 0.3], [y + 0.15, y + 0.6], color=LINE, lw=1.5)
        if label_side:
            ax.text(x + label_side, y, label, ha="left", va="center", fontsize=10.5, fontweight="bold", color=LINE)
        else:
            ax.text(x, y + 0.95, label, ha="center", va="top", fontsize=10.5, fontweight="bold", color=LINE)
        uc[key] = (x, y, 0.4, 0.6)

    def edge(p, q):
        (px, py, pa, pb), (qx, qy, qa, qb) = uc[p], uc[q]
        def clip(cx, cy, a, b, tx, ty):
            dx, dy = tx - cx, ty - cy
            k = ((dx / a) ** 2 + (dy / b) ** 2) ** 0.5 or 1
            return cx + dx / k, cy + dy / k
        return clip(px, py, pa, pb, qx, qy), clip(qx, qy, qa, qb, px, py)

    def link(a, b):
        (x1, y1), (x2, y2) = edge(a, b)
        ax.plot([x1, x2], [y1, y2], color="#56657A", lw=0.9, zorder=2)

    def dashed(a, b, label, rad=0.0, lx=0.0):
        (x1, y1), (x2, y2) = edge(a, b)
        ax.annotate("", xy=(x2, y2), xytext=(x1, y1), arrowprops=dict(arrowstyle="->", ls="--", color=LINE, lw=1.2, connectionstyle=f"arc3,rad={rad}", shrinkA=0, shrinkB=0), zorder=2)
        ax.text((x1 + x2) / 2 + lx, (y1 + y2) / 2, label, fontsize=8, style="italic", color=LINE, ha="center", va="center",
                bbox=dict(fc="white", ec="none", pad=0.6), zorder=5)

    def tri(x, y, direction):
        """hollow generalisation arrowhead at (x, y) pointing in `direction` ('right','left','up')."""
        d = 0.28
        pts = {"right": [(x, y), (x - d * 1.5, y - d), (x - d * 1.5, y + d)], "left": [(x, y), (x + d * 1.5, y - d), (x + d * 1.5, y + d)],
               "up": [(x, y), (x - d, y + d * 1.5), (x + d, y + d * 1.5)]}[direction]
        ax.add_patch(plt.Polygon(pts, fc="white", ec=LINE, lw=1.4, zorder=4))

    # ---- actors
    actor("staff", "Staff user (abstract)", 15, 2.3, label_side=0.7)
    actor("recep", "Receptionist /\nAdministrative staff", 3.4, 9.0)
    actor("spec", "Specialist\n(abstract)", 3.4, 18.0)
    actor("den", "Dentist", 1.6, 24.2); actor("pod", "Podiatrist", 3.4, 25.3); actor("oth", "Other\nSpecialist", 5.2, 24.2)
    actor("dhal", "Finance\nStaff", 26.6, 9.0)
    actor("adm", "System\nAdministrator", 26.6, 19.0)
    # generalisation: Staff user -> four roles (elbow connectors outside the system boundary)
    ax.plot([15, 15], [3.0, 3.6], color=LINE, lw=1.4); tri(15, 3.0, "up")
    ax.plot([0.9, 29.1], [3.6, 3.6], color=LINE, lw=1.4)
    for tx, ty, hx in ((0.9, 8.45, 3.1), (0.9, 17.45, 3.1), (29.1, 8.45, 26.9), (29.1, 18.45, 26.9)):
        ax.plot([tx, tx], [3.6, ty], color=LINE, lw=1.4)
        ax.plot([tx, hx - (0.3 if hx < tx else -0.3)], [ty, ty], color=LINE, lw=1.4)
        tri(hx, ty, "right" if hx > tx else "left")
    for sx in (1.6, 3.4, 5.2):                                         # Dentist / Podiatrist / Other -> Specialist
        ax.plot([sx, sx, 3.4], [23.0 if sx != 3.4 else 24.0, 20.2, 20.2], color=LINE, lw=1.4)
    tri(3.4, 19.65, "up"); ax.plot([3.4, 3.4], [19.65, 20.2], color=LINE, lw=1.4)

    A, B, C = 10.3, 15.4, 20.0
    # ---- left column: receptionist then specialist
    rows = [("reg", "Register / update patient"), ("search", "Search patients, view overview"),
            ("book", "Book, reschedule or\ncancel appointment"), ("rem", "Set reminders\n(mock notification)"),
            ("appr", "Approve treatment plan"), ("budget", "Set up and approve budget"),
            ("dir", "Manage departments and\nspecialty forms")]
    for i, (k, t) in enumerate(rows):
        usecase(k, t, A, 6.4 + 1.2 * i)
    rows = [("view", "View patients and\nclinical records"), ("open", "Open case (own specialty)"),
            ("plan", "Create / edit treatment plan"), ("rec", "Fill specialty clinical record"),
            ("att", "Upload images, attachments"), ("astat", "Update appointment status"),
            ("cost", "Record actual cost"), ("done", "Complete case")]
    for i, (k, t) in enumerate(rows):
        usecase(k, t, A, 16.6 + 1.2 * i)
    # ---- centre column: included / extending
    usecase("conf", "Check scheduling\nconflicts", B, 8.8, w=3.2)
    usecase("lock", "Acquire record lock", B, 15.4, w=3.2)
    usecase("lim", "Warn when over\nbudget or estimate", B, 22.6, w=3.2)
    # ---- right column: finance then admin
    rows = [("audit", "Audit case costs"), ("inv", "Issue invoice,\nrecord patient payment"),
            ("calc", "Calculate specialist\npayment"), ("pay", "Approve and pay specialist"),
            ("rule", "Manage payment rules"), ("frep", "Generate financial\nreports (CSV)"),
            ("alog", "View audit log")]
    for i, (k, t) in enumerate(rows):
        usecase(k, t, C, 6.4 + 1.3 * i, w=4.8)
    rows = [("users", "Manage users and roles"), ("cfg", "Configure settings\n(lock timeout, reminders)"),
            ("force", "Force-release record lock"), ("bak", "Back up data")]
    for i, (k, t) in enumerate(rows):
        usecase(k, t, C, 17.6 + 1.3 * i, w=4.8)
    usecase("login", "Log in / log out,\nchange own password", B, 6.6, w=3.6, h=1.1)

    for k in ("reg", "search", "book", "rem", "appr", "budget", "dir"):
        link("recep", k)
    for k in ("view", "open", "plan", "rec", "att", "astat", "cost", "done"):
        link("spec", k)
    for k in ("audit", "inv", "calc", "pay", "rule", "frep", "alog"):
        link("dhal", k)
    for k in ("users", "cfg", "force", "bak", "alog"):
        link("adm", k)
    link("staff", "login")
    link("staff", "login")
    dashed("reg", "lock", "", -0.0)
    dashed("plan", "lock", "", 0.0); dashed("rec", "lock", "", 0.0); dashed("att", "lock", "", 0.0)
    ax.text(13.5, 11.2, "«include»", fontsize=8, style="italic", color=LINE, ha="center", bbox=dict(fc="white", ec="none", pad=0.6), zorder=5)
    ax.text(13.1, 17.4, "«include»", fontsize=8, style="italic", color=LINE, ha="center", bbox=dict(fc="white", ec="none", pad=0.6), zorder=5)
    dashed("book", "conf", "«include»")
    dashed("cost", "lim", "«include»")
    # database cylinder at the bottom right of the boundary
    cx, cw = 20.0, 3.0
    ax.add_patch(Rectangle((cx - cw / 2, 25.0), cw, 1.0, fc=BOX, ec="none", zorder=2)); ax.add_patch(Ellipse((cx, 26.0), cw, 0.5, fc=BOX, ec=LINE, lw=1.4, zorder=2))
    ax.plot([cx - cw / 2] * 2, [25.0, 26.0], color=LINE, lw=1.4, zorder=3); ax.plot([cx + cw / 2] * 2, [25.0, 26.0], color=LINE, lw=1.4, zorder=3)
    ax.add_patch(Ellipse((cx, 25.0), cw, 0.5, fc=BOX, ec=LINE, lw=1.4, zorder=3))
    ax.text(cx, 25.55, "SQLite\nmedcenter.db", ha="center", va="center", fontsize=8.5, fontweight="bold", color=LINE, zorder=4)
    fig.savefig(OUT / "use_case_diagram.png", dpi=100, bbox_inches="tight", facecolor="white")
    plt.close(fig)


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    which = sys.argv[1:] or ["class", "erd", "sequence", "usecase"]
    if "class" in which: class_diagram()
    if "erd" in which: erd()
    if "sequence" in which: sequence_diagram()
    if "usecase" in which: use_case_diagram()
    print("diagrams written to", OUT)
