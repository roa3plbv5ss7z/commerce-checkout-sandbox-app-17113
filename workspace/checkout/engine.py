"""Baseline checkout workspace handed to the candidate.

The service modules around this engine are real: catalog models, cart
service, promotion pricing, tax, shipping, reservations, refunds, ledger,
events, database adapter and the HTTP surface. This engine is the legacy
entry point that has not caught up with them. It validates carts through
the catalog and cart service, but its quote path still totals the gross
amount only, and reservation, order placement, shipment, refund, price
protection and payment callbacks are the four maintenance rounds in
instruction.md, intentionally unimplemented in this starting point.

That split is the starting defect. The orchestrator can assemble a full
quote from the modules, yet the public path bypasses it, and several
modules carry their own seeded coupling defects (threshold tested on the
gross subtotal, reservation expiry strict at the boundary, per-unit
refund flooring, callback replay reporting a second credit). Fixing the
public behaviour means wiring this engine through the modules and
correcting those defects without breaking earlier rounds.
"""

import copy

from checkout.cart_service import CartService
from checkout.catalog_models import Catalog
from checkout.checkout_orchestrator import CheckoutOrchestrator
from checkout.event_log import EventLog
from checkout.inventory_reservation import ReservationBook
from checkout.ledger_repo import LedgerRepo
from checkout.pricing_promotions import PromotionRegistry


class CheckoutEngine:
    def __init__(self, catalog, now=0):
        self.catalog_model = Catalog(catalog)
        self.catalog = self.catalog_model.snapshot()
        self.stock = self.catalog_model.stock_view()
        self.cart_service = CartService(self.catalog_model)
        self.registry = PromotionRegistry()
        self.reservation_book = ReservationBook(self.stock)
        self.ledger_repo = LedgerRepo()
        self.event_log = EventLog()
        self.orchestrator = CheckoutOrchestrator(
            self.catalog_model, self.cart_service, self.registry,
            self.reservation_book, self.ledger_repo, self.event_log)
        self.carts = self.cart_service.carts
        self.promos = self.registry.promos
        self.orders = {}
        self.ledger = []
        self.events = []
        self.now = int(now)

    def add_to_cart(self, cart_id, sku, qty):
        return self.cart_service.add(cart_id, sku, qty)

    def quote(self, cart_id, promo_codes=(), coupon_cents=0):
        lines = self.cart_service.gross_lines(cart_id)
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

    def register_promo(self, code, kind, category=None, bps=0,
                       threshold_cents=0, off_cents=0):
        self.registry.register(code, kind, category=category, bps=bps,
                               threshold_cents=threshold_cents,
                               off_cents=off_cents)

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

    def place_order(self, cart_id, promo_codes=(), coupon_cents=0,
                    reservation_id=None):
        raise NotImplementedError("round 2: order placement with snapshot")

    def get_order(self, order_id):
        return copy.deepcopy(self.orders[order_id])

    def ship(self, order_id, items):
        raise NotImplementedError("round 3: split shipment")

    def refund(self, order_id, sku, qty, parcel_id=None):
        raise NotImplementedError("round 3: partial refunds")

    def update_price(self, sku, price_cents):
        self.catalog_model.update_price(sku, price_cents, at=self.now)
        self.catalog = self.catalog_model.snapshot()

    def claim_price_protection(self, order_id):
        raise NotImplementedError("round 4: price protection")

    def record_payment_callback(self, order_id, txn_id, amount_cents):
        raise NotImplementedError("round 4: payment callbacks")

    def get_events(self):
        return copy.deepcopy(self.events)
