"""Integer cent money helpers shared by pricing, refunds and shipping.

All amounts in the service are integer cents. The two operations that keep
ledgers exact are half-up rounding of a rational amount and proportional
allocation of a shared amount across lines. Allocation uses the largest
remainder method so the allocated cents always sum to the shared total,
with ties broken by line order to stay deterministic across runs.
"""

from fractions import Fraction


def round_half_up(numerator, denominator):
    if denominator <= 0:
        raise ValueError("denominator must be positive")
    if numerator >= 0:
        return (2 * numerator + denominator) // (2 * denominator)
    return -round_half_up(-numerator, denominator)


def percent_of(amount_cents, bps):
    return round_half_up(amount_cents * bps, 10000)


def allocate(total_cents, weights):
    """Split total_cents across weights, largest remainder, order stable."""
    if not weights:
        return []
    if total_cents <= 0:
        return [0] * len(weights)
    cleaned = [max(int(weight), 0) for weight in weights]
    weight_sum = sum(cleaned)
    if weight_sum <= 0:
        cleaned = [1] * len(weights)
        weight_sum = len(weights)
    shares = []
    remainders = []
    for index, weight in enumerate(cleaned):
        exact = total_cents * weight
        shares.append(exact // weight_sum)
        remainders.append((exact % weight_sum, -index))
    leftover = total_cents - sum(shares)
    ranking = sorted(range(len(cleaned)),
                     key=lambda i: remainders[i], reverse=True)
    for index in ranking[:leftover]:
        shares[index] += 1
    return shares


def allocate_capped(total_cents, weights, caps):
    """Allocate while respecting a per-line cap, redistributing overflow."""
    if len(weights) != len(caps):
        raise ValueError("weights and caps must align")
    result = [0] * len(weights)
    remaining = min(total_cents, sum(caps))
    open_indexes = [i for i in range(len(weights)) if caps[i] > 0]
    while remaining > 0 and open_indexes:
        shares = allocate(remaining, [weights[i] for i in open_indexes])
        progressed = False
        next_open = []
        for position, index in enumerate(open_indexes):
            room = caps[index] - result[index]
            grant = min(shares[position], room)
            if grant > 0:
                result[index] += grant
                remaining -= grant
                progressed = True
            if result[index] < caps[index]:
                next_open.append(index)
        open_indexes = next_open
        if not progressed:
            break
    return result


def cumulative_share(total_cents, done_units, total_units):
    """Amount owed after done_units of total_units, cumulative rounded."""
    if total_units <= 0:
        raise ValueError("total_units must be positive")
    if done_units < 0 or done_units > total_units:
        raise ValueError("done_units out of range")
    return round_half_up(total_cents * done_units, total_units)


def convert_cents(amount_cents, rate_numerator, rate_denominator):
    """Convert an amount between currencies at a rational rate, half up."""
    if rate_denominator <= 0 or rate_numerator < 0:
        raise ValueError("rate must be a non-negative rational")
    exact = Fraction(amount_cents * rate_numerator, rate_denominator)
    return round_half_up(exact.numerator, exact.denominator)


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

    def net_captured_cents(self):
        totals = self.total_by_kind()
        captured = totals.get("capture", 0)
        returned = totals.get("refund", 0) + totals.get("price_protection", 0)
        return captured - returned

    def entries_for_order(self, order_id):
        return [entry for entry in self.entries
                if entry.get("order_id") == order_id]

    def assert_balanced(self, order_id, paid_cents):
        rows = self.entries_for_order(order_id)
        captured = sum(row["amount_cents"] for row in rows
                       if row.get("kind") == "capture")
        if captured != paid_cents:
            raise ValueError(
                "capture total %d does not match paid %d for %s"
                % (captured, paid_cents, order_id))
        return True
