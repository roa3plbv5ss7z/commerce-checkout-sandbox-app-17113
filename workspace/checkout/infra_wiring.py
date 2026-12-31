"""Shared infrastructure wiring for every engine implementation.

The reference engine, the alternate engine and the starting engine all
carry the same persistence and transport surface through this mixin:
PostgreSQL writes through pg8000 when PGHOST is set, Redis snapshot
writes through redis-py when REDIS_HOST is set, a CheckoutApi bound to
the engine itself, and a ThreadingHTTPServer factory that serves that
same engine over TCP. Keeping the wiring in one place means a business
logic rewrite cannot silently drop the live behaviour.
"""

import copy
import hashlib
import json

from checkout.cache_adapter import RedisCache
from checkout.db_adapter import PostgresStore
from checkout.http_api import CheckoutApi
from checkout.http_server import build_handler, make_server


class InfraMixin:
    def _init_infra(self):
        self.db_store = PostgresStore.from_env()
        self.cache_store = RedisCache.from_env()
        self.api = CheckoutApi(self)
        self._persisted_hashes = {}
        self._cached_hashes = {}

    def health_status(self):
        postgres = self.db_store.ping()
        cache = self.cache_store.ping()
        configured_ok = True
        if postgres["configured"] and not postgres["ok"]:
            configured_ok = False
        if cache["configured"] and not cache["ok"]:
            configured_ok = False
        if not configured_ok:
            raise RuntimeError("configured infrastructure is not healthy")
        return {
            "status": "ok",
            "now": getattr(self, "now", 0),
            "postgres": postgres,
            "redis": cache,
        }

    def sync_catalog_to_infra(self):
        catalog = copy.deepcopy(self.catalog)
        written = {"products": 0, "cached_skus": 0}
        if self.db_store.configured:
            self.db_store.ensure_schema()
            written["products"] = self.db_store.sync_catalog(catalog)
        if self.cache_store.configured:
            written["cached_skus"] = self.cache_store.put_catalog(catalog)
        return written

    def _order_for_persist(self, order_id):
        order = self.get_order(order_id)
        order.setdefault("order_id", order.get("id", order_id))
        order.setdefault("placed_at", order.get("created_at", self.now))
        order.setdefault("coupon_cents", 0)
        return order

    def _callback_rows(self, order_id):
        rows = []
        registry = getattr(self, "callback_registry", None)
        if registry is not None:
            for record in registry.confirmations:
                if record["order_id"] == order_id:
                    rows.append(dict(record))
            return rows
        for source_name in ("callbacks", "seen_txns"):
            source = getattr(self, source_name, None)
            if isinstance(source, dict):
                for txn_id, record in source.items():
                    if record.get("order_id") == order_id:
                        rows.append({
                            "txn_id": txn_id,
                            "order_id": order_id,
                            "amount_cents": record["amount_cents"],
                            "recorded_at": record.get("recorded_at", self.now),
                        })
        return rows

    def persist_order(self, order_id):
        order = self._order_for_persist(order_id)
        ledger = [dict(entry) for entry in getattr(self, "ledger", [])
                  if entry.get("order_id") == order_id]
        events = [dict(event) for event in self.get_events()
                  if event.get("order_id") == order_id]
        callbacks = self._callback_rows(order_id)
        fingerprint = hashlib.sha256(json.dumps(
            {"order": order, "ledger": ledger, "events": events,
             "callbacks": callbacks}, sort_keys=True).encode("utf-8")
        ).hexdigest()
        result = {"postgres": False, "redis": False}
        if self.db_store.configured:
            if self._persisted_hashes.get(order_id) != fingerprint:
                result["postgres"] = self.db_store.persist_order(
                    order, self.catalog, ledger=ledger, events=events,
                    callbacks=callbacks)
                self._persisted_hashes[order_id] = fingerprint
        if self.cache_store.configured:
            if self._cached_hashes.get(order_id) != fingerprint:
                self.cache_store.put_order(order)
                self._cached_hashes[order_id] = fingerprint
                result["redis"] = True
        return result

    def persist_reservation(self, record):
        if self.db_store.configured:
            return self.db_store.persist_reservation(record, self.catalog)
        return False

    def api_handle(self, method, path, body=None):
        return self.api.handle(method, path, body or {})

    def http_handler_class(self):
        return build_handler(self.api)

    def make_http_server(self, host="127.0.0.1", port=0):
        return make_server(host, port, lambda: self)

    def serve_http(self, host="0.0.0.0", port=8080):
        server = self.make_http_server(host, port)
        try:
            server.serve_forever()
        finally:
            server.server_close()
        return 0
