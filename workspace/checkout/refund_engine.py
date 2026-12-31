"""Refund and price-drop arithmetic over placed order lines."""

from checkout.shipping_policy import ShippingPolicy


class RefundEngine:
    def __init__(self, shipping_policy=None):
        self.shipping_policy = shipping_policy or ShippingPolicy()

    def refundable_lines(self, order):
        raise NotImplementedError("not implemented")

    def refund_amount(self, line, qty):
        raise NotImplementedError("not implemented")

    def protection_amount(self, order, current_prices):
        raise NotImplementedError("not implemented")

    def allocate_shipping(self, shipping_cents, lines):
        raise NotImplementedError("not implemented")
