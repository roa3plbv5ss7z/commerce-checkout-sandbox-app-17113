# commerce-checkout-sandbox-app

Runbook entry, one offline path. Build the pinned app image, start the
compose stack, run the clean-room demo, then tear everything down:

```bash
docker compose build --no-cache
docker compose run --rm app
docker compose down -v --rmi local
```

The stack has three services on an internal network with no published
ports: the app, Postgres 16 applying the SQL migrations in
`workspace/db/migrations/` through the init script on first boot, and
Redis 7.2 as a catalog read cache only. The app image carries only
`workspace/` and `instruction.md`; the grading tests, solution patches,
checkpoints and check logs never enter the solve container, and
`.dockerignore` keeps them out of the build context. There are no package
installs in the build, no external network calls at run time and no
credentials anywhere in the package. The database uses trust auth inside
the isolated compose network only.

## What this task is

A Harbor style ultra long horizon maintenance task for commerce checkout.
The candidate maintains one `CheckoutEngine` across four requirement
rounds: cart pricing with tax and shipping tiers, promotion stacking with
stock reservations, split shipment with partial refunds, then price
protection with payment callback replay. The rounds are coupled on
purpose. The round 2 promotion snapshot is the refund basis in round 3,
the round 3 refund ledger is the cap that round 4 price protection shares,
and the event log written from round 2 onward is what round 4 replay
checks read. Difficulty comes from those dependencies, not from volume.

## Verify the whole package

```bash
python3 verify.py offline
```

That single command replays the evidence chain on the host: the empty
baseline fails the grading suite, the reference patch and the alternate
implementation patch both pass all 45 tests, five cheating controls are
rejected, 28 semantic mutants are run against the suite, the four
milestone checkpoints replay in dependency order, the SPDX inventory is
rescanned and `sha256sum -c checks/checksums.sha256` confirms every file.
Exit code 0 means every stage matched its recorded expectation; any stage
that disagrees exits 1 and names the stage.

Individual stages live under `checks/` and can be run on their own:
`checks/run_matrix.py`, `checks/mutation_runner.py`,
`checks/milestone_replay.py` and `checks/spdx_scan.py`. Real outputs from
the delivery run are kept beside them as `nop_check.out`,
`oracle_check.out`, `alt_check.out` and `anti_cheat_controls.out`, with
machine readable summaries in `checks/mutation_report.json` and
`checks/milestones_report.json`.

## Layout

`workspace/` is the candidate starting point: the baseline engine, the
service modules around it (catalog, cart, pricing, tax, shipping,
reservations, orchestration, payment idempotency, refunds, ledger, events,
database adapter, HTTP API), the SQL migrations and init script under
`workspace/db/`, the deterministic seed generator and its generated
catalog, promotions and order events. `tests/` is the behavior-only grading suite, split by round
plus cross-round invariants and anti-cheat checks. `solution/` holds the
reference patch, the alternate implementation patch, `solve.sh` and
the standard library patch applier it runs in the slim image.
`milestones/` and `checkpoints/` hold the M1 to M4 breakdown, the
dependency graph and the replayed checkpoint records. `checks/` is the
audit directory: verification entrypoint, runners, logs, mutation and
milestone reports, model trial records, SPDX inventory and the checksum
manifest.

## Reproducibility notes

Base image pinned to `python:3.12.7-slim-bookworm`, database pinned to
`postgres:16-alpine`, cache pinned to `redis:7.2-alpine`. Code uses only
the Python standard library and imports no database driver, so the
dependency license surface is empty and the SPDX scan has nothing
copyleft to find. Postgres and Redis run as separate compose services
under their own permissive licenses, recorded in the provenance file. Seed 17113 rebuilds identical
fixtures with `python3 workspace/seed/generate_seed.py`. The virtual clock
is injected, so reservation expiry and event timestamps are deterministic.
Resource envelope for verification is 2 vCPU and 4 GB RAM; the full
offline verification completes in well under a minute on the delivery
sandbox because the suite is small and the mutation runner reuses one
interpreter per mutant.
