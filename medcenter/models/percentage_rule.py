from .payment_rule import PaymentRule


class PercentageRule(PaymentRule):
    """A percentage of the approved case revenue."""

    def calculate(self, basis, procedures):
        return round(basis * self.value / 100, 2)

    def describe(self):
        return f"{self.value:g}% of approved case cost"
