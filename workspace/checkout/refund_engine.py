"""Refund and price-drop arithmetic over placed order lines.

Line values combine the frozen line net and tax with a share of
the shipping charge. Amounts here are plain per-unit arithmetic;
the exact reconciliation contract is maintenance work described
in the task brief.
"""

from checkout.money_allocation import allocate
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

    def protection_amount(self, order, current_prices):
        total = 0
        for line in order["lines"]:
            current = current_prices[line["sku"]]
            baseline = line.get("protection_baseline_cents",
                                line["unit_price_cents"])
            drop = baseline - current
            if drop > 0:
                total += drop * line["qty"]
        return total

    def allocate_shipping(self, shipping_cents, lines):
        return allocate(shipping_cents,
                        [line["net_cents"] for line in lines])
