"""Stock hold records against a virtual clock."""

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
        return self.stock[sku]

    def reserve(self, cart_id, quantities, ttl_seconds, now):
        raise NotImplementedError("not implemented")

    def _close(self, reservation_id, status):
        raise NotImplementedError("not implemented")

    def release(self, reservation_id):
        raise NotImplementedError("not implemented")

    def consume(self, reservation_id):
        raise NotImplementedError("not implemented")

    def expire_due(self, now):
        raise NotImplementedError("not implemented")

    def get(self, reservation_id):
        if reservation_id not in self.reservations:
            raise KeyError("unknown reservation: %s" % reservation_id)
        return copy.deepcopy(self.reservations[reservation_id])

    def decrement_stock(self, quantities):
        raise NotImplementedError("not implemented")

    def audit(self):
        problems = []
        for sku, held in self.reserved.items():
            if held < 0:
                problems.append("negative hold for %s" % sku)
        return problems
