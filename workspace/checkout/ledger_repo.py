"""Ledger repository: captures, refunds, protection and confirmations.

The ledger is the money record. A capture credits the paid amount once, a
payment callback only confirms that capture, and refunds plus price
protection draw against the same paid cap. This module owns the in-memory
repository used offline and the parameterized SQL statements the Postgres
adapter runs in the compose environment, so both paths record identical
rows. No driver is imported here; the adapter binds parameters itself.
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

    def capture(self, order_id, amount_cents, at):
        if self.captured_cents(order_id) > 0:
            raise ValueError("order already captured: %s" % order_id)
        return self.record("capture", order_id, amount_cents, at)

    def entries_for(self, order_id):
        return [copy.deepcopy(entry) for entry in self.entries
                if entry["order_id"] == order_id]

    def total(self, order_id, kind):
        return sum(entry["amount_cents"] for entry in self.entries
                   if entry["order_id"] == order_id
                   and entry["kind"] == kind)

    def captured_cents(self, order_id):
        return self.total(order_id, "capture")

    def returned_cents(self, order_id):
        return (self.total(order_id, "refund")
                + self.total(order_id, "price_protection"))

    def headroom_cents(self, order_id):
        return self.captured_cents(order_id) - self.returned_cents(order_id)

    def clamp_to_headroom(self, order_id, amount_cents):
        return max(min(int(amount_cents), self.headroom_cents(order_id)), 0)

    def to_json_lines(self):
        return "\n".join(json.dumps(entry, sort_keys=True)
                         for entry in self.entries)

    def sql_parameters(self, entry):
        return (entry["order_id"], entry["kind"], entry["amount_cents"],
                entry.get("key"), entry["recorded_at"])

    def audit(self):
        problems = []
        orders = sorted({entry["order_id"] for entry in self.entries})
        for order_id in orders:
            if self.headroom_cents(order_id) < 0:
                problems.append("returns exceed capture for %s" % order_id)
            captures = [entry for entry in self.entries
                        if entry["order_id"] == order_id
                        and entry["kind"] == "capture"]
            if len(captures) > 1:
                problems.append("multiple captures for %s" % order_id)
        return problems
