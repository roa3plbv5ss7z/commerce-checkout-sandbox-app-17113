"""Shipping charge and parcel bookkeeping."""


class ShippingPolicy:
    def fee_cents(self, net_subtotal_cents, line_count):
        raise NotImplementedError("not implemented")

    def allocate_to_lines(self, shipping_cents, lines):
        raise NotImplementedError("not implemented")

    def tier_name(self, net_subtotal_cents, line_count):
        raise NotImplementedError("not implemented")


class ParcelPlanner:
    """Parcel records per order."""

    def __init__(self):
        self.parcels = {}
        self.shipped_by_order = {}
        self._sequence = 0

    def plan(self, order_id, ordered, items):
        raise NotImplementedError("not implemented")

    def shipped(self, order_id):
        return dict(self.shipped_by_order.get(order_id, {}))

    def status_for(self, order_id, ordered):
        raise NotImplementedError("not implemented")

    def parcel_items(self, parcel_id):
        if parcel_id not in self.parcels:
            raise KeyError("unknown parcel: %s" % parcel_id)
        return dict(self.parcels[parcel_id]["items"])
