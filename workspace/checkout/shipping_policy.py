"""Shipping charge and parcel bookkeeping.

The current policy charges one flat fee for a non-empty cart and
records parcels as they are planned. Tiered pricing and shipment
validation are maintenance work described in the task brief.
"""

from checkout.money_allocation import allocate

FREE_SHIPPING_FLOOR = 7500
MID_SHIPPING_FLOOR = 3500
MID_SHIPPING_FEE = 499
LOW_SHIPPING_FEE = 899


class ShippingPolicy:
    def __init__(self, free_floor=FREE_SHIPPING_FLOOR,
                 mid_floor=MID_SHIPPING_FLOOR,
                 mid_fee=MID_SHIPPING_FEE,
                 low_fee=LOW_SHIPPING_FEE):
        if not (0 <= mid_floor <= free_floor):
            raise ValueError("shipping floors are out of order")
        self.free_floor = free_floor
        self.mid_floor = mid_floor
        self.mid_fee = mid_fee
        self.low_fee = low_fee

    def fee_cents(self, net_subtotal_cents, line_count):
        if line_count <= 0:
            return 0
        return self.low_fee

    def allocate_to_lines(self, shipping_cents, lines):
        weights = [line["net_cents"] for line in lines]
        return allocate(shipping_cents, weights)

    def tier_name(self, net_subtotal_cents, line_count):
        if line_count <= 0:
            return "empty"
        return "standard"


class ParcelPlanner:
    """Records shipped quantities per order."""

    def __init__(self):
        self.parcels = {}
        self.shipped_by_order = {}
        self._sequence = 0

    def plan(self, order_id, ordered, items):
        if not items:
            raise ValueError("parcel must contain at least one item")
        shipped = self.shipped_by_order.setdefault(order_id, {})
        self._sequence += 1
        parcel_id = "parcel-%d" % self._sequence
        record = {"parcel_id": parcel_id, "order_id": order_id,
                  "items": dict(items)}
        self.parcels[parcel_id] = record
        for sku, qty in items.items():
            shipped[sku] = shipped.get(sku, 0) + qty
        return parcel_id

    def shipped(self, order_id):
        return dict(self.shipped_by_order.get(order_id, {}))

    def status_for(self, order_id, ordered):
        shipped = self.shipped_by_order.get(order_id, {})
        if not shipped:
            return "placed"
        if all(shipped.get(sku, 0) >= qty for sku, qty in ordered.items()):
            return "shipped"
        return "partially_shipped"

    def parcel_items(self, parcel_id):
        if parcel_id not in self.parcels:
            raise KeyError("unknown parcel: %s" % parcel_id)
        return dict(self.parcels[parcel_id]["items"])
