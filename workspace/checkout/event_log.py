"""Append-only event log with virtual timestamps.

Every state change that matters for replay or audit lands here with a
sequence number, the virtual time, a kind, the order it belongs to, an
amount and an idempotency key where one exists. The log is append-only:
corrections are new events, never edits, so a replay of the log rebuilds
the same order history.
"""

import copy
import json

EVENT_KINDS = (
    "reservation_created",
    "reservation_released",
    "reservation_expired",
    "reservation_consumed",
    "order_placed",
    "parcel_shipped",
    "refund_issued",
    "price_protection_paid",
    "payment_callback_confirmed",
    "payment_callback_replayed",
)


class EventLog:
    def __init__(self):
        self.events = []
        self._sequence = 0

    def append(self, kind, at, order_id=None, amount_cents=0, key=None):
        if kind not in EVENT_KINDS:
            raise ValueError("unknown event kind: %s" % kind)
        self._sequence += 1
        event = {
            "seq": self._sequence,
            "at": int(at),
            "kind": kind,
            "order_id": order_id,
            "amount_cents": int(amount_cents),
            "key": key,
        }
        self.events.append(event)
        return copy.deepcopy(event)

    def all(self):
        return copy.deepcopy(self.events)

    def for_order(self, order_id):
        return [copy.deepcopy(event) for event in self.events
                if event["order_id"] == order_id]

    def of_kind(self, kind):
        return [copy.deepcopy(event) for event in self.events
                if event["kind"] == kind]

    def count_by_kind(self):
        counts = {}
        for event in self.events:
            counts[event["kind"]] = counts.get(event["kind"], 0) + 1
        return counts

    def last_sequence(self):
        return self._sequence

    def to_json_lines(self):
        return "\n".join(json.dumps(event, sort_keys=True)
                         for event in self.events)

    @classmethod
    def from_json_lines(cls, text):
        log = cls()
        for line in text.splitlines():
            if not line.strip():
                continue
            event = json.loads(line)
            log.append(event["kind"], event["at"],
                       order_id=event.get("order_id"),
                       amount_cents=event.get("amount_cents", 0),
                       key=event.get("key"))
        return log

    def verify_sequence(self):
        expected = 1
        for event in self.events:
            if event["seq"] != expected:
                return False
            expected += 1
        return True
