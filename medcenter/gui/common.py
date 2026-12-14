"""Small helpers shared by all screens."""
import functools
import tkinter as tk
from tkinter import messagebox, ttk

from ..exceptions import AppError


def guarded(method):
    """Show business-rule errors (AppError) as a message instead of crashing the window."""
    @functools.wraps(method)
    def wrapper(*args, **kwargs):
        try:
            return method(*args, **kwargs)
        except AppError as error:
            messagebox.showwarning("Not possible", str(error))
    return wrapper


class Table(ttk.Frame):
    """A list with headings; the first value of every row is its id."""

    def __init__(self, parent, columns, height=10):
        super().__init__(parent)
        self.tree = ttk.Treeview(self, columns=[c[0] for c in columns], show="headings", height=height,
                                 selectmode="browse")
        for key, title, width in columns:
            self.tree.heading(key, text=title)
            self.tree.column(key, width=width)
        bar = ttk.Scrollbar(self, command=self.tree.yview)
        self.tree.configure(yscrollcommand=bar.set)
        self.tree.pack(side="left", fill="both", expand=True)
        bar.pack(side="right", fill="y")

    def fill(self, rows):
        self.tree.delete(*self.tree.get_children())
        for row in rows:
            self.tree.insert("", "end", iid=str(row[0]), values=tuple(row))

    def selected(self):
        chosen = self.tree.selection()
        if not chosen:
            raise AppError("Select a row in the list first.")
        return chosen[0]

    def on_select(self, callback):
        self.tree.bind("<<TreeviewSelect>>", lambda event: callback())


def buttons(parent, items):
    """A row of buttons: items = [(label, command), ...]."""
    row = ttk.Frame(parent)
    for label, command in items:
        ttk.Button(row, text=label, command=command).pack(side="left", padx=2, pady=2)
    row.pack(fill="x")
    return row


def set_text(widget, text):
    widget.configure(state="normal")
    widget.delete("1.0", "end")
    widget.insert("1.0", text)
    widget.configure(state="disabled")


def ask(parent, title, fields):
    """Modal form. fields = [(key, label, kind, options, default)], kind: text | multiline | choice | password.

    Returns {key: text} or None if cancelled."""
    dialog = tk.Toplevel(parent)
    dialog.title(title)
    dialog.transient(parent.winfo_toplevel())
    dialog.grab_set()
    widgets, outcome = {}, {"values": None}
    for row, (key, label, kind, options, default) in enumerate(fields):
        ttk.Label(dialog, text=label).grid(row=row, column=0, sticky="ne", padx=6, pady=3)
        if kind == "multiline":
            widget = tk.Text(dialog, width=42, height=5)
            widget.insert("1.0", default or "")
        elif kind == "choice":
            widget = ttk.Combobox(dialog, values=list(options or []), state="readonly", width=40)
            widget.set(default or "")
        else:
            widget = ttk.Entry(dialog, width=43, show="*" if kind == "password" else "")
            widget.insert(0, default or "")
        widget.grid(row=row, column=1, padx=6, pady=3)
        widgets[key] = (kind, widget)

    def confirm():
        outcome["values"] = {k: (w.get("1.0", "end") if kind == "multiline" else w.get()).strip()
                             for k, (kind, w) in widgets.items()}
        dialog.destroy()

    row = ttk.Frame(dialog)
    ttk.Button(row, text="OK", command=confirm).pack(side="left", padx=4)
    ttk.Button(row, text="Cancel", command=dialog.destroy).pack(side="left", padx=4)
    row.grid(row=len(fields), column=0, columnspan=2, pady=8)
    dialog.wait_window()
    return outcome["values"]
