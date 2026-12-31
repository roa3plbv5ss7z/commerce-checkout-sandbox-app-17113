"""Quote assembly and order record storage."""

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
        raise NotImplementedError("not implemented")

    def freeze_snapshot(self, quote, promo_codes, coupon_cents, at):
        raise NotImplementedError("not implemented")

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
