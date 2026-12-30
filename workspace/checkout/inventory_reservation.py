"""Stock reservations on a virtual clock.

A reservation holds cart quantities against available stock until its TTL
expires, it is released early, or its own order consumes it. Available
stock is on-hand minus active holds. The clock is injected so expiry is
deterministic in tests and in the offline demo.

Starting tree defect, kept visible for the maintenance rounds: expiry
below uses a strict comparison, so a reservation whose expiry equals the
current time survives one extra tick and keeps stock locked. The
specification counts expiry at exactly now as expired.
"""

import copy


class ReservationBook:
    def __init__(self, stock):
        self.stock = dict(stock)
        self.reserved = {sku: 0 for sku in stock}
        self.reservations = {}
        self._sequence = 0

    def available(self, sku):
        if sku not in self.stock:
            raise KeyError("unknown sku: %s" % sku)
        return self.stock[sku] - self.reserved[sku]

    def reserve(self, cart_id, quantities, ttl_seconds, now):
        if ttl_seconds < 0:
            raise ValueError("ttl_seconds cannot be negative")
        if not quantities:
            raise ValueError("cannot reserve an empty cart")
        for sku, qty in quantities.items():
            if qty > self.available(sku):
                raise ValueError("insufficient stock to reserve %s" % sku)
        self._sequence += 1
        reservation_id = "reservation-%d" % self._sequence
        record = {
            "reservation_id": reservation_id,
            "cart_id": cart_id,
            "items": dict(quantities),
            "created_at": int(now),
            "expires_at": int(now) + int(ttl_seconds),
            "status": "active",
        }
        self.reservations[reservation_id] = record
        for sku, qty in quantities.items():
            self.reserved[sku] += qty
        return reservation_id

    def _close(self, reservation_id, status):
        record = self.reservations.get(reservation_id)
        if record is None:
            raise KeyError("unknown reservation: %s" % reservation_id)
        if record["status"] != "active":
            return record
        record["status"] = status
        for sku, qty in record["items"].items():
            self.reserved[sku] -= qty
        return record

    def release(self, reservation_id):
        return copy.deepcopy(self._close(reservation_id, "released"))

    def consume(self, reservation_id):
        return copy.deepcopy(self._close(reservation_id, "consumed"))

    def expire_due(self, now):
        expired = []
        for reservation_id, record in self.reservations.items():
            if record["status"] == "active" and record["expires_at"] < now:
                self._close(reservation_id, "expired")
                expired.append(reservation_id)
        return expired

    def get(self, reservation_id):
        if reservation_id not in self.reservations:
            raise KeyError("unknown reservation: %s" % reservation_id)
        return copy.deepcopy(self.reservations[reservation_id])

    def active_for_cart(self, cart_id):
        return [copy.deepcopy(record)
                for record in self.reservations.values()
                if record["cart_id"] == cart_id
                and record["status"] == "active"]

    def held_quantities(self, reservation_id):
        record = self.get(reservation_id)
        if record["status"] != "active":
            return {}
        return dict(record["items"])

    def decrement_stock(self, quantities):
        for sku, qty in quantities.items():
            if qty > self.stock[sku]:
                raise ValueError("stock would go negative for %s" % sku)
        for sku, qty in quantities.items():
            self.stock[sku] -= qty

    def audit(self):
        problems = []
        for sku, held in self.reserved.items():
            if held < 0:
                problems.append("negative hold for %s" % sku)
            if self.available(sku) < 0:
                problems.append("oversold %s" % sku)
        return problems
