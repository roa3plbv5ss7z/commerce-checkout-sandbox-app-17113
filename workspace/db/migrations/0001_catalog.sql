-- Migration 0001: catalog products, stock and price history.
-- Money is integer cents everywhere. Tax rates are basis points.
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
