"""Checkout orchestration: quote assembly and order snapshot freezing.

The orchestrator is where the rounds couple. A quote flows through cart
lines, promotion stacking, tax and shipping in that order, and placing an
order freezes the quoted lines, totals and promotion codes into a
snapshot that refunds and price protection later read instead of the live
catalog. Stock is decremented once, and a reservation consumed by its own
order is not released back by the clock.

Starting tree state: this module assembles quotes from the service
modules, but the engine still runs its legacy gross-only quote path and
does not place orders through here, so the assembled path and the public
path disagree. Wiring the engine through the orchestrator, with the
module defects fixed, is the maintenance work.
"""

import copy

from checkout.pricing_promotions import PricingEngine
from checkout.shipping_policy import ShippingPolicy
from checkout.tax_calculator import TaxCalculator


class CheckoutOrchestrator:
    def __init__(self, catalog, carts, registry, reservations, ledger,
                 events):
        self.catalog = catalog
        self.carts = carts
        self.registry = registry
        self.reservations = reservations
        self.ledger = ledger
        self.events = events
        self.pricing = PricingEngine(registry)
        self.tax = TaxCalculator()
        self.shipping = ShippingPolicy()
        self.orders = {}
        self._order_sequence = 0

    def quote(self, cart_id, promo_codes=(), coupon_cents=0):
        lines = self.carts.gross_lines(cart_id)
        summary = self.pricing.price(lines, promo_codes, coupon_cents)
        tax_cents = self.tax.apply_to_lines(lines)
        shipping_cents = self.shipping.fee_cents(
            summary["net_subtotal_cents"], len(lines))
        result = {"cart_id": cart_id, "lines": lines,
                  "tax_cents": tax_cents, "shipping_cents": shipping_cents}
        result.update(summary)
        result["total_cents"] = (summary["net_subtotal_cents"] + tax_cents
                                 + shipping_cents)
        return result

    def check_stock(self, quantities, held=None):
        held = held or {}
        for sku, qty in quantities.items():
            if qty > self.reservations.available(sku) + held.get(sku, 0):
                raise ValueError("insufficient stock for %s" % sku)
        return True

    def freeze_snapshot(self, quote, promo_codes, coupon_cents, at):
        self._order_sequence += 1
        order_id = "order-%d" % self._order_sequence
        order = {
            "order_id": order_id,
            "cart_id": quote["cart_id"],
            "lines": copy.deepcopy(quote["lines"]),
            "subtotal_cents": quote["subtotal_cents"],
            "discount_cents": quote["discount_cents"],
            "net_subtotal_cents": quote["net_subtotal_cents"],
            "tax_cents": quote["tax_cents"],
            "shipping_cents": quote["shipping_cents"],
            "total_cents": quote["total_cents"],
            "paid_cents": quote["total_cents"],
            "refunded_cents": 0,
            "protection_cents": 0,
            "promo_codes": list(promo_codes),
            "coupon_cents": int(coupon_cents),
            "status": "placed",
            "shipped": {},
            "parcels": {},
            "callback_confirmed": False,
            "placed_at": int(at),
        }
        self.orders[order_id] = order
        return order

    def get_order(self, order_id):
        if order_id not in self.orders:
            raise KeyError("unknown order: %s" % order_id)
        return copy.deepcopy(self.orders[order_id])

    def order_ids(self):
        return sorted(self.orders)

    def revenue_summary(self):
        placed = [order for order in self.orders.values()]
        return {
            "orders": len(placed),
            "paid_cents": sum(order["paid_cents"] for order in placed),
            "refunded_cents": sum(order["refunded_cents"]
                                  for order in placed),
            "protection_cents": sum(order["protection_cents"]
                                    for order in placed),
        }
