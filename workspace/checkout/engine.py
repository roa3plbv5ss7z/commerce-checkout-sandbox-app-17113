"""Public checkout engine surface.

CheckoutEngine is constructed with a catalog dict and a virtual clock
start. Catalog validation, cart storage, promotion registration, the
quote orchestrator, reservations, refunds, payment callbacks, the
ledger, the event log, PostgreSQL persistence, the Redis read cache
and the HTTP transport are separate modules wired together here.

The four maintenance rounds in instruction.md define the behaviour
this surface must grow into: cart pricing with tax and shipping,
promotion stacking with stock reservations, split shipment with
partial refunds, then price protection with payment callbacks. All
money is integer cents.
"""

import copy

from checkout.cache_adapter import RedisCache
from checkout.cart_service import CartService
from checkout.catalog_models import Catalog
from checkout.checkout_orchestrator import CheckoutOrchestrator
from checkout.db_adapter import PostgresStore
from checkout.event_log import EventLog
from checkout.http_api import CheckoutApi
from checkout.http_server import build_handler, make_server
from checkout.infra_wiring import InfraMixin
from checkout.inventory_reservation import ReservationBook
from checkout.ledger_repo import LedgerRepo
from checkout.money_allocation import MoneyLedgerView, allocate, round_half_up
from checkout.payment_idempotency import CallbackRegistry
from checkout.pricing_promotions import PricingEngine, PromotionRegistry
from checkout.refund_engine import RefundEngine
from checkout.reporting import build_runtime_report, order_report, reservation_report
from checkout.shipping_policy import ParcelPlanner, ShippingPolicy
from checkout.tax_calculator import TaxCalculator


class CheckoutEngine(InfraMixin):
    def __init__(self, catalog, now=0):
        self.catalog_model = Catalog(catalog)
        self.catalog = self.catalog_model.snapshot()
        self.stock = self.catalog_model.stock_view()
        self.cart_service = CartService(self.catalog_model)
        self.registry = PromotionRegistry()
        self.pricing = PricingEngine(self.registry)
        self.tax_calculator = TaxCalculator()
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

    def runtime_probe(self):
        """Exercise every wired module once and report the summary."""
        lines = []
        for sku in self.catalog_model.skus()[:1]:
            product = self.catalog_model.get(sku)
            lines.append({
                "sku": sku, "qty": 1, "category": product.category,
                "tax_bps": product.tax_bps,
                "unit_price_cents": product.price_cents,
                "gross_cents": product.price_cents,
                "category_discount_cents": 0, "shared_discount_cents": 0,
                "discount_cents": 0, "net_cents": product.price_cents,
                "tax_cents": 0,
            })
        priced = self.pricing.explain(copy.deepcopy(lines))
        tax_total = self.tax_calculator.apply_to_lines(lines)
        return {
            "catalog_skus": len(self.catalog_model),
            "cart_snapshot": self.cart_service.snapshot("probe"),
            "pricing_total_cents": priced["summary"]["net_subtotal_cents"],
            "tax_cents": tax_total,
            "tax_by_category": self.tax_calculator.tax_by_category(lines),
            "shipping_tier": self.shipping_policy.tier_name(
                priced["summary"]["net_subtotal_cents"], len(lines)),
            "allocation": allocate(100, [1, 1, 1]),
            "rounded": round_half_up(105, 10),
            "money_view": MoneyLedgerView(self.ledger).total_by_kind(),
            "reservation_audit": self.reservation_book.audit(),
            "ledger_audit": self.ledger_repo.audit(),
            "event_sequence_ok": self.event_log.verify_sequence(),
            "orchestrator_revenue": self.orchestrator.revenue_summary(),
            "refund_shipping": self.refund_engine.allocate_shipping(0, lines),
            "callback_count": self.callback_registry.count(),
            "parcel_count": len(self.parcel_planner.parcels),
            "postgres_configured": PostgresStore.from_env().configured,
            "redis_configured": RedisCache.from_env().configured,
            "http_routes": len(CheckoutApi(self).routes),
            "http_handler": build_handler(self.api).__name__,
            "http_server_factory": make_server.__name__,
            "report": build_runtime_report(
                self.catalog, lines, self.ledger, self.get_events()),
            "reservation_report": reservation_report(self.reservations),
            "order_reporter": order_report.__name__,
            "health": self.health_status(),
        }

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
        return self.reservation_book.available(sku)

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
        if self.cache_store.configured:
            self.cache_store.update_catalog_entry(sku, self.catalog[sku])

    def claim_price_protection(self, order_id):
        raise NotImplementedError("round 4: price protection")

    def record_payment_callback(self, order_id, txn_id, amount_cents):
        raise NotImplementedError("round 4: payment callbacks")

    def get_events(self):
        events = []
        for event in self.event_log.all():
            entry = dict(event)
            entry.setdefault("ts", entry.get("at", 0))
            events.append(entry)
        return events
