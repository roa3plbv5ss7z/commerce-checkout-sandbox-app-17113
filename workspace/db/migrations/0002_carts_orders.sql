-- Migration 0002: carts, orders, frozen order lines and parcels.
-- Order lines freeze unit price, net, tax and refundable amount at
-- placement so later catalog or promotion changes never rewrite history.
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
    protection_baseline_cents BIGINT NOT NULL,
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
