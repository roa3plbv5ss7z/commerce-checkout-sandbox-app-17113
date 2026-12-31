"""PostgreSQL persistence for the checkout service.

When PGHOST is present this module connects with the real pg8000 DB-API
driver and runs parameterized SQL in a transaction. The schema lives in
the single db/init/001_schema.sql file that the compose database service
applies on first boot, and ensure_schema can apply that same file from
the application side because every statement is idempotent.

Money and stock truth is written here. The cache module is a read cache
only and never replaces these rows.
"""

import contextlib
import json
import os
import pathlib

import pg8000.dbapi

TABLES = (
    "products", "price_history", "carts", "cart_items", "promotions",
    "reservations", "reservation_items", "orders", "order_lines",
    "parcels", "parcel_items", "ledger_entries", "payment_callbacks",
    "event_log",
)

UPSERT_PRODUCT_SQL = (
    "INSERT INTO products (sku, price_cents, category, tax_bps, stock, "
    "currency) VALUES (%s, %s, %s, %s, %s, %s) "
    "ON CONFLICT (sku) DO UPDATE SET price_cents = EXCLUDED.price_cents, "
    "category = EXCLUDED.category, tax_bps = EXCLUDED.tax_bps, "
    "stock = EXCLUDED.stock, currency = EXCLUDED.currency"
)
INSERT_PRODUCT_IF_ABSENT_SQL = (
    "INSERT INTO products (sku, price_cents, category, tax_bps, stock, "
    "currency) VALUES (%s, %s, %s, %s, %s, %s) "
    "ON CONFLICT (sku) DO NOTHING"
)
SELECT_PRODUCT_SQL = (
    "SELECT sku, price_cents, category, tax_bps, stock, currency "
    "FROM products WHERE sku = %s"
)
DECREMENT_STOCK_SQL = (
    "UPDATE products SET stock = stock - %s "
    "WHERE sku = %s AND stock >= %s RETURNING stock"
)
UPSERT_ORDER_SQL = (
    "INSERT INTO orders (order_id, cart_id, paid_cents, refunded_cents, "
    "protection_cents, status, callback_confirmed, promo_codes, "
    "coupon_cents, placed_at) VALUES (%s, %s, %s, %s, %s, %s, %s, "
    "%s::jsonb, %s, %s) ON CONFLICT (order_id) DO UPDATE SET "
    "cart_id = EXCLUDED.cart_id, paid_cents = EXCLUDED.paid_cents, "
    "refunded_cents = EXCLUDED.refunded_cents, "
    "protection_cents = EXCLUDED.protection_cents, "
    "status = EXCLUDED.status, "
    "callback_confirmed = EXCLUDED.callback_confirmed, "
    "promo_codes = EXCLUDED.promo_codes, "
    "coupon_cents = EXCLUDED.coupon_cents, placed_at = EXCLUDED.placed_at"
)
UPSERT_ORDER_LINE_SQL = (
    "INSERT INTO order_lines (order_id, sku, qty, unit_price_cents, "
    "category, tax_bps, gross_cents, discount_cents, net_cents, "
    "tax_cents, refundable_cents, refunded_qty, refunded_cents, "
    "protection_baseline_cents) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, "
    "%s, %s, %s, %s, %s, %s) ON CONFLICT (order_id, sku) DO UPDATE SET "
    "qty = EXCLUDED.qty, unit_price_cents = EXCLUDED.unit_price_cents, "
    "category = EXCLUDED.category, tax_bps = EXCLUDED.tax_bps, "
    "gross_cents = EXCLUDED.gross_cents, "
    "discount_cents = EXCLUDED.discount_cents, "
    "net_cents = EXCLUDED.net_cents, tax_cents = EXCLUDED.tax_cents, "
    "refundable_cents = EXCLUDED.refundable_cents, "
    "refunded_qty = EXCLUDED.refunded_qty, "
    "refunded_cents = EXCLUDED.refunded_cents, "
    "protection_baseline_cents = EXCLUDED.protection_baseline_cents"
)
INSERT_EVENT_SQL = (
    "INSERT INTO event_log (seq, at, kind, order_id, amount_cents, key) "
    "VALUES (%s, %s, %s, %s, %s, %s) ON CONFLICT (seq) DO UPDATE SET "
    "at = EXCLUDED.at, kind = EXCLUDED.kind, "
    "order_id = EXCLUDED.order_id, amount_cents = EXCLUDED.amount_cents, "
    "key = EXCLUDED.key"
)
LEDGER_KIND_MAP = {
    "payment_capture": "capture",
    "capture": "capture",
    "refund": "refund",
    "price_protection": "price_protection",
    "payment_callback_confirmation": "callback_confirmation",
    "callback_confirmation": "callback_confirmation",
}


def schema_sql_path():
    candidates = []
    configured = os.environ.get("DB_INIT_DIR")
    if configured:
        candidates.append(pathlib.Path(configured) / "001_schema.sql")
    here = pathlib.Path(__file__).resolve()
    candidates.append(here.parents[2] / "db" / "init" / "001_schema.sql")
    candidates.append(pathlib.Path("/app/db/init/001_schema.sql"))
    candidates.append(pathlib.Path.cwd() / "db" / "init" / "001_schema.sql")
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    return candidates[0]


def read_schema_sql():
    return schema_sql_path().read_text(encoding="utf-8")


def product_parameters(sku, payload):
    return (sku, int(payload["price_cents"]), payload["category"],
            int(payload["tax_bps"]), int(payload.get("stock", 0)),
            payload.get("currency", "USD"))


def order_parameters(order):
    return (
        order.get("order_id") or order["id"], order["cart_id"],
        int(order["paid_cents"]), int(order.get("refunded_cents", 0)),
        int(order.get("protection_cents", 0)), order["status"],
        bool(order.get("callback_confirmed", False)),
        json.dumps(list(order.get("promo_codes", ()))),
        int(order.get("coupon_cents", 0)),
        int(order.get("placed_at", order.get("created_at", 0))),
    )


def order_line_parameters(order_id, line):
    return (
        order_id, line["sku"], int(line["qty"]),
        int(line["unit_price_cents"]), line["category"],
        int(line["tax_bps"]), int(line["gross_cents"]),
        int(line.get("discount_cents", 0)), int(line["net_cents"]),
        int(line.get("tax_cents", 0)), int(line.get("refundable_cents", 0)),
        int(line.get("refunded_qty", 0)), int(line.get("refunded_cents", 0)),
        int(line.get("protection_baseline_cents", line["unit_price_cents"])),
    )


def event_parameters(event):
    return (int(event["seq"]), int(event.get("at", event.get("ts", 0))),
            event["kind"], event.get("order_id"),
            int(event.get("amount_cents", 0)), event.get("key"))


class PostgresStore:
    """Transactional pg8000 store used whenever PGHOST is configured."""

    def __init__(self, host=None, port=5432, database="checkout",
                 user="checkout", password=None):
        self.host = host
        self.port = int(port)
        self.database = database
        self.user = user
        self.password = password

    @classmethod
    def from_env(cls, environ=None):
        env = os.environ if environ is None else environ
        return cls(
            host=env.get("PGHOST") or None,
            port=int(env.get("PGPORT", "5432")),
            database=env.get("PGDATABASE") or env.get("POSTGRES_DB") or "checkout",
            user=env.get("PGUSER") or env.get("POSTGRES_USER") or "checkout",
            password=env.get("PGPASSWORD") or None,
        )

    @property
    def configured(self):
        return bool(self.host)

    def connect(self):
        if not self.configured:
            raise RuntimeError("PGHOST is not configured")
        return pg8000.dbapi.connect(
            host=self.host, port=self.port, database=self.database,
            user=self.user, password=self.password)

    @contextlib.contextmanager
    def _cursor(self, commit=False):
        connection = self.connect()
        try:
            cursor = connection.cursor()
            try:
                yield cursor
                if commit:
                    connection.commit()
            except Exception:
                if commit:
                    connection.rollback()
                raise
            finally:
                cursor.close()
        finally:
            connection.close()

    def ping(self):
        if not self.configured:
            return {"configured": False, "ok": False}
        with self._cursor() as cursor:
            cursor.execute("SELECT 1")
            row = cursor.fetchone()
        return {"configured": True, "ok": bool(row and row[0] == 1),
                "select_1": int(row[0]) if row else None}

    def ensure_schema(self):
        if not self.configured:
            return False
        statements = [part.strip() for part in read_schema_sql().split(";")
                      if part.strip()]
        connection = self.connect()
        try:
            cursor = connection.cursor()
            try:
                for statement in statements:
                    cursor.execute(statement)
                connection.commit()
            except Exception:
                connection.rollback()
                raise
            finally:
                cursor.close()
            return True
        finally:
            connection.close()

    def sync_catalog(self, catalog):
        if not self.configured:
            return 0
        connection = self.connect()
        try:
            cursor = connection.cursor()
            try:
                for sku in sorted(catalog):
                    cursor.execute(UPSERT_PRODUCT_SQL,
                                   product_parameters(sku, catalog[sku]))
                connection.commit()
            except Exception:
                connection.rollback()
                raise
            finally:
                cursor.close()
            return len(catalog)
        finally:
            connection.close()

    def persist_reservation(self, record, catalog):
        if not self.configured:
            return False
        connection = self.connect()
        try:
            cursor = connection.cursor()
            try:
                for sku in record["items"]:
                    if sku in catalog:
                        cursor.execute(UPSERT_PRODUCT_SQL,
                                       product_parameters(sku, catalog[sku]))
                cursor.execute(
                    "INSERT INTO reservations (reservation_id, cart_id, "
                    "status, created_at, expires_at) VALUES (%s, %s, %s, "
                    "%s, %s) ON CONFLICT (reservation_id) DO UPDATE SET "
                    "cart_id = EXCLUDED.cart_id, status = EXCLUDED.status, "
                    "created_at = EXCLUDED.created_at, "
                    "expires_at = EXCLUDED.expires_at",
                    (record["reservation_id"], record["cart_id"],
                     record["status"], int(record["created_at"]),
                     int(record["expires_at"])))
                cursor.execute(
                    "DELETE FROM reservation_items WHERE reservation_id = %s",
                    (record["reservation_id"],))
                for sku, qty in record["items"].items():
                    cursor.execute(
                        "INSERT INTO reservation_items (reservation_id, "
                        "sku, qty) VALUES (%s, %s, %s) ON CONFLICT "
                        "(reservation_id, sku) DO UPDATE SET qty = EXCLUDED.qty",
                        (record["reservation_id"], sku, int(qty)))
                connection.commit()
            except Exception:
                connection.rollback()
                raise
            finally:
                cursor.close()
            return True
        finally:
            connection.close()

    def persist_order(self, order, catalog, ledger=(), events=(), callbacks=()):
        if not self.configured:
            return False
        order_id = order.get("order_id") or order["id"]
        placed_at = int(order.get("placed_at", order.get("created_at", 0)))
        connection = self.connect()
        try:
            cursor = connection.cursor()
            try:
                for line in order["lines"]:
                    sku = line["sku"]
                    payload = catalog.get(sku) or {
                        "price_cents": line["unit_price_cents"],
                        "category": line["category"],
                        "tax_bps": line["tax_bps"], "stock": 0,
                    }
                    statement = (UPSERT_PRODUCT_SQL if sku in catalog
                                 else INSERT_PRODUCT_IF_ABSENT_SQL)
                    cursor.execute(statement,
                                   product_parameters(sku, payload))
                cursor.execute(UPSERT_ORDER_SQL, order_parameters(order))
                cursor.execute(
                    "DELETE FROM order_lines WHERE order_id = %s", (order_id,))
                cursor.execute(
                    "DELETE FROM parcels WHERE order_id = %s", (order_id,))
                for line in order["lines"]:
                    cursor.execute(UPSERT_ORDER_LINE_SQL,
                                   order_line_parameters(order_id, line))
                refunded_by_parcel = order.get("refunded_by_parcel", {})
                for parcel_id, items in order.get("parcels", {}).items():
                    cursor.execute(
                        "INSERT INTO parcels (parcel_id, order_id, shipped_at) "
                        "VALUES (%s, %s, %s) ON CONFLICT (parcel_id) "
                        "DO UPDATE SET order_id = EXCLUDED.order_id",
                        (parcel_id, order_id, placed_at))
                    for sku, qty in items.items():
                        refunded = refunded_by_parcel.get(parcel_id, {}).get(sku, 0)
                        cursor.execute(
                            "INSERT INTO parcel_items (parcel_id, sku, qty, "
                            "refunded_qty) VALUES (%s, %s, %s, %s) "
                            "ON CONFLICT (parcel_id, sku) DO UPDATE SET "
                            "qty = EXCLUDED.qty, "
                            "refunded_qty = EXCLUDED.refunded_qty",
                            (parcel_id, sku, int(qty), int(refunded)))
                cursor.execute("DELETE FROM ledger_entries WHERE order_id = %s",
                               (order_id,))
                for entry in ledger:
                    kind = LEDGER_KIND_MAP.get(entry["kind"])
                    if kind is None:
                        continue
                    cursor.execute(
                        "INSERT INTO ledger_entries (order_id, kind, "
                        "amount_cents, idempotency_key, recorded_at) "
                        "VALUES (%s, %s, %s, %s, %s)",
                        (order_id, kind, int(entry["amount_cents"]),
                         entry.get("key"),
                         int(entry.get("recorded_at", placed_at))))
                for event in events:
                    cursor.execute(INSERT_EVENT_SQL, event_parameters(event))
                for callback in callbacks:
                    cursor.execute(
                        "INSERT INTO payment_callbacks (txn_id, order_id, "
                        "amount_cents, recorded_at) VALUES (%s, %s, %s, %s) "
                        "ON CONFLICT (txn_id) DO NOTHING",
                        (callback["txn_id"], order_id,
                         int(callback["amount_cents"]),
                         int(callback.get("recorded_at", placed_at))))
                connection.commit()
            except Exception:
                connection.rollback()
                raise
            finally:
                cursor.close()
            return True
        finally:
            connection.close()

    def fetch_order_row(self, order_id):
        if not self.configured:
            return None
        connection = self.connect()
        try:
            cursor = connection.cursor()
            try:
                cursor.execute(
                    "SELECT order_id, cart_id, paid_cents, refunded_cents, "
                    "protection_cents, status, callback_confirmed "
                    "FROM orders WHERE order_id = %s", (order_id,))
                row = cursor.fetchone()
            finally:
                cursor.close()
            if row is None:
                return None
            keys = ("order_id", "cart_id", "paid_cents", "refunded_cents",
                    "protection_cents", "status", "callback_confirmed")
            return dict(zip(keys, row))
        finally:
            connection.close()
