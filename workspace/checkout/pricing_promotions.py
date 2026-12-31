"""Promotion registry and cart discount arithmetic.

Registered promotions are stored by code. Pricing walks the codes
in the order given and discounts matching lines; the exact
stacking contract is maintenance work described in the task brief.
"""

from checkout.money_allocation import allocate, divide_truncating


class PromotionRegistry:
    def __init__(self):
        self.promos = {}

    def register(self, code, kind, category=None, bps=0,
                 threshold_cents=0, off_cents=0):
        if kind not in ("category_percent", "threshold_fixed"):
            raise ValueError("unknown promo kind: %s" % kind)
        if kind == "category_percent":
            if not category:
                raise ValueError("category_percent needs a category")
            if bps < 0 or bps > 10000:
                raise ValueError("bps out of range")
        if kind == "threshold_fixed":
            if threshold_cents < 0 or off_cents < 0:
                raise ValueError("threshold amounts cannot be negative")
        self.promos[code] = {
            "kind": kind,
            "category": category,
            "bps": int(bps),
            "threshold_cents": int(threshold_cents),
            "off_cents": int(off_cents),
        }
        return dict(self.promos[code])

    def get(self, code):
        if code not in self.promos:
            raise KeyError("unknown promo code: %s" % code)
        return self.promos[code]

    def codes(self):
        return sorted(self.promos)

    def snapshot(self):
        return {code: dict(promo) for code, promo in self.promos.items()}


class PricingEngine:
    def __init__(self, registry):
        self.registry = registry

    def price(self, lines, promo_codes=(), coupon_cents=0):
        subtotal = sum(line["gross_cents"] for line in lines)
        category_discount = 0
        threshold_discount = 0
        for code in promo_codes:
            promo = self.registry.get(code)
            if promo["kind"] == "category_percent":
                for line in lines:
                    if line["category"] != promo["category"]:
                        continue
                    cut = divide_truncating(
                        line["gross_cents"] * promo["bps"], 10000)
                    line["category_discount_cents"] += cut
                    category_discount += cut
            elif subtotal >= promo["threshold_cents"]:
                threshold_discount += promo["off_cents"]
        for line in lines:
            line["net_cents"] = (line["gross_cents"]
                                 - line["category_discount_cents"])
        coupon_discount = max(int(coupon_cents), 0)
        shared = threshold_discount + coupon_discount
        weights = [line["net_cents"] for line in lines]
        for line, share in zip(lines, allocate(shared, weights)):
            line["shared_discount_cents"] = share
            line["discount_cents"] = (
                line["category_discount_cents"] + share)
            line["net_cents"] -= share
        return {
            "subtotal_cents": subtotal,
            "category_discount_cents": category_discount,
            "threshold_discount_cents": threshold_discount,
            "coupon_discount_cents": coupon_discount,
            "discount_cents": category_discount + shared,
            "net_subtotal_cents": subtotal - category_discount - shared,
        }

    def explain(self, lines, promo_codes=(), coupon_cents=0):
        priced = [dict(line) for line in lines]
        summary = self.price(priced, promo_codes, coupon_cents)
        return {"summary": summary, "lines": priced}
