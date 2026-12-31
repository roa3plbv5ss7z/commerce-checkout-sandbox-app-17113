"""Integer cent helpers for the checkout service.

Amounts are integer cents throughout. Division helpers truncate
toward zero and proportional splits floor each share, so callers
that need exact reconciliation have to account for the remainder
themselves.
"""


def divide_truncating(numerator, denominator):
    if denominator <= 0:
        raise ValueError("denominator must be positive")
    if numerator >= 0:
        return numerator // denominator
    return -((-numerator) // denominator)


def allocate(total_cents, weights):
    """Split total_cents across weights in proportion, flooring shares."""
    if not weights:
        return []
    if total_cents <= 0:
        return [0] * len(weights)
    cleaned = [max(int(weight), 0) for weight in weights]
    weight_sum = sum(cleaned)
    if weight_sum <= 0:
        cleaned = [1] * len(weights)
        weight_sum = len(weights)
    return [total_cents * weight // weight_sum for weight in cleaned]


class MoneyLedgerView:
    """Read-only totals over a list of ledger entries."""

    def __init__(self, entries):
        self.entries = list(entries)

    def total_by_kind(self):
        totals = {}
        for entry in self.entries:
            kind = entry.get("kind", "unknown")
            totals[kind] = totals.get(kind, 0) + int(entry.get("amount_cents", 0))
        return totals
