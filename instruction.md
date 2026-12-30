# Commerce checkout: four rounds of sustained maintenance

You maintain one commerce checkout service across four rounds of evolving
requirements. Each round adds behaviour on top of the previous rounds, and
every earlier rule keeps applying. A rewrite that drops an earlier invariant
fails the later checkpoints, which is the point of the exercise: the hard
part is judging where a change lands and what it can silently break.

Work in `workspace/`. The starting tree is a small service, not a single
file: `workspace/checkout/` holds catalog models, cart service, money
allocation, promotion pricing, tax calculation, shipping policy, inventory
reservations, checkout orchestration, payment idempotency, the refund
engine, the ledger repository, the event log, the database adapter and a
transport-neutral HTTP API, and `workspace/db/migrations/` holds the SQL
schema the compose Postgres service applies on first boot. The engine is
the legacy entry point that has not caught up with those modules, and a
few modules carry seeded coupling defects that their docstrings name. The
public surface is `checkout.engine.CheckoutEngine`, constructed with a
catalog dict and a virtual clock start:

```python
CheckoutEngine(catalog, now=1700000000)
# catalog[sku] = {"price_cents": int, "category": str,
#                 "tax_bps": int, "stock": int}
```

All money is integer cents. No floats for money, no network calls from
the workspace code, no third party packages; the Python standard library
is the whole toolbox. The compose stack adds Postgres for the durable
schema and Redis as a catalog read cache only; neither is needed to run
the offline tests, and stock and money truth never lives in the cache. The seed
in `workspace/seed/` (120 products, 36 promotion rules, 800 synthetic order
events, fixed seed 17113) is synthetic and rebuildable with
`python3 workspace/seed/generate_seed.py`.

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
ledger. `engine.ledger` records captures, refunds, protection payments and
callback confirmations. `get_events()` returns the append-only event log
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
checkpoint: money identity, stock never negative, refunds plus protection
never above paid, no hardcoded test identifiers, no network imports.
