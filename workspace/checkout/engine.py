"""Baseline checkout workspace handed to the candidate.

Round 1 pricing is only sketched here: the cart totals its gross amount and
nothing else. Tax, shipping tiers, promotion stacking, reservations, split
shipment, partial refunds, price protection and payment callbacks are the
four maintenance rounds described in instruction.md and are intentionally
unimplemented in this starting point.
"""

import copy


class CheckoutEngine:
    def __init__(self, catalog, now=0):
        self.catalog = copy.deepcopy(catalog)
        self.stock = {sku: int(item["stock"]) for sku, item in catalog.items()}
        self.carts = {}
        self.promos = {}
        self.orders = {}
        self.ledger = []
        self.events = []
        self.now = int(now)

    def add_to_cart(self, cart_id, sku, qty):
        if sku not in self.catalog:
            raise KeyError("unknown sku: %s" % sku)
        if not isinstance(qty, int) or isinstance(qty, bool) or qty <= 0:
            raise ValueError("qty must be a positive integer")
        cart = self.carts.setdefault(cart_id, {})
        cart[sku] = cart.get(sku, 0) + qty
        return dict(cart)

    def quote(self, cart_id, promo_codes=(), coupon_cents=0):
        cart = self.carts.get(cart_id, {})
        lines = []
        subtotal = 0
        for sku, qty in cart.items():
            item = self.catalog[sku]
            gross = item["price_cents"] * qty
            subtotal += gross
            lines.append({
                "sku": sku,
                "qty": qty,
                "category": item["category"],
                "tax_bps": item["tax_bps"],
                "unit_price_cents": item["price_cents"],
                "gross_cents": gross,
                "category_discount_cents": 0,
                "shared_discount_cents": 0,
                "discount_cents": 0,
                "net_cents": gross,
                "tax_cents": 0,
            })
        return {
            "cart_id": cart_id,
            "subtotal_cents": subtotal,
            "category_discount_cents": 0,
            "threshold_discount_cents": 0,
            "coupon_discount_cents": 0,
            "discount_cents": 0,
            "net_subtotal_cents": subtotal,
            "tax_cents": 0,
            "shipping_cents": 0,
            "total_cents": subtotal,
            "lines": lines,
        }

    def register_promo(self, code, kind, category=None, bps=0,
                       threshold_cents=0, off_cents=0):
        self.promos[code] = {
            "kind": kind,
            "category": category,
            "bps": int(bps),
            "threshold_cents": int(threshold_cents),
            "off_cents": int(off_cents),
        }

    def available(self, sku):
        if sku not in self.catalog:
            raise KeyError("unknown sku: %s" % sku)
        return self.stock[sku]

    def reserve(self, cart_id, ttl_seconds):
        raise NotImplementedError("round 2: stock reservations")

    def release_reservation(self, reservation_id):
        raise NotImplementedError("round 2: stock reservations")

    def advance_time(self, seconds):
        self.now += int(seconds)
        return self.now

    def place_order(self, cart_id, promo_codes=(), coupon_cents=0, reservation_id=None):
        raise NotImplementedError("round 2: order placement with snapshot")

    def get_order(self, order_id):
        return copy.deepcopy(self.orders[order_id])

    def ship(self, order_id, items):
        raise NotImplementedError("round 3: split shipment")

    def refund(self, order_id, sku, qty, parcel_id=None):
        raise NotImplementedError("round 3: partial refunds")

    def update_price(self, sku, price_cents):
        if sku not in self.catalog:
            raise KeyError("unknown sku: %s" % sku)
        self.catalog[sku]["price_cents"] = int(price_cents)

    def claim_price_protection(self, order_id):
        raise NotImplementedError("round 4: price protection")

    def record_payment_callback(self, order_id, txn_id, amount_cents):
        raise NotImplementedError("round 4: payment callbacks")

    def get_events(self):
        return copy.deepcopy(self.events)
