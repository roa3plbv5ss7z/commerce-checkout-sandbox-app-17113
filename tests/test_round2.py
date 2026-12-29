import unittest

from helpers import engine, stocked_engine


class Round2PromoReservation(unittest.TestCase):
    def test_category_percent(self):
        eng = stocked_engine()
        eng.add_to_cart("c1", "A", 2)
        quote = eng.quote("c1", promo_codes=["BOOKS10"])
        self.assertEqual(quote["category_discount_cents"], 200)
        self.assertEqual(quote["net_subtotal_cents"], 1800)
        self.assertEqual(quote["tax_cents"], 180)
        self.assertEqual(quote["total_cents"], 2879)

    def test_stacking_order_category_then_threshold(self):
        eng = stocked_engine()
        eng.add_to_cart("c1", "A", 4)
        quote = eng.quote("c1", promo_codes=["BOOKS10", "SPEND35"])
        self.assertEqual(quote["category_discount_cents"], 400)
        self.assertEqual(quote["threshold_discount_cents"], 300)
        self.assertEqual(quote["net_subtotal_cents"], 3300)
        self.assertEqual(quote["tax_cents"], 330)
        self.assertEqual(quote["shipping_cents"], 899)
        self.assertEqual(quote["total_cents"], 4529)

    def test_threshold_checked_after_category_discount(self):
        eng = stocked_engine()
        eng.register_promo("SPEND28", "threshold_fixed",
                           threshold_cents=2800, off_cents=200)
        eng.add_to_cart("c1", "A", 3)
        quote = eng.quote("c1", promo_codes=["BOOKS10", "SPEND28"])
        self.assertEqual(quote["threshold_discount_cents"], 0)
        self.assertEqual(quote["net_subtotal_cents"], 2700)

    def test_coupon_applies_after_promos(self):
        eng = stocked_engine()
        eng.add_to_cart("c1", "A", 4)
        quote = eng.quote("c1", promo_codes=["BOOKS10", "SPEND35"],
                          coupon_cents=300)
        self.assertEqual(quote["discount_cents"], 1000)
        self.assertEqual(quote["net_subtotal_cents"], 3000)
        self.assertEqual(quote["tax_cents"], 300)
        self.assertEqual(quote["total_cents"], 4199)

    def test_category_discount_rounds_half_up(self):
        eng = engine()
        eng.register_promo("BOOKS335", "category_percent",
                           category="books", bps=335)
        eng.add_to_cart("c1", "A", 1)
        quote = eng.quote("c1", promo_codes=["BOOKS335"])
        self.assertEqual(quote["category_discount_cents"], 34)

    def test_threshold_exactly_met_applies(self):
        eng = stocked_engine()
        eng.register_promo("SPEND36", "threshold_fixed",
                           threshold_cents=3600, off_cents=300)
        eng.add_to_cart("c1", "A", 4)
        quote = eng.quote("c1", promo_codes=["BOOKS10", "SPEND36"])
        self.assertEqual(quote["threshold_discount_cents"], 300)

    def test_reserve_beyond_stock_rejected(self):
        eng = engine()
        eng.add_to_cart("c1", "B", 6)
        with self.assertRaises(ValueError):
            eng.reserve("c1", ttl_seconds=60)
        self.assertEqual(eng.available("B"), 5)

    def test_reservation_blocks_then_expires(self):
        eng = engine()
        eng.add_to_cart("c1", "B", 5)
        eng.reserve("c1", ttl_seconds=600)
        self.assertEqual(eng.available("B"), 0)
        eng.add_to_cart("c2", "B", 1)
        with self.assertRaises(ValueError):
            eng.place_order("c2")
        eng.advance_time(599)
        self.assertEqual(eng.available("B"), 0)
        eng.advance_time(1)
        self.assertEqual(eng.available("B"), 5)
        order_id = eng.place_order("c2")
        self.assertEqual(eng.get_order(order_id)["status"], "placed")
        self.assertEqual(eng.available("B"), 4)

    def test_reservation_consumed_by_own_order(self):
        eng = engine()
        eng.add_to_cart("c1", "B", 5)
        reservation_id = eng.reserve("c1", ttl_seconds=600)
        order_id = eng.place_order("c1", reservation_id=reservation_id)
        self.assertEqual(eng.available("B"), 0)
        eng.advance_time(3600)
        self.assertEqual(eng.available("B"), 0)
        self.assertEqual(eng.get_order(order_id)["paid_cents"], 15000)

    def test_oversell_rejected_and_stock_unchanged(self):
        eng = engine()
        eng.add_to_cart("c1", "B", 6)
        with self.assertRaises(ValueError):
            eng.place_order("c1")
        self.assertEqual(eng.available("B"), 5)

    def test_order_snapshot_frozen(self):
        eng = stocked_engine()
        eng.add_to_cart("c1", "A", 2)
        order_id = eng.place_order("c1", promo_codes=["BOOKS10"])
        before = eng.get_order(order_id)
        eng.update_price("A", 5000)
        eng.register_promo("BOOKS10", "category_percent",
                           category="books", bps=9000)
        after = eng.get_order(order_id)
        self.assertEqual(before["total_cents"], 2879)
        self.assertEqual(after["total_cents"], 2879)
        self.assertEqual(after["lines"][0]["unit_price_cents"], 1000)
        self.assertEqual(after["lines"][0]["discount_cents"], 200)

    def test_empty_order_rejected(self):
        with self.assertRaises(ValueError):
            engine().place_order("missing")


if __name__ == "__main__":
    unittest.main()
