"""Shipping tiers and parcel planning.

Shipping depends on the discounted net subtotal: free at 7500 cents or
more, 499 cents from 3500 cents, otherwise 899 cents. An empty cart ships
for zero. The policy also splits a shipping charge across order lines for
refund purposes and plans parcels against what an order still owes.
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
        if net_subtotal_cents >= self.free_floor:
            return 0
        if net_subtotal_cents >= self.mid_floor:
            return self.mid_fee
        return self.low_fee

    def amount_to_free_shipping(self, net_subtotal_cents):
        return max(self.free_floor - net_subtotal_cents, 0)

    def allocate_to_lines(self, shipping_cents, lines):
        weights = [line["net_cents"] for line in lines]
        return allocate(shipping_cents, weights)

    def tier_name(self, net_subtotal_cents, line_count):
        if line_count <= 0:
            return "empty"
        if net_subtotal_cents >= self.free_floor:
            return "free"
        if net_subtotal_cents >= self.mid_floor:
            return "mid"
        return "low"


class ParcelPlanner:
    """Tracks shipped quantities per order and validates new parcels."""

    def __init__(self):
        self.parcels = {}
        self.shipped_by_order = {}
        self._sequence = 0

    def plan(self, order_id, ordered, items):
        if not items:
            raise ValueError("parcel must contain at least one item")
        shipped = self.shipped_by_order.setdefault(order_id, {})
        for sku, qty in items.items():
            if sku not in ordered:
                raise ValueError("sku not on order: %s" % sku)
            if not isinstance(qty, int) or isinstance(qty, bool) or qty <= 0:
                raise ValueError("parcel qty must be a positive integer")
            if shipped.get(sku, 0) + qty > ordered[sku]:
                raise ValueError("shipping more than ordered for %s" % sku)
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

    def remaining(self, order_id, ordered):
        shipped = self.shipped_by_order.get(order_id, {})
        return {sku: qty - shipped.get(sku, 0)
                for sku, qty in ordered.items()}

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

    def parcels_for_order(self, order_id):
        return [dict(record) for record in self.parcels.values()
                if record["order_id"] == order_id]
