# Milestone breakdown

The four rounds form a chain, not four independent exercises. Each
milestone checkpoint replays its own round tests plus the cross-round
invariants and anti-cheat checks, so a regression introduced in a later
round is caught at that round checkpoint rather than at the end.

M1, cart pricing, depends on nothing. Subtasks: integer cent line model,
per line tax with half-up rounding, shipping tiers on discounted subtotal,
coupon cap and largest remainder allocation of shared discounts.
Checkpoint evidence: `checkpoints/m1/checkpoint.json`.

M2, promotion stacking and reservations, depends on the M1 money model.
Subtasks: category percent before threshold before coupon, threshold
tested after category discounts, reservation hold and expiry on the
virtual clock, order placement with frozen price and promotion snapshot,
oversell rejection. Checkpoint evidence: `checkpoints/m2/checkpoint.json`.

M3, split shipment and partial refunds, depends on the M2 snapshot.
Subtasks: parcel shipping with status transitions, shipping share
allocation into line refundable amounts, cumulative-rounded partial
refunds, parcel-bounded refunds. Checkpoint evidence:
`checkpoints/m3/checkpoint.json`.

M4, price protection and payment callbacks, depends on the M3 refund
ledger. Subtasks: baseline price tracking per line, protection excluding
refunded units, refunds and protection sharing the paid cap, callback
confirmation with transaction id idempotency, event log completeness.
Checkpoint evidence: `checkpoints/m4/checkpoint.json`.

The machine readable dependency graph is `milestones/DAG.json`; every edge
names the test that verifies the dependency, so the graph is checked by
the suite rather than decorative. `milestones/trace.jsonl` records the
delivery replay of each checkpoint with timestamp and measured wait time.
Each trace line carries the real UTC timestamp, measured wait in
milliseconds and the test summary of the run that produced it. Token
fields are zero with an explanatory note, because that stage is a local
verification run with no model call. The model trial under `checks/`
records its own timing the same honest way.
