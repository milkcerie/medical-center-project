from .payment_rule import PaymentRule


class FixedFeeRule(PaymentRule):
    """A fixed fee for every procedure of the case."""

    def calculate(self, basis, procedures):
        return round(self.value * procedures, 2)

    def describe(self):
        return f"{self.value:g} per procedure"
