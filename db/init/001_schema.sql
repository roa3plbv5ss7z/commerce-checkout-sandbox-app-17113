-- Commerce checkout schema for PostgreSQL 16.4.
-- Money is integer cents and tax rates are basis points throughout.
-- Every statement is idempotent so first boot and later restarts agree.

CREATE TABLE IF NOT EXISTS products (
    sku TEXT PRIMARY KEY,
    price_cents BIGINT NOT NULL CHECK (price_cents >= 0),
    category TEXT NOT NULL,
    tax_bps INTEGER NOT NULL CHECK (tax_bps >= 0 AND tax_bps <= 10000),
    stock BIGINT NOT NULL CHECK (stock >= 0),
    currency CHAR(3) NOT NULL DEFAULT 'USD',
    active BOOLEAN NOT NULL DEFAULT TRUE,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS products_category_idx ON products (category);

CREATE TABLE IF NOT EXISTS price_history (
    id BIGSERIAL PRIMARY KEY,
    sku TEXT NOT NULL REFERENCES products (sku),
    previous_cents BIGINT NOT NULL CHECK (previous_cents >= 0),
    price_cents BIGINT NOT NULL CHECK (price_cents >= 0),
    recorded_at BIGINT NOT NULL
);

CREATE TABLE IF NOT EXISTS promotions (
    code TEXT PRIMARY KEY,
    kind TEXT NOT NULL CHECK (kind IN ('category_percent', 'threshold_fixed')),
    category TEXT,
    bps INTEGER NOT NULL DEFAULT 0 CHECK (bps >= 0 AND bps <= 10000),
    threshold_cents BIGINT NOT NULL DEFAULT 0 CHECK (threshold_cents >= 0),
    off_cents BIGINT NOT NULL DEFAULT 0 CHECK (off_cents >= 0)
);

CREATE TABLE IF NOT EXISTS carts (
    cart_id TEXT PRIMARY KEY,
    currency CHAR(3) NOT NULL DEFAULT 'USD',
    created_at BIGINT NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS cart_items (
    cart_id TEXT NOT NULL REFERENCES carts (cart_id) ON DELETE CASCADE,
    sku TEXT NOT NULL REFERENCES products (sku),
    qty BIGINT NOT NULL CHECK (qty > 0),
    line_position INTEGER NOT NULL,
    PRIMARY KEY (cart_id, sku)
);

CREATE TABLE IF NOT EXISTS orders (
    order_id TEXT PRIMARY KEY,
    cart_id TEXT NOT NULL,
    paid_cents BIGINT NOT NULL CHECK (paid_cents >= 0),
    refunded_cents BIGINT NOT NULL DEFAULT 0 CHECK (refunded_cents >= 0),
    protection_cents BIGINT NOT NULL DEFAULT 0 CHECK (protection_cents >= 0),
    status TEXT NOT NULL CHECK (status IN ('placed', 'partially_shipped', 'shipped')),
    callback_confirmed BOOLEAN NOT NULL DEFAULT FALSE,
    promo_codes JSONB NOT NULL DEFAULT '[]'::jsonb,
    coupon_cents BIGINT NOT NULL DEFAULT 0 CHECK (coupon_cents >= 0),
    placed_at BIGINT NOT NULL,
    CHECK (refunded_cents + protection_cents <= paid_cents)
);

CREATE TABLE IF NOT EXISTS order_lines (
    order_id TEXT NOT NULL REFERENCES orders (order_id) ON DELETE CASCADE,
    sku TEXT NOT NULL,
    qty BIGINT NOT NULL CHECK (qty > 0),
    unit_price_cents BIGINT NOT NULL CHECK (unit_price_cents >= 0),
    category TEXT NOT NULL,
    tax_bps INTEGER NOT NULL,
    gross_cents BIGINT NOT NULL,
    discount_cents BIGINT NOT NULL DEFAULT 0,
    net_cents BIGINT NOT NULL,
    tax_cents BIGINT NOT NULL DEFAULT 0,
    refundable_cents BIGINT NOT NULL DEFAULT 0,
    refunded_qty BIGINT NOT NULL DEFAULT 0 CHECK (refunded_qty >= 0),
    refunded_cents BIGINT NOT NULL DEFAULT 0 CHECK (refunded_cents >= 0),
    protection_baseline_cents BIGINT NOT NULL DEFAULT 0,
    PRIMARY KEY (order_id, sku)
);

CREATE TABLE IF NOT EXISTS parcels (
    parcel_id TEXT PRIMARY KEY,
    order_id TEXT NOT NULL REFERENCES orders (order_id) ON DELETE CASCADE,
    shipped_at BIGINT NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS parcel_items (
    parcel_id TEXT NOT NULL REFERENCES parcels (parcel_id) ON DELETE CASCADE,
    sku TEXT NOT NULL,
    qty BIGINT NOT NULL CHECK (qty > 0),
    refunded_qty BIGINT NOT NULL DEFAULT 0 CHECK (refunded_qty >= 0),
    PRIMARY KEY (parcel_id, sku)
);

CREATE TABLE IF NOT EXISTS reservations (
    reservation_id TEXT PRIMARY KEY,
    cart_id TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('active', 'released', 'expired', 'consumed')),
    created_at BIGINT NOT NULL,
    expires_at BIGINT NOT NULL
);

CREATE INDEX IF NOT EXISTS reservations_expiry_idx
    ON reservations (status, expires_at);

CREATE TABLE IF NOT EXISTS reservation_items (
    reservation_id TEXT NOT NULL
        REFERENCES reservations (reservation_id) ON DELETE CASCADE,
    sku TEXT NOT NULL REFERENCES products (sku),
    qty BIGINT NOT NULL CHECK (qty > 0),
    PRIMARY KEY (reservation_id, sku)
);

CREATE TABLE IF NOT EXISTS ledger_entries (
    id BIGSERIAL PRIMARY KEY,
    order_id TEXT NOT NULL REFERENCES orders (order_id),
    kind TEXT NOT NULL CHECK (kind IN ('capture', 'refund',
                                       'price_protection',
                                       'callback_confirmation')),
    amount_cents BIGINT NOT NULL CHECK (amount_cents >= 0),
    idempotency_key TEXT,
    recorded_at BIGINT NOT NULL
);

CREATE INDEX IF NOT EXISTS ledger_order_idx ON ledger_entries (order_id, id);

CREATE TABLE IF NOT EXISTS payment_callbacks (
    txn_id TEXT PRIMARY KEY,
    order_id TEXT NOT NULL REFERENCES orders (order_id),
    amount_cents BIGINT NOT NULL CHECK (amount_cents >= 0),
    recorded_at BIGINT NOT NULL
);

CREATE TABLE IF NOT EXISTS event_log (
    seq BIGINT PRIMARY KEY,
    at BIGINT NOT NULL,
    kind TEXT NOT NULL,
    order_id TEXT,
    amount_cents BIGINT NOT NULL DEFAULT 0,
    key TEXT
);

CREATE INDEX IF NOT EXISTS event_log_order_idx ON event_log (order_id, seq);
