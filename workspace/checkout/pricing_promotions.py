"""Promotion registry and cart discount arithmetic."""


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
        raise NotImplementedError("not implemented")

    def explain(self, lines, promo_codes=(), coupon_cents=0):
        raise NotImplementedError("not implemented")
