from abc import ABC, abstractmethod

from .. import db
from ..exceptions import ValidationError
from .audit_log import AuditLog
from .base import Entity


class PaymentRule(Entity, ABC):
    """Abstract rule that turns an approved case into a specialist payment."""
    TABLE, KEY = "payment_rules", "rule_id"
    FIELDS = ("rule_id", "name", "kind", "value")

    @abstractmethod
    def calculate(self, basis, procedures):
        """Amount owed for a case with this approved cost basis and number of procedures."""

    @abstractmethod
    def describe(self):
        """Short text for the payment record."""

    @classmethod
    def load(cls, rule_id):
        from .fixed_fee_rule import FixedFeeRule
        from .percentage_rule import PercentageRule
        row = db.one("SELECT * FROM payment_rules WHERE rule_id = ?", (rule_id,))
        if row is None:
            raise ValidationError("Payment rule not found.")
        return {"PERCENTAGE": PercentageRule, "FIXED": FixedFeeRule}[row["kind"]](row)

    @classmethod
    def all(cls):
        return [cls.load(r["rule_id"]) for r in db.query("SELECT rule_id FROM payment_rules ORDER BY name")]

    @classmethod
    def create(cls, user, name, kind, value):
        user.require("specialist.pay")
        try:
            number = float(value)
        except ValueError:
            raise ValidationError("The value must be a number.") from None
        if number < 0 or (kind == "PERCENTAGE" and number > 100):
            raise ValidationError("A percentage must be between 0 and 100; a fee cannot be negative.")
        with db.transaction():
            cur = db.run("INSERT INTO payment_rules (name, kind, value) VALUES (?,?,?)", (name.strip(), kind, number))
            AuditLog.write(user, "PaymentRule", cur.lastrowid, "CREATE", new=f"{name} {kind} {number}")
        return cls.load(cur.lastrowid)

    @classmethod
    def assign(cls, user, specialist_id, rule_id):
        user.require("specialist.pay")
        cls.load(rule_id)
        with db.transaction():
            db.run("UPDATE users SET payment_rule_id = ? WHERE user_id = ? AND specialty_id IS NOT NULL", (rule_id, specialist_id))
            AuditLog.write(user, "User", specialist_id, "ASSIGN PAYMENT RULE", new=rule_id)
