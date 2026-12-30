"""Per-line tax calculation on discounted line nets.

Tax is charged once per line on the discounted net at the line rate in
basis points, rounded half up to whole cents. The calculator also carries
the multi-currency reporting view: amounts stay in the order currency for
charging, and a reporting conversion is derived only for display, never
fed back into totals.

Known coupling risk in the starting tree: the legacy quote path in the
engine truncates tax instead of using this module, so quoted tax and the
tax recorded on placed orders can disagree by a cent per line.
"""

from checkout.money_allocation import convert_cents, round_half_up


class TaxCalculator:
    def __init__(self, reporting_rates=None):
        self.reporting_rates = dict(reporting_rates or {})

    def line_tax_cents(self, net_cents, tax_bps):
        if net_cents < 0:
            raise ValueError("net_cents cannot be negative")
        if tax_bps < 0 or tax_bps > 10000:
            raise ValueError("tax_bps out of range")
        return round_half_up(net_cents * tax_bps, 10000)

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

    def tax_by_rate(self, lines):
        grouped = {}
        for line in lines:
            bucket = grouped.setdefault(line["tax_bps"], {
                "net_cents": 0, "tax_cents": 0})
            bucket["net_cents"] += line["net_cents"]
            bucket["tax_cents"] += line["tax_cents"]
        return grouped

    def register_reporting_rate(self, currency, numerator, denominator):
        if denominator <= 0 or numerator < 0:
            raise ValueError("reporting rate must be a non-negative rational")
        self.reporting_rates[currency] = (numerator, denominator)

    def reporting_amount(self, amount_cents, currency):
        if currency not in self.reporting_rates:
            raise KeyError("no reporting rate for %s" % currency)
        numerator, denominator = self.reporting_rates[currency]
        return convert_cents(amount_cents, numerator, denominator)

    def effective_rate_bps(self, lines):
        net = sum(line["net_cents"] for line in lines)
        tax = sum(line["tax_cents"] for line in lines)
        if net <= 0:
            return 0
        return round_half_up(tax * 10000, net)

    def validate_lines(self, lines):
        problems = []
        for line in lines:
            expected = self.line_tax_cents(line["net_cents"], line["tax_bps"])
            if line.get("tax_cents") != expected:
                problems.append({
                    "sku": line.get("sku"),
                    "recorded_cents": line.get("tax_cents"),
                    "expected_cents": expected,
                })
        return problems
