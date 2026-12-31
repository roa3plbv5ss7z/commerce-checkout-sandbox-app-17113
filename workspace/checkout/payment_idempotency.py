"""Payment provider callback records."""

import copy


class CallbackRegistry:
    def __init__(self):
        self.seen = {}
        self.confirmations = []

    def record(self, order_id, txn_id, amount_cents, paid_cents, at):
        raise NotImplementedError("not implemented")

    def lookup(self, txn_id):
        record = self.seen.get(txn_id)
        return copy.deepcopy(record) if record else None

    def count(self):
        return len(self.confirmations)
