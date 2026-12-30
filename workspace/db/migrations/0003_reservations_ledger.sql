-- Migration 0003: stock reservations, money ledger, callbacks, events.
-- The callback table primary key is the idempotency guard: a replayed
-- transaction id cannot insert a second confirmation row.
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
