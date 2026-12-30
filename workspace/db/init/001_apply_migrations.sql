-- Compose init entrypoint. The migrations directory is mounted read-only
-- beside this file; applying them in filename order builds the schema on
-- first database boot. Re-running is safe because every statement uses
-- IF NOT EXISTS guards.
\i /docker-entrypoint-initdb.d/migrations/0001_catalog.sql
\i /docker-entrypoint-initdb.d/migrations/0002_carts_orders.sql
\i /docker-entrypoint-initdb.d/migrations/0003_reservations_ledger.sql
