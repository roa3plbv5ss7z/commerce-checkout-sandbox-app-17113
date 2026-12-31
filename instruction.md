# Commerce checkout: four rounds of sustained maintenance

You maintain one commerce checkout service across four rounds of evolving
requirements. Each round adds behaviour on top of the previous rounds, and
every earlier rule keeps applying. A rewrite that drops an earlier invariant
fails the later checkpoints, which is the point of the exercise: the hard
part is judging where a change lands and what it can silently break.

Work in `workspace/`. The starting tree is a small service, not a
single file: `workspace/checkout/` holds exactly these modules:
`cache_adapter.py`, `cart_service.py`, `catalog_models.py`, `checkout_orchestrator.py`, `db_adapter.py`, `engine.py`, `event_log.py`, `http_api.py`, `http_server.py`, `infra_wiring.py`, `inventory_reservation.py`, `ledger_repo.py`, `money_allocation.py`, `payment_idempotency.py`, `pricing_promotions.py`, `refund_engine.py`, `reporting.py`, `shipping_policy.py`, `tax_calculator.py`. The public surface
is `checkout.engine.CheckoutEngine`, constructed with a catalog dict
and a virtual clock start:

```python
CheckoutEngine(catalog, now=1700000000)
# catalog[sku] = {"price_cents": int, "category": str,
#                 "tax_bps": int, "stock": int}
```

All money is integer cents. The only third party packages are the
pinned drivers in `requirements.lock`: `pg8000==1.31.2` for
PostgreSQL and `redis==5.2.1` for Redis, installed by the Dockerfile
with `pip install --no-cache-dir -r requirements.lock`. Install the
same lock file for local runs.

The compose stack is the live environment. One internal bridge
network carries five services. The `db` service runs
`postgres:16.4-alpine` and applies the single schema file
`db/init/001_schema.sql` on first boot. The `cache` service runs
`redis:7.2.4-alpine`. The `api` service runs the real
ThreadingHTTPServer from `workspace/run_server.py` on port 8080; its
`/health` route measures PostgreSQL with `SELECT 1` through pg8000
and Redis with `PING` through redis-py, and its business routes call
the same CheckoutEngine the tests construct. The `solve` service
mounts only the starting `workspace/` source. The `verify` service
depends on healthy db, cache and api services, receives `PGHOST=db`,
`REDIS_HOST=cache`, `API_BASE_URL=http://api:8080` and
`REQUIRE_LIVE_INFRA=1`, and runs the full suite including live
integration checks that read PostgreSQL rows, Redis keys with TTLs
and HTTP responses directly.

Persistence is part of the contract. When `PGHOST` is present,
placing, shipping, refunding, protecting and confirming an order
writes the order, its frozen lines, parcels, ledger entries, events
and callback row to PostgreSQL in one transaction, and reservations
land in their tables too. When `REDIS_HOST` is present, the catalog
snapshot and each changed order snapshot are cached with a TTL and
indexed in Redis sets. Connections close in `finally` blocks, an
unchanged order snapshot is not rewritten, and stock and money truth
never lives in the cache. Keep the shared infrastructure wiring
intact while you change business behaviour: dropping it fails the
live checks even when offline behaviour is correct.

The fixtures in `fixtures/` (120 products, 36 promotion rules, 800
synthetic order events, fixed seed 17113) are synthetic and
rebuildable with `python3 fixtures/generate_seed.py`. One command
builds and verifies the live stack, and teardown removes containers,
the volume and the locally built image:

```bash
docker compose build
docker compose run --rm verify
docker compose down -v --rmi local
```

## Round 1: cart pricing with tax and shipping

`add_to_cart(cart_id, sku, qty)` accumulates a cart. Unknown SKUs raise
`KeyError`; non-positive or non-integer quantities raise `ValueError`.

`quote(cart_id, promo_codes=(), coupon_cents=0)` returns a dict with
`subtotal_cents`, `category_discount_cents`, `threshold_discount_cents`,
`coupon_discount_cents`, `discount_cents`, `net_subtotal_cents`,
`tax_cents`, `shipping_cents`, `total_cents` and per-line entries carrying
`sku`, `qty`, `category`, `tax_bps`, `unit_price_cents`, `gross_cents`,
`category_discount_cents`, `shared_discount_cents`, `discount_cents`,
`net_cents` and `tax_cents`.

Rules:

1. Tax is charged per line on the discounted line net at the line tax rate
   in basis points, rounded half up to whole cents, once per line.
2. Shipping depends on the discounted net subtotal: free at 7500 cents or
   more, 499 cents from 3500 cents, otherwise 899 cents. An empty cart
   quotes all zeros and no shipping.
3. A coupon is capped at the amount it can discount; the net subtotal
   never goes below zero.
4. Discounts that are shared across lines (threshold and coupon) are
   allocated proportionally to each line net after category discounts,
   using largest remainder so the allocated cents sum exactly, with ties
   broken by line order.
5. `total_cents` always equals net subtotal plus tax plus shipping.

## Round 2: promotion stacking and stock reservations

`register_promo(code, kind, ...)` registers `category_percent` promotions
(`category`, `bps`) and `threshold_fixed` promotions (`threshold_cents`,
`off_cents`). Stacking order is fixed and observable: category percent
first (per matching line, rounded half up per line, applied to the running
line net when several match), then threshold fixed amounts in the order
given (the threshold is tested against the subtotal after category
discounts and earlier threshold cuts), then the coupon.

`reserve(cart_id, ttl_seconds)` holds the cart quantities against available
stock and returns a reservation id. `available(sku)` is stock minus active
reservations. `advance_time(seconds)` moves the virtual clock and releases
reservations whose expiry has been reached (expiry at exactly `now`
counts as expired). `release_reservation(id)` releases early.

`place_order(cart_id, promo_codes=(), coupon_cents=0, reservation_id=None)`
places and captures payment for the quoted total, returns an order id, and
freezes a snapshot: unit prices, discounts, tax, shipping and the promo
codes used. Later price or promotion changes never rewrite a placed order.
Stock is decremented once; a reservation consumed by its own order is not
released back by the clock. Ordering more than available stock (counting
the order own reservation) raises `ValueError` and changes nothing.
Placing an empty cart raises `ValueError`. `get_order(order_id)` returns a
copy of the order record including lines, totals, `paid_cents`,
`refunded_cents`, `protection_cents`, `status`, `shipped`, `parcels` and
`callback_confirmed`.

## Implementation notes

You may implement the rounds inside `workspace/checkout/engine.py`
alone, or spread the work across the service modules; only the
public `CheckoutEngine` behaviour and the live persistence contract
are graded. Keep the constructor wiring and `_init_infra()` intact.
After any mutation of an order, call `self.persist_order(order_id)`;
after creating, releasing, expiring or consuming a reservation,
call `self.persist_reservation(record)` with a dict carrying
`reservation_id`, `cart_id`, `items`, `created_at`, `expires_at` and
`status`. `get_order(order_id)` must return a copy of a dict that
carries at least `order_id`, `cart_id`, `lines`, the quote totals,
`paid_cents`, `refunded_cents`, `protection_cents`, `promo_codes`,
`coupon_cents`, `status`, `shipped` (sku to shipped qty), `parcels`
(parcel id to its items dict), `callback_confirmed` and
`placed_at`. Each frozen line carries the quote line fields plus
whatever refund bookkeeping you need. Ledger entries appended to
`engine.ledger` are dicts with `kind`, `order_id`, `amount_cents`,
`key` and `recorded_at`. Events returned by `get_events()` are
dicts with `seq`, `at`, `ts`, `kind`, `order_id`, `amount_cents`
and `key`, in append order with increasing `seq`.

## Round 3: split shipment and partial refunds

`ship(order_id, items)` ships part or all of an order as one parcel and
returns a parcel id. Shipping more than ordered, or a SKU not on the
order, raises `ValueError`. Order status moves `placed` to
`partially_shipped` to `shipped`.

Each order line has a refundable amount: line net plus line tax plus its
share of shipping, where shipping is allocated across lines proportionally
to line net with the same largest remainder rule. Line refundable amounts
sum exactly to the paid total.

`refund(order_id, sku, qty, parcel_id=None)` refunds part of a line and
returns a dict with `order_id`, `sku`, `qty`, `amount_cents` for this call
and `cumulative_refund_cents` for the order total refunded so far.
Refunding is cumulative-rounded: the refunded total for a line after k of
n units is the line refundable amount times k over n, rounded half up, so
refunding every unit returns the line refundable amount to the cent.
Refunding more units than ordered raises `ValueError`. When a parcel id is
given, refunded units against that parcel cannot exceed what the parcel
shipped. Refunds use the frozen snapshot, never current prices or promos.
A parcel id only has to be unique within the engine. Shipping updates
the order `shipped` quantities and `parcels` mapping, and refunding
updates the order `refunded_cents` total.

Worked example. An order has two lines: line one net 3000 cents with
tax 300 cents and quantity 3, line two net 1000 cents with tax 0.
The net subtotal is 4000 cents, so shipping is 499 cents and the paid
total is 4799 cents. Shipping shares by line net are 374 cents and
125 cents, so the refundable amounts are 3674 cents and 1125 cents.
Refunding line one one unit at a time pays 1225, then 1224, then
1225 cents, because the cumulative targets are 1225, 2449 and 3674
cents.

## Round 4: price protection and payment callbacks

`update_price(sku, price_cents)` changes the live catalog price.
`claim_price_protection(order_id)` pays back, per line, the drop from the
snapshot baseline price to the current price for units not yet refunded,
then moves the baseline down so a repeat claim pays zero until the price
drops again. It returns the amount paid by this call.

Refunds and price protection share one cap: their combined total for an
order never exceeds `paid_cents`. A refund that would cross the cap is
clamped to the remaining headroom.

`record_payment_callback(order_id, txn_id, amount_cents)` records the
payment provider confirmation webhook. The amount must equal the order
paid amount or it raises `ValueError`. The first call confirms the order;
replaying the same transaction id for the same order and amount is a
no-op that reports `duplicate` true and credits nothing. The return dict
carries `duplicate`, `credited_cents` (always 0, a callback confirms a
capture, it never credits again) and `confirmed_cents`. Reusing a
transaction id for a different order or amount raises `ValueError`. A
callback never changes `paid_cents` and never adds a second capture to the
ledger. `engine.ledger` entries carry a `kind`: `payment_capture` for
the capture recorded at placement, `refund` for refund payments,
`price_protection` for protection payments and
`payment_callback_confirmation` for callback confirmations. `get_events()` returns the append-only event log
with sequence number, virtual timestamp, kind, order id, amount and key.
Event kinds are `reservation_created`, `reservation_released`,
`reservation_expired`, `reservation_consumed`, `order_placed`,
`parcel_shipped`, `refund_issued`, `price_protection_paid`,
`payment_callback_confirmed` and `payment_callback_replayed`.

## Checkpoints

M1 prices carts exactly (round 1 tests). M2 stacks promotions and expires
reservations without overselling (round 2 tests, depends on M1 money
model). M3 splits parcels and refunds against the promo snapshot (round 3
tests, depends on M2 snapshot). M4 pays price protection and absorbs
callback replays under the shared cap (round 4 tests, depends on M3 refund
ledger). Cross-round invariants and anti-cheat checks run at every
checkpoint: money identity, stock never negative, refunds plus
protection never above paid, no hardcoded test identifiers, and
imports limited to the standard library plus the declared pg8000
and redis drivers. The live integration checks run in the compose
verify service and cover the health route, an HTTP order round trip,
PostgreSQL table structure and row counts, Redis keys and TTLs, and
callback replay over TCP.
