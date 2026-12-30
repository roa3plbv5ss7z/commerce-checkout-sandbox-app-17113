"""Catalog domain models for the checkout service.

The catalog is the single source of truth for live prices, categories, tax
rates and on-hand stock. Orders never read prices from here after placement;
they freeze their own snapshot, and this module only serves the live view
that quoting, price updates and price protection compare against.

Catalog entries arrive as plain dicts from seed fixtures or from the
database adapter. Validation happens once at load time so the pricing path
can trust integer cents, non-negative stock and basis point tax rates.
"""

import copy
from dataclasses import dataclass, field


def _require_int(name, value, minimum):
    if not isinstance(value, int) or isinstance(value, bool):
        raise ValueError("%s must be an integer" % name)
    if value < minimum:
        raise ValueError("%s must be at least %d" % (name, minimum))
    return value


@dataclass
class Product:
    sku: str
    price_cents: int
    category: str
    tax_bps: int
    stock: int
    currency: str = "USD"
    active: bool = True
    attributes: dict = field(default_factory=dict)

    def validate(self):
        if not self.sku or not isinstance(self.sku, str):
            raise ValueError("sku must be a non-empty string")
        _require_int("price_cents", self.price_cents, 0)
        _require_int("tax_bps", self.tax_bps, 0)
        _require_int("stock", self.stock, 0)
        if self.tax_bps > 10000:
            raise ValueError("tax_bps cannot exceed 10000")
        if not self.category:
            raise ValueError("category must be non-empty")
        if len(self.currency) != 3 or not self.currency.isalpha():
            raise ValueError("currency must be a three letter code")
        return self

    def as_dict(self):
        return {
            "price_cents": self.price_cents,
            "category": self.category,
            "tax_bps": self.tax_bps,
            "stock": self.stock,
            "currency": self.currency,
            "active": self.active,
        }

    @classmethod
    def from_dict(cls, sku, payload):
        known = {"price_cents", "category", "tax_bps", "stock",
                 "currency", "active"}
        extra = {key: value for key, value in payload.items()
                 if key not in known}
        product = cls(
            sku=sku,
            price_cents=payload["price_cents"],
            category=payload["category"],
            tax_bps=payload["tax_bps"],
            stock=payload["stock"],
            currency=payload.get("currency", "USD"),
            active=bool(payload.get("active", True)),
            attributes=copy.deepcopy(extra),
        )
        return product.validate()


class Catalog:
    """Live catalog with a category index and price change history."""

    def __init__(self, entries):
        self._products = {}
        self._by_category = {}
        self.price_history = []
        for sku, payload in entries.items():
            product = Product.from_dict(sku, payload)
            self._products[sku] = product
            self._by_category.setdefault(product.category, []).append(sku)
        for skus in self._by_category.values():
            skus.sort()

    def __contains__(self, sku):
        return sku in self._products

    def __len__(self):
        return len(self._products)

    def skus(self):
        return sorted(self._products)

    def categories(self):
        return sorted(self._by_category)

    def skus_in_category(self, category):
        return list(self._by_category.get(category, []))

    def get(self, sku):
        if sku not in self._products:
            raise KeyError("unknown sku: %s" % sku)
        return self._products[sku]

    def require_active(self, sku):
        product = self.get(sku)
        if not product.active:
            raise ValueError("sku is not active: %s" % sku)
        return product

    def price_cents(self, sku):
        return self.get(sku).price_cents

    def update_price(self, sku, price_cents, at=None):
        product = self.get(sku)
        _require_int("price_cents", price_cents, 0)
        previous = product.price_cents
        product.price_cents = price_cents
        self.price_history.append({
            "sku": sku,
            "previous_cents": previous,
            "price_cents": price_cents,
            "at": at,
        })
        return previous

    def set_stock(self, sku, stock):
        product = self.get(sku)
        _require_int("stock", stock, 0)
        product.stock = stock
        return stock

    def adjust_stock(self, sku, delta):
        product = self.get(sku)
        _require_int("delta", delta, -10 ** 9)
        new_stock = product.stock + delta
        if new_stock < 0:
            raise ValueError("stock cannot go negative for %s" % sku)
        product.stock = new_stock
        return new_stock

    def snapshot(self):
        return {sku: product.as_dict()
                for sku, product in self._products.items()}

    def stock_view(self):
        return {sku: product.stock for sku, product in self._products.items()}

    def category_summary(self):
        summary = {}
        for category, skus in self._by_category.items():
            summary[category] = {
                "sku_count": len(skus),
                "units_on_hand": sum(self._products[s].stock for s in skus),
                "min_price_cents": min(self._products[s].price_cents
                                       for s in skus),
                "max_price_cents": max(self._products[s].price_cents
                                       for s in skus),
            }
        return summary

    def currencies(self):
        return sorted({product.currency
                       for product in self._products.values()})

    def assert_single_currency(self):
        found = self.currencies()
        if len(found) > 1:
            raise ValueError("mixed currency catalog: %s" % ",".join(found))
        return found[0] if found else "USD"
