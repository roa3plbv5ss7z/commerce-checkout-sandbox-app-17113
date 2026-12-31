"""Quote assembly and order record storage.

The orchestrator prices a cart from its gross lines and keeps the
order records the engine creates. Discount, tax and shipping
behaviour beyond the gross subtotal is maintenance work described
in the task brief.
"""

import copy


class CheckoutOrchestrator:
    def __init__(self, catalog, carts, registry, reservations, ledger,
                 events):
        self.catalog = catalog
        self.carts = carts
        self.registry = registry
        self.reservations = reservations
        self.ledger = ledger
        self.events = events
        self.orders = {}
        self._order_sequence = 0

    def quote(self, cart_id, promo_codes=(), coupon_cents=0):
        lines = self.carts.gross_lines(cart_id)
        subtotal = sum(line["gross_cents"] for line in lines)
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

    def check_stock(self, quantities, held=None):
        for sku, qty in quantities.items():
            if qty > self.reservations.available(sku):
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
