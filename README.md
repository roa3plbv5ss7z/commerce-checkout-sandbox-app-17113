# commerce-checkout-sandbox-app

Runbook entry, one live path. Build the pinned image, run the compose
verify service against real PostgreSQL, Redis and HTTP services, then
tear everything down:

```bash
docker compose build
docker compose run --rm verify
docker compose down -v --rmi local
```

The stack has five services on one internal bridge network with no
published ports. The db service runs postgres:16.4-alpine and applies
the single schema file in db/init/ on first boot. The cache service
runs redis:7.2.4-alpine. The api service runs the ThreadingHTTPServer
in workspace/run_server.py; its health route measures PostgreSQL
with SELECT 1 through pg8000 and Redis with PING through redis-py.
The solve service mounts only the starting workspace source. The
verify service depends on healthy db, cache and api services and
runs the full suite, including live integration checks that read
PostgreSQL rows, Redis keys with TTLs and HTTP responses directly.
The app image carries only requirements.lock, workspace/, db/init/,
fixtures/ and instruction.md. Grading tests, solution patches,
checkpoints, milestones and check logs never enter the image, and
.dockerignore keeps them out of the build context. The database uses
trust auth inside the isolated compose network only.

## What this task is

A Harbor style ultra long horizon maintenance task for commerce
checkout, version 3.0.0. The candidate maintains one CheckoutEngine
across four requirement rounds: cart pricing with tax and shipping
tiers, promotion stacking with stock reservations, split shipment
with partial refunds, then price protection with payment callback
replay. The rounds are coupled on purpose. The round 2 promotion
snapshot is the refund basis in round 3, the round 3 refund ledger
is the cap that round 4 price protection shares, and the event log
written from round 2 onward is what round 4 replay checks read.
Persistence is coupled too: orders, lines, parcels, ledger entries,
events, callbacks and reservations land in PostgreSQL, catalog and
order snapshots land in Redis with TTLs, and the HTTP routes serve
the same engine the tests construct.

## Verify the whole package

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.lock
.venv/bin/python verify.py offline
docker compose build
docker compose run --rm verify
docker compose down -v --rmi local
```

The offline command replays the evidence chain on the host: the
empty baseline fails the grading suite, the reference patch and the
alternate implementation patch both pass, five cheating controls
are rejected, 32 semantic mutants are run against the suite, the
four milestone checkpoints replay in dependency order, the SPDX
inventory is rescanned and sha256sum -c checks/checksums.sha256
confirms every file. Live integration tests skip offline and run
for real in the compose verify service. Exit code 0 means every
stage matched its recorded expectation.

Individual stages live under checks/ and can be run on their own:
checks/run_matrix.py, checks/mutation_runner.py,
checks/milestone_replay.py and checks/spdx_scan.py. The milestone
replay and SPDX scan accept --out-dir so checkpoint verify scripts
run without rewriting manifest-listed files. Real outputs from the
delivery run are kept beside them as nop_check.out,
oracle_check.out, alt_check.out and anti_cheat_controls.out, with
machine readable summaries in checks/mutation_report.json and
checks/milestones_report.json.

## Layout

workspace/ is the candidate starting point: the baseline engine and
the service modules around it (`cache_adapter.py`, `cart_service.py`, `catalog_models.py`, `checkout_orchestrator.py`, `db_adapter.py`, `engine.py`, `event_log.py`, `http_api.py`, `http_server.py`, `infra_wiring.py`, `inventory_reservation.py`, `ledger_repo.py`, `money_allocation.py`, `payment_idempotency.py`, `pricing_promotions.py`, `refund_engine.py`, `reporting.py`, `shipping_policy.py`, `tax_calculator.py`),
the smoke demo and the server entrypoint. db/init/ holds the single PostgreSQL schema file.
fixtures/ holds the deterministic seed generator and its generated
catalog, promotions and order events. tests/ is the behavior-only
grading suite, split by round plus cross-round invariants, anti-cheat
checks and live integration checks. solution/ holds the reference
patch, the alternate implementation patch, solve.sh and the standard
library patch applier it runs in the slim image. milestones/ and
checkpoints/ hold the M1 to M4 breakdown, the dependency graph, the
replayed checkpoint records and per-checkpoint verify scripts.
checks/ is the audit directory: verification entrypoint, runners,
logs, mutation and milestone reports, SPDX inventory and the
checksum manifest.

## Reproducibility notes

Base image pinned to python:3.12.7-slim-bookworm, database pinned to
postgres:16.4-alpine, cache pinned to redis:7.2.4-alpine. Direct
drivers are pinned in requirements.lock as pg8000==1.31.2 and
redis==5.2.1 with their transitive dependencies, all under
permissive licenses recorded in the provenance file and in
checks/spdx_inventory.json. Seed 17113 rebuilds identical fixtures
with python3 fixtures/generate_seed.py. The virtual clock is
injected, so reservation expiry and event timestamps are
deterministic. Resource envelope for verification is 2 vCPU and
4 GB RAM.
