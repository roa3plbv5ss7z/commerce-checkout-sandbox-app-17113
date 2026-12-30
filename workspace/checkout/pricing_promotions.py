"""Promotion registry and stacking order for cart pricing.

Stacking order is fixed and observable: category percent promotions first,
applied per matching line to the running line net and rounded half up per
line, then threshold fixed amounts in the order given, then the coupon.
Shared discounts (threshold and coupon) are allocated across lines in
proportion to the line net after category discounts.

Starting tree defect, kept visible for the maintenance rounds: the
threshold test below reads the gross subtotal, while the specification
tests the threshold against the subtotal after category discounts and
earlier threshold cuts. Quotes that mix a category promotion with a
threshold promotion therefore grant the threshold cut too early.
"""

from checkout.money_allocation import allocate, round_half_up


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
        category_discount = self._apply_category(lines, promo_codes)
        after_category = subtotal - category_discount
        threshold_discount = self._apply_threshold(
            lines, promo_codes, subtotal, after_category)
        coupon_discount = min(max(int(coupon_cents), 0),
                              after_category - threshold_discount)
        shared = threshold_discount + coupon_discount
        self._allocate_shared(lines, shared)
        return {
            "subtotal_cents": subtotal,
            "category_discount_cents": category_discount,
            "threshold_discount_cents": threshold_discount,
            "coupon_discount_cents": coupon_discount,
            "discount_cents": category_discount + shared,
            "net_subtotal_cents": after_category - shared,
        }

    def _apply_category(self, lines, promo_codes):
        total = 0
        for code in promo_codes:
            promo = self.registry.get(code)
            if promo["kind"] != "category_percent":
                continue
            for line in lines:
                if line["category"] != promo["category"]:
                    continue
                remaining = line["gross_cents"] - line["category_discount_cents"]
                cut = round_half_up(remaining * promo["bps"], 10000)
                line["category_discount_cents"] += cut
                total += cut
        for line in lines:
            line["net_cents"] = (line["gross_cents"]
                                 - line["category_discount_cents"])
        return total

    def _apply_threshold(self, lines, promo_codes, subtotal, after_category):
        threshold_discount = 0
        for code in promo_codes:
            promo = self.registry.get(code)
            if promo["kind"] != "threshold_fixed":
                continue
            if subtotal - threshold_discount >= promo["threshold_cents"]:
                room = after_category - threshold_discount
                threshold_discount += min(promo["off_cents"], max(room, 0))
        return threshold_discount

    def _allocate_shared(self, lines, shared):
        weights = [line["net_cents"] for line in lines]
        shares = allocate(shared, weights)
        for line, share in zip(lines, shares):
            line["shared_discount_cents"] = share
            line["discount_cents"] = (line["category_discount_cents"] + share)
            line["net_cents"] -= share

    def explain(self, lines, promo_codes=(), coupon_cents=0):
        priced = [dict(line) for line in lines]
        summary = self.price(priced, promo_codes, coupon_cents)
        return {"summary": summary, "lines": priced}
