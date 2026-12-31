"""Append-only event log storage."""

import copy
import json


class EventLog:
    def __init__(self):
        self.events = []
        self._sequence = 0

    def append(self, kind, at, order_id=None, amount_cents=0, key=None):
        raise NotImplementedError("not implemented")

    def all(self):
        return copy.deepcopy(self.events)

    def last_sequence(self):
        return self._sequence

    def to_json_lines(self):
        return "\n".join(json.dumps(event, sort_keys=True)
                         for event in self.events)

    def verify_sequence(self):
        expected = 1
        for event in self.events:
            if event["seq"] != expected:
                return False
            expected += 1
        return True
