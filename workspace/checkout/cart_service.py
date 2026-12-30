"""Cart storage and line assembly.

Carts accumulate quantities per SKU in insertion order, which matters
because shared discount allocation breaks remainder ties by line order.
The service validates quantities and SKUs against the catalog, builds the
gross line view that pricing consumes, and supports merging a guest cart
into an account cart at sign-in without losing line order.
"""

import copy


class CartService:
    def __init__(self, catalog):
        self.catalog = catalog
        self.carts = {}
        self.cart_currency = {}

    def _require_qty(self, qty, allow_zero=False):
        if not isinstance(qty, int) or isinstance(qty, bool):
            raise ValueError("qty must be a positive integer")
        if qty < 0 or (qty == 0 and not allow_zero):
            raise ValueError("qty must be a positive integer")
        return qty

    def add(self, cart_id, sku, qty):
        self.catalog.require_active(sku)
        self._require_qty(qty)
        currency = self.catalog.get(sku).currency
        known = self.cart_currency.setdefault(cart_id, currency)
        if known != currency:
            raise ValueError("cart currency mismatch for %s" % cart_id)
        cart = self.carts.setdefault(cart_id, {})
        cart[sku] = cart.get(sku, 0) + qty
        return dict(cart)

    def set_quantity(self, cart_id, sku, qty):
        self.catalog.require_active(sku)
        self._require_qty(qty, allow_zero=True)
        cart = self.carts.setdefault(cart_id, {})
        if qty == 0:
            cart.pop(sku, None)
        else:
            cart[sku] = qty
        return dict(cart)

    def remove(self, cart_id, sku):
        cart = self.carts.get(cart_id, {})
        cart.pop(sku, None)
        return dict(cart)

    def clear(self, cart_id):
        self.carts[cart_id] = {}
        self.cart_currency.pop(cart_id, None)

    def quantities(self, cart_id):
        return dict(self.carts.get(cart_id, {}))

    def is_empty(self, cart_id):
        return not self.carts.get(cart_id)

    def unit_count(self, cart_id):
        return sum(self.carts.get(cart_id, {}).values())

    def merge(self, source_id, target_id):
        source = self.carts.get(source_id, {})
        for sku, qty in source.items():
            self.add(target_id, sku, qty)
        self.clear(source_id)
        return self.quantities(target_id)

    def gross_lines(self, cart_id):
        lines = []
        for sku, qty in self.carts.get(cart_id, {}).items():
            product = self.catalog.get(sku)
            gross = product.price_cents * qty
            lines.append({
                "sku": sku,
                "qty": qty,
                "category": product.category,
                "tax_bps": product.tax_bps,
                "unit_price_cents": product.price_cents,
                "gross_cents": gross,
                "category_discount_cents": 0,
                "shared_discount_cents": 0,
                "discount_cents": 0,
                "net_cents": gross,
                "tax_cents": 0,
            })
        return lines

    def subtotal_cents(self, cart_id):
        return sum(line["gross_cents"] for line in self.gross_lines(cart_id))

    def snapshot(self, cart_id):
        return {
            "cart_id": cart_id,
            "currency": self.cart_currency.get(cart_id, "USD"),
            "items": copy.deepcopy(self.carts.get(cart_id, {})),
            "unit_count": self.unit_count(cart_id),
        }

    def restore(self, snapshot):
        cart_id = snapshot["cart_id"]
        self.carts[cart_id] = {}
        for sku, qty in snapshot["items"].items():
            self.add(cart_id, sku, qty)
        return self.quantities(cart_id)

    def prune_unavailable(self, cart_id, available):
        removed = {}
        cart = self.carts.setdefault(cart_id, {})
        for sku in list(cart):
            allowed = max(available(sku), 0)
            if cart[sku] > allowed:
                removed[sku] = cart[sku] - allowed
                if allowed == 0:
                    del cart[sku]
                else:
                    cart[sku] = allowed
        return removed
