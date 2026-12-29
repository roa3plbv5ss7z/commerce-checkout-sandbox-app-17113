import unittest

from helpers import engine


class Round1Pricing(unittest.TestCase):
    def test_tax_and_mid_shipping(self):
        eng = engine()
        eng.add_to_cart("c1", "A", 2)
        eng.add_to_cart("c1", "B", 1)
        quote = eng.quote("c1")
        self.assertEqual(quote["subtotal_cents"], 4500)
        self.assertEqual(quote["tax_cents"], 700)
        self.assertEqual(quote["shipping_cents"], 499)
        self.assertEqual(quote["total_cents"], 5699)

    def test_coupon_allocation_largest_remainder(self):
        eng = engine()
        eng.add_to_cart("c1", "A", 2)
        eng.add_to_cart("c1", "B", 1)
        quote = eng.quote("c1", coupon_cents=500)
        lines = {line["sku"]: line for line in quote["lines"]}
        self.assertEqual(lines["A"]["discount_cents"], 222)
        self.assertEqual(lines["B"]["discount_cents"], 278)
        self.assertEqual(lines["A"]["tax_cents"], 178)
        self.assertEqual(lines["B"]["tax_cents"], 444)
        self.assertEqual(quote["net_subtotal_cents"], 4000)
        self.assertEqual(quote["total_cents"], 5121)

    def test_free_shipping_boundary(self):
        eng = engine()
        eng.add_to_cart("c1", "B", 3)
        quote = eng.quote("c1")
        self.assertEqual(quote["shipping_cents"], 0)
        self.assertEqual(quote["tax_cents"], 1500)
        self.assertEqual(quote["total_cents"], 9000)

    def test_mid_shipping_floor_boundary(self):
        eng = engine()
        eng.add_to_cart("c1", "A", 1)
        eng.add_to_cart("c1", "B", 1)
        quote = eng.quote("c1")
        self.assertEqual(quote["net_subtotal_cents"], 3500)
        self.assertEqual(quote["shipping_cents"], 499)
        self.assertEqual(quote["tax_cents"], 600)
        self.assertEqual(quote["total_cents"], 4599)

    def test_small_cart_low_shipping(self):
        eng = engine()
        eng.add_to_cart("c1", "C", 1)
        quote = eng.quote("c1")
        self.assertEqual(quote["tax_cents"], 0)
        self.assertEqual(quote["shipping_cents"], 899)
        self.assertEqual(quote["total_cents"], 1398)

    def test_tax_rounds_half_up(self):
        eng = engine()
        eng.add_to_cart("c1", "D", 1)
        quote = eng.quote("c1")
        self.assertEqual(quote["tax_cents"], 11)
        self.assertEqual(quote["total_cents"], 1015)

    def test_empty_cart_is_zero(self):
        quote = engine().quote("missing")
        self.assertEqual(quote["total_cents"], 0)
        self.assertEqual(quote["shipping_cents"], 0)
        self.assertEqual(quote["lines"], [])

    def test_coupon_capped_at_subtotal(self):
        eng = engine()
        eng.add_to_cart("c1", "C", 1)
        quote = eng.quote("c1", coupon_cents=100000)
        self.assertEqual(quote["coupon_discount_cents"], 499)
        self.assertEqual(quote["net_subtotal_cents"], 0)
        self.assertEqual(quote["total_cents"], 899)

    def test_invalid_inputs(self):
        eng = engine()
        with self.assertRaises(KeyError):
            eng.add_to_cart("c1", "NOPE", 1)
        with self.assertRaises(ValueError):
            eng.add_to_cart("c1", "A", 0)
        with self.assertRaises(ValueError):
            eng.add_to_cart("c1", "A", -2)


if __name__ == "__main__":
    unittest.main()
