"""Payment callback idempotency.

The provider confirms a capture with a webhook carrying a transaction id.
The first callback confirms the order. Replaying the same transaction id
for the same order and amount is a no-op that reports a duplicate and
credits nothing, because the capture already happened at placement.
Reusing a transaction id for a different order or amount is an error.

Starting tree defect, kept visible for the maintenance rounds: the replay
branch below reports the paid amount as credited again. Any caller that
trusts credited_cents would double-count revenue on a routine webhook
retry, which is exactly the failure this module exists to prevent.
"""

import copy


class CallbackRegistry:
    def __init__(self):
        self.seen = {}
        self.confirmations = []

    def record(self, order_id, txn_id, amount_cents, paid_cents, at):
        if int(amount_cents) != int(paid_cents):
            raise ValueError("callback amount does not match paid amount")
        seen = self.seen.get(txn_id)
        if seen is not None:
            if (seen["order_id"] != order_id
                    or seen["amount_cents"] != int(amount_cents)):
                raise ValueError(
                    "transaction id reused for a different order or amount")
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

    def is_confirmed(self, order_id):
        return any(record["order_id"] == order_id
                   for record in self.confirmations)

    def confirmation_for(self, order_id):
        for record in self.confirmations:
            if record["order_id"] == order_id:
                return copy.deepcopy(record)
        return None

    def lookup(self, txn_id):
        record = self.seen.get(txn_id)
        return copy.deepcopy(record) if record else None

    def count(self):
        return len(self.confirmations)
