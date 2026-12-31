"""Payment provider callback records.

Callbacks are recorded by transaction id so the service can see
which orders the provider has confirmed. Replay handling is
maintenance work described in the task brief.
"""

import copy


class CallbackRegistry:
    def __init__(self):
        self.seen = {}
        self.confirmations = []

    def record(self, order_id, txn_id, amount_cents, paid_cents, at):
        seen = self.seen.get(txn_id)
        if seen is not None:
            return {
                "duplicate": True,
                "credited_cents": int(amount_cents),
                "confirmed_cents": int(amount_cents),
            }
        record = {
            "txn_id": txn_id,
            "order_id": order_id,
            "amount_cents": int(amount_cents),
            "recorded_at": int(at),
        }
        self.seen[txn_id] = record
        self.confirmations.append(record)
        return {
            "duplicate": False,
            "credited_cents": 0,
            "confirmed_cents": int(amount_cents),
        }

    def lookup(self, txn_id):
        record = self.seen.get(txn_id)
        return copy.deepcopy(record) if record else None

    def count(self):
        return len(self.confirmations)
