"""Live PostgreSQL, Redis and HTTP integration checks.

These run only when REQUIRE_LIVE_INFRA=1 or PGHOST is present, which
is the compose verify service. They use the native pg8000 and redis
clients plus urllib.request directly, independent of the application
adapters, so a paper component cannot pass them.
"""

import json
import os
import unittest
import urllib.request
import uuid


LIVE = os.environ.get("REQUIRE_LIVE_INFRA") == "1" or bool(
    os.environ.get("PGHOST"))


def _http(method, path, body=None):
    base = os.environ.get("API_BASE_URL", "http://api:8080").rstrip("/")
    data = None
    headers = {"Content-Type": "application/json"}
    if body is not None:
        data = json.dumps(body).encode("utf-8")
    request = urllib.request.Request(
        base + path, data=data, headers=headers, method=method)
    with urllib.request.urlopen(request, timeout=10) as response:
        return response.status, json.loads(response.read().decode("utf-8"))


@unittest.skipUnless(LIVE, "live infrastructure not configured")
class LiveIntegration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import pg8000.dbapi
        import redis

        cls.pg8000 = pg8000.dbapi
        cls.redis_module = redis
        cls.suffix = uuid.uuid4().hex[:12]
        cls.cart_id = "live-cart-" + cls.suffix
        cls.txn_id = "live-txn-" + cls.suffix

    def _pg(self):
        return self.pg8000.connect(
            host=os.environ["PGHOST"],
            port=int(os.environ.get("PGPORT", "5432")),
            database=os.environ.get("PGDATABASE", "checkout"),
            user=os.environ.get("PGUSER", "checkout"),
            password=os.environ.get("PGPASSWORD") or None)

    def _redis(self):
        return self.redis_module.Redis(
            host=os.environ["REDIS_HOST"],
            port=int(os.environ.get("REDIS_PORT", "6379")),
            decode_responses=True, socket_connect_timeout=5)

    def test_health_measures_postgres_and_redis(self):
        status, payload = _http("GET", "/health")
        self.assertEqual(status, 200)
        self.assertEqual(payload["status"], "ok")
        self.assertTrue(payload["postgres"]["configured"])
        self.assertEqual(payload["postgres"]["select_1"], 1)
        self.assertTrue(payload["redis"]["configured"])
        self.assertTrue(payload["redis"]["ok"])

    def test_order_round_trip_lands_in_postgres_redis_and_http(self):
        cache = self._redis()
        try:
            self.assertTrue(cache.ping())
            before = int(cache.info("stats")["total_commands_processed"])
        finally:
            cache.close()

        status, catalog = _http("GET", "/catalog")
        self.assertEqual(status, 200)
        products = catalog["products"]
        sku = next(name for name in sorted(products)
                   if products[name]["stock"] >= 2)
        status, _added = _http("POST", "/carts/items", {
            "cart_id": self.cart_id, "sku": sku, "qty": 2})
        self.assertEqual(status, 200)
        status, quote = _http("POST", "/quotes", {"cart_id": self.cart_id})
        self.assertEqual(status, 200)
        self.assertGreater(quote["total_cents"], 0)
        status, placed = _http("POST", "/orders", {"cart_id": self.cart_id})
        self.assertEqual(status, 200)
        order_id = placed["order_id"]
        status, order = _http(
            "GET", "/orders/detail?order_id=" + order_id)
        self.assertEqual(status, 200)
        self.assertEqual(order["paid_cents"], quote["total_cents"])
        status, shipped = _http("POST", "/orders/ship", {
            "order_id": order_id, "items": {sku: 1}})
        self.assertEqual(status, 200)
        self.assertTrue(shipped["parcel_id"])
        status, callback = _http("POST", "/webhooks/payment-callback", {
            "order_id": order_id, "txn_id": self.txn_id,
            "amount_cents": order["paid_cents"]})
        self.assertEqual(status, 200)
        self.assertFalse(callback["duplicate"])
        status, replay = _http("POST", "/webhooks/payment-callback", {
            "order_id": order_id, "txn_id": self.txn_id,
            "amount_cents": order["paid_cents"]})
        self.assertEqual(status, 200)
        self.assertTrue(replay["duplicate"])
        self.assertEqual(replay["credited_cents"], 0)

        connection = self._pg()
        try:
            cursor = connection.cursor()
            try:
                cursor.execute("SELECT 1")
                self.assertEqual(cursor.fetchone()[0], 1)
                cursor.execute(
                    "SELECT table_name FROM information_schema.tables "
                    "WHERE table_schema = 'public'")
                tables = {row[0] for row in cursor.fetchall()}
                for expected in ("products", "orders", "order_lines",
                                 "parcels", "parcel_items",
                                 "ledger_entries", "payment_callbacks",
                                 "event_log", "reservations"):
                    self.assertIn(expected, tables)
                cursor.execute(
                    "SELECT paid_cents, status, callback_confirmed "
                    "FROM orders WHERE order_id = %s", (order_id,))
                row = cursor.fetchone()
                self.assertIsNotNone(row)
                self.assertEqual(row[0], order["paid_cents"])
                self.assertEqual(row[1], "partially_shipped")
                self.assertTrue(row[2])
                cursor.execute(
                    "SELECT COUNT(*), COALESCE(SUM(qty), 0), "
                    "COALESCE(SUM(refundable_cents), 0) FROM order_lines "
                    "WHERE order_id = %s", (order_id,))
                line_count, line_qty, refundable = cursor.fetchone()
                self.assertGreaterEqual(line_count, 1)
                self.assertEqual(line_qty, 2)
                self.assertEqual(refundable, order["paid_cents"])
                cursor.execute(
                    "SELECT COUNT(*) FROM ledger_entries "
                    "WHERE order_id = %s AND kind = 'capture'", (order_id,))
                self.assertEqual(cursor.fetchone()[0], 1)
                cursor.execute(
                    "SELECT COUNT(*) FROM payment_callbacks "
                    "WHERE txn_id = %s", (self.txn_id,))
                self.assertEqual(cursor.fetchone()[0], 1)
                cursor.execute(
                    "SELECT COUNT(*) FROM products WHERE sku = %s", (sku,))
                self.assertEqual(cursor.fetchone()[0], 1)
            finally:
                cursor.close()
        finally:
            connection.close()

        cache = self._redis()
        try:
            key = "checkout:order:" + order_id
            raw = cache.get(key)
            self.assertIsNotNone(raw)
            cached = json.loads(raw)
            self.assertEqual(cached["paid_cents"], order["paid_cents"])
            ttl = cache.ttl(key)
            self.assertGreater(ttl, 0)
            self.assertTrue(cache.sismember("checkout:orders", order_id))
            self.assertTrue(cache.sismember("checkout:catalog:skus", sku))
            after = int(cache.info("stats")["total_commands_processed"])
            self.assertGreater(after, before)
        finally:
            cache.close()


if __name__ == "__main__":
    unittest.main()
