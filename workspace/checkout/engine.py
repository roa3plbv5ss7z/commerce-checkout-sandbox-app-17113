"""Public checkout engine surface."""

import copy

from checkout.cart_service import CartService
from checkout.catalog_models import Catalog
from checkout.checkout_orchestrator import CheckoutOrchestrator
from checkout.event_log import EventLog
from checkout.infra_wiring import InfraMixin
from checkout.inventory_reservation import ReservationBook
from checkout.ledger_repo import LedgerRepo
from checkout.payment_idempotency import CallbackRegistry
from checkout.pricing_promotions import PromotionRegistry
from checkout.refund_engine import RefundEngine
from checkout.reporting import (
    catalog_report, event_report, ledger_report, reservation_report)
from checkout.shipping_policy import ParcelPlanner, ShippingPolicy
from checkout.tax_calculator import TaxCalculator


class CheckoutEngine(InfraMixin):
    def __init__(self, catalog, now=0):
        self.catalog_model = Catalog(catalog)
        self.catalog = self.catalog_model.snapshot()
        self.stock = self.catalog_model.stock_view()
        self.cart_service = CartService(self.catalog_model)
        self.registry = PromotionRegistry()
        self.shipping_policy = ShippingPolicy()
        self.reservation_book = ReservationBook(self.stock)
        self.ledger_repo = LedgerRepo()
        self.event_log = EventLog()
        self.orchestrator = CheckoutOrchestrator(
            self.catalog_model, self.cart_service, self.registry,
            self.reservation_book, self.ledger_repo, self.event_log)
        self.refund_engine = RefundEngine(self.shipping_policy)
        self.callback_registry = CallbackRegistry()
        self.parcel_planner = ParcelPlanner()
        self.carts = self.cart_service.carts
        self.promos = self.registry.promos
        self.reservations = self.reservation_book.reservations
        self.orders = self.orchestrator.orders
        self.ledger = []
        self.events = self.event_log.events
        self.callbacks = {}
        self.now = int(now)
        self._init_infra()

    def report(self):
        return {
            "catalog": catalog_report(self.catalog),
            "ledger": ledger_report(self.ledger),
            "events": event_report(self.get_events()),
            "reservations": reservation_report(self.reservations),
            "revenue": self.orchestrator.revenue_summary(),
            "tax_by_category": TaxCalculator().tax_by_category([
                {"category": item["category"], "net_cents": 0,
                 "tax_cents": 0}
                for item in self.catalog.values()]),
        }

    def add_to_cart(self, cart_id, sku, qty):
        return self.cart_service.add(cart_id, sku, qty)

    def quote(self, cart_id, promo_codes=(), coupon_cents=0):
        return self.orchestrator.quote(
            cart_id, promo_codes=tuple(promo_codes),
            coupon_cents=coupon_cents)

    def register_promo(self, code, kind, category=None, bps=0,
                       threshold_cents=0, off_cents=0):
        self.registry.register(code, kind, category=category, bps=bps,
                               threshold_cents=threshold_cents,
                               off_cents=off_cents)

    def available(self, sku):
        if sku not in self.catalog:
            raise KeyError("unknown sku: %s" % sku)
        return self.reservation_book.available(sku)

    def reserve(self, cart_id, ttl_seconds):
        """Hold the cart quantities; return a reservation id."""
        raise NotImplementedError("not implemented")

    def release_reservation(self, reservation_id):
        """Release a held reservation early."""
        raise NotImplementedError("not implemented")

    def advance_time(self, seconds):
        self.now += int(seconds)
        return self.now

    def place_order(self, cart_id, promo_codes=(), coupon_cents=0,
                    reservation_id=None):
        """Place an order for a cart; return the order id."""
        raise NotImplementedError("not implemented")

    def get_order(self, order_id):
        return copy.deepcopy(self.orders[order_id])

    def ship(self, order_id, items):
        """Ship items as one parcel; return the parcel id."""
        raise NotImplementedError("not implemented")

    def refund(self, order_id, sku, qty, parcel_id=None):
        """Refund qty units of a line; return the refund dict."""
        raise NotImplementedError("not implemented")

    def update_price(self, sku, price_cents):
        self.catalog_model.update_price(sku, price_cents, at=self.now)
        self.catalog = self.catalog_model.snapshot()
        if self.cache_store.configured:
            self.cache_store.update_catalog_entry(sku, self.catalog[sku])

    def claim_price_protection(self, order_id):
        """Pay any price drop for an order; return cents paid."""
        raise NotImplementedError("not implemented")

    def record_payment_callback(self, order_id, txn_id, amount_cents):
        """Record a payment confirmation; return the result dict."""
        raise NotImplementedError("not implemented")

    def get_events(self):
        events = []
        for event in self.event_log.all():
            entry = dict(event)
            entry.setdefault("ts", entry.get("at", 0))
            events.append(entry)
        return events
