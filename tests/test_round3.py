import unittest

from helpers import engine, stocked_engine


def placed_order(eng):
    eng.add_to_cart("c1", "A", 2)
    eng.add_to_cart("c1", "B", 1)
    return eng.place_order("c1")


class Round3SplitRefund(unittest.TestCase):
    def test_partial_refund_allocates_tax_and_shipping(self):
        eng = engine()
        order_id = placed_order(eng)
        first = eng.refund(order_id, "A", 1)
        self.assertEqual(first["amount_cents"], 1211)
        second = eng.refund(order_id, "A", 1)
        self.assertEqual(second["amount_cents"], 1211)
        third = eng.refund(order_id, "B", 1)
        self.assertEqual(third["amount_cents"], 3277)
        self.assertEqual(third["cumulative_refund_cents"], 5699)
        self.assertEqual(eng.get_order(order_id)["paid_cents"], 5699)

    def test_refund_qty_capped(self):
        eng = engine()
        order_id = placed_order(eng)
        with self.assertRaises(ValueError):
            eng.refund(order_id, "A", 3)
        eng.refund(order_id, "A", 2)
        with self.assertRaises(ValueError):
            eng.refund(order_id, "A", 1)

    def test_refund_odd_cents_cumulative_rounding(self):
        eng = engine()
        eng.add_to_cart("c1", "E", 3)
        order_id = eng.place_order("c1")
        self.assertEqual(eng.get_order(order_id)["paid_cents"], 1898)
        amounts = [eng.refund(order_id, "E", 1)["amount_cents"]
                   for _ in range(3)]
        self.assertEqual(amounts, [633, 632, 633])
        self.assertEqual(sum(amounts), 1898)

    def test_split_shipment_status_and_overship(self):
        eng = engine()
        order_id = placed_order(eng)
        eng.ship(order_id, {"A": 1})
        self.assertEqual(eng.get_order(order_id)["status"], "partially_shipped")
        with self.assertRaises(ValueError):
            eng.ship(order_id, {"A": 2})
        eng.ship(order_id, {"A": 1, "B": 1})
        self.assertEqual(eng.get_order(order_id)["status"], "shipped")

    def test_refund_bounded_by_parcel(self):
        eng = engine()
        order_id = placed_order(eng)
        parcel_one = eng.ship(order_id, {"A": 1})
        parcel_two = eng.ship(order_id, {"A": 1, "B": 1})
        with self.assertRaises(ValueError):
            eng.refund(order_id, "A", 2, parcel_id=parcel_one)
        result = eng.refund(order_id, "A", 1, parcel_id=parcel_one)
        self.assertEqual(result["amount_cents"], 1211)
        with self.assertRaises(ValueError):
            eng.refund(order_id, "A", 1, parcel_id=parcel_one)
        result = eng.refund(order_id, "A", 1, parcel_id=parcel_two)
        self.assertEqual(result["amount_cents"], 1211)

    def test_refund_uses_promo_snapshot(self):
        eng = stocked_engine()
        eng.add_to_cart("c1", "A", 2)
        order_id = eng.place_order("c1", promo_codes=["BOOKS10"])
        eng.register_promo("BOOKS10", "category_percent",
                           category="books", bps=9000)
        eng.update_price("A", 5000)
        result = eng.refund(order_id, "A", 2)
        self.assertEqual(result["amount_cents"], 2879)

    def test_ship_unknown_sku_rejected(self):
        eng = engine()
        order_id = placed_order(eng)
        with self.assertRaises(ValueError):
            eng.ship(order_id, {"C": 1})


if __name__ == "__main__":
    unittest.main()
