"""Ledger repository for order money entries.

This module owns the in-memory repository and the parameterized SQL
statement shapes that db_adapter executes through pg8000 in the
compose environment, so both paths record identical rows.
"""

import copy
import json

LEDGER_KINDS = ("capture", "refund", "price_protection",
                "callback_confirmation")

INSERT_LEDGER_SQL = (
    "INSERT INTO ledger_entries "
    "(order_id, kind, amount_cents, idempotency_key, recorded_at) "
    "VALUES (%s, %s, %s, %s, %s) RETURNING id"
)
SELECT_LEDGER_SQL = (
    "SELECT id, order_id, kind, amount_cents, idempotency_key, recorded_at "
    "FROM ledger_entries WHERE order_id = %s ORDER BY id"
)
SELECT_CALLBACK_SQL = (
    "SELECT order_id, amount_cents FROM payment_callbacks "
    "WHERE txn_id = %s"
)
INSERT_CALLBACK_SQL = (
    "INSERT INTO payment_callbacks (txn_id, order_id, amount_cents, "
    "recorded_at) VALUES (%s, %s, %s, %s)"
)


class LedgerRepo:
    def __init__(self):
        self.entries = []
        self._sequence = 0

    def record(self, kind, order_id, amount_cents, at, key=None):
        if kind not in LEDGER_KINDS:
            raise ValueError("unknown ledger kind: %s" % kind)
        self._sequence += 1
        entry = {
            "id": self._sequence,
            "kind": kind,
            "order_id": order_id,
            "amount_cents": int(amount_cents),
            "recorded_at": int(at),
            "key": key,
        }
        self.entries.append(entry)
        return copy.deepcopy(entry)


    def entries_for(self, order_id):
        return [copy.deepcopy(entry) for entry in self.entries
                if entry["order_id"] == order_id]

    def total(self, order_id, kind):
        return sum(entry["amount_cents"] for entry in self.entries
                   if entry["order_id"] == order_id
                   and entry["kind"] == kind)




    def to_json_lines(self):
        return "\n".join(json.dumps(entry, sort_keys=True)
                         for entry in self.entries)

    def sql_parameters(self, entry):
        return (entry["order_id"], entry["kind"], entry["amount_cents"],
                entry.get("key"), entry["recorded_at"])
