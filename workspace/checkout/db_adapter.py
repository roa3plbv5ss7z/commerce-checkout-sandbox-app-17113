"""Database adapter boundary for the compose Postgres service.

The offline path runs on in-memory repositories. In the compose
environment the same rows land in Postgres through the SQL migrations in
workspace/db/migrations, applied by the database init scripts on first
boot. This module owns the schema registry, the parameterized statements
and the row mapping, and deliberately imports no driver: the deployment
binds a pure standard library adapter or a permissively licensed driver
at the edge, so the license surface of this package stays empty.

Redis, when present in compose, is a cache for catalog reads only. It is
never a source of truth for stock, reservations or money, and every cache
entry carries the catalog version it was read at.
"""

import json
import pathlib

MIGRATIONS = (
    ("0001_catalog", "catalog products, stock and price history"),
    ("0002_carts_orders", "carts, orders, order lines and parcels"),
    ("0003_reservations_ledger", "reservations, ledger and callbacks"),
)

TABLES = (
    "products",
    "price_history",
    "carts",
    "cart_items",
    "promotions",
    "reservations",
    "reservation_items",
    "orders",
    "order_lines",
    "parcels",
    "parcel_items",
    "ledger_entries",
    "payment_callbacks",
    "event_log",
)

UPSERT_PRODUCT_SQL = (
    "INSERT INTO products (sku, price_cents, category, tax_bps, stock, "
    "currency) VALUES (%s, %s, %s, %s, %s, %s) "
    "ON CONFLICT (sku) DO UPDATE SET price_cents = EXCLUDED.price_cents, "
    "stock = EXCLUDED.stock"
)
SELECT_PRODUCT_SQL = (
    "SELECT sku, price_cents, category, tax_bps, stock, currency "
    "FROM products WHERE sku = %s"
)
DECREMENT_STOCK_SQL = (
    "UPDATE products SET stock = stock - %s "
    "WHERE sku = %s AND stock >= %s RETURNING stock"
)
INSERT_ORDER_SQL = (
    "INSERT INTO orders (order_id, cart_id, paid_cents, status, placed_at) "
    "VALUES (%s, %s, %s, %s, %s)"
)
INSERT_ORDER_LINE_SQL = (
    "INSERT INTO order_lines (order_id, sku, qty, unit_price_cents, "
    "net_cents, tax_cents, refundable_cents) "
    "VALUES (%s, %s, %s, %s, %s, %s, %s)"
)
INSERT_EVENT_SQL = (
    "INSERT INTO event_log (seq, at, kind, order_id, amount_cents, key) "
    "VALUES (%s, %s, %s, %s, %s, %s)"
)


def migration_files(root):
    base = pathlib.Path(root) / "db" / "migrations"
    return [base / (name + ".sql") for name, _note in MIGRATIONS]


def read_migrations(root):
    statements = []
    for name, note in MIGRATIONS:
        path = pathlib.Path(root) / "db" / "migrations" / (name + ".sql")
        statements.append({
            "name": name,
            "note": note,
            "sql": path.read_text(encoding="utf-8"),
        })
    return statements


def product_parameters(product):
    return (product.sku, product.price_cents, product.category,
            product.tax_bps, product.stock, product.currency)


def order_parameters(order):
    return (order["order_id"], order["cart_id"], order["paid_cents"],
            order["status"], order["placed_at"])


def order_line_parameters(order_id, line):
    return (order_id, line["sku"], line["qty"], line["unit_price_cents"],
            line["net_cents"], line["tax_cents"],
            line.get("refundable_cents", 0))


def event_parameters(event):
    return (event["seq"], event["at"], event["kind"], event.get("order_id"),
            event.get("amount_cents", 0), event.get("key"))


class CatalogCache:
    """Versioned read-through cache shape for the optional Redis service."""

    def __init__(self):
        self.entries = {}
        self.version = 0

    def bump_version(self):
        self.version += 1
        self.entries.clear()
        return self.version

    def put(self, sku, payload):
        self.entries[sku] = {"version": self.version,
                             "payload": json.dumps(payload, sort_keys=True)}

    def get(self, sku):
        entry = self.entries.get(sku)
        if entry is None or entry["version"] != self.version:
            return None
        return json.loads(entry["payload"])

    def invalidate(self, sku):
        self.entries.pop(sku, None)
