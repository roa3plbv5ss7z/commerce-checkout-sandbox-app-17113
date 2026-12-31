"""Per-line tax calculation for quoted carts."""

from checkout.money_allocation import divide_truncating


class TaxCalculator:
    def line_tax_cents(self, net_cents, tax_bps):
        if net_cents < 0:
            raise ValueError("net_cents cannot be negative")
        if tax_bps < 0 or tax_bps > 10000:
            raise ValueError("tax_bps out of range")
        return divide_truncating(net_cents * tax_bps, 10000)

    def apply_to_lines(self, lines):
        total = 0
        for line in lines:
            line["tax_cents"] = self.line_tax_cents(
                line["net_cents"], line["tax_bps"])
            total += line["tax_cents"]
        return total

    def tax_by_category(self, lines):
        grouped = {}
        for line in lines:
            bucket = grouped.setdefault(line["category"], {
                "net_cents": 0, "tax_cents": 0, "lines": 0})
            bucket["net_cents"] += line["net_cents"]
            bucket["tax_cents"] += line["tax_cents"]
            bucket["lines"] += 1
        return grouped
