"""Partial refunds and price protection against the frozen snapshot.

Each order line has a refundable amount: line net plus line tax plus its
share of shipping, allocated proportionally to line net with the largest
remainder rule, so line refundable amounts sum exactly to the paid total.
Refunding is cumulative-rounded: after k of n units the refunded total
for the line is the refundable amount times k over n, rounded half up,
so refunding every unit returns the refundable amount to the cent.

Starting tree defect, kept visible for the maintenance rounds: the
per-unit path below floors the unit value before multiplying, so a line
refunded unit by unit leaks cents against the snapshot. The cumulative
helper in money_allocation already implements the specified rule; this
module does not call it yet.
"""

from checkout.money_allocation import allocate, cumulative_share
from checkout.shipping_policy import ShippingPolicy


class RefundEngine:
    def __init__(self, shipping_policy=None):
        self.shipping_policy = shipping_policy or ShippingPolicy()

    def refundable_lines(self, order):
        lines = order["lines"]
        shares = self.shipping_policy.allocate_to_lines(
            order["shipping_cents"], lines)
        result = []
        for line, share in zip(lines, shares):
            entry = dict(line)
            entry["shipping_share_cents"] = share
            entry["refundable_cents"] = (line["net_cents"]
                                         + line["tax_cents"] + share)
            entry.setdefault("refunded_qty", 0)
            entry.setdefault("refunded_cents", 0)
            entry.setdefault("protection_baseline_cents",
                             line["unit_price_cents"])
            result.append(entry)
        return result

    def refund_amount(self, line, qty):
        if qty <= 0:
            raise ValueError("refund qty must be positive")
        if line["refunded_qty"] + qty > line["qty"]:
            raise ValueError("refunding more units than ordered")
        unit_value = line["refundable_cents"] // line["qty"]
        return unit_value * qty

    def cumulative_target(self, line, qty):
        return cumulative_share(line["refundable_cents"],
                                line["refunded_qty"] + qty, line["qty"])

    def parcel_bounded_qty(self, line, parcel_items, already_refunded):
        shipped = parcel_items.get(line["sku"], 0)
        return max(shipped - already_refunded, 0)

    def protection_amount(self, order, current_prices):
        total = 0
        for line in order["lines"]:
            current = current_prices[line["sku"]]
            baseline = line.get("protection_baseline_cents",
                                line["unit_price_cents"])
            drop = baseline - current
            if drop > 0:
                remaining_qty = line["qty"] - line.get("refunded_qty", 0)
                total += drop * remaining_qty
            line["protection_baseline_cents"] = min(baseline, current)
        return total

    def allocate_shipping(self, shipping_cents, lines):
        return allocate(shipping_cents,
                        [line["net_cents"] for line in lines])

    def validate_refundable(self, order):
        lines = self.refundable_lines(order)
        total = sum(line["refundable_cents"] for line in lines)
        return {
            "refundable_total_cents": total,
            "paid_cents": order["paid_cents"],
            "matches_paid": total == order["paid_cents"],
        }
