import json
import pathlib
import unittest

from helpers import ROOT, WORKSPACE, engine, stocked_engine


class CrossRoundInvariants(unittest.TestCase):
    def test_quote_identity_holds_with_all_discounts(self):
        eng = stocked_engine()
        eng.add_to_cart("c1", "A", 4)
        eng.add_to_cart("c1", "B", 1)
        quote = eng.quote("c1", promo_codes=["BOOKS10", "SPEND35"],
                          coupon_cents=250)
        self.assertEqual(
            quote["total_cents"],
            quote["net_subtotal_cents"] + quote["tax_cents"]
            + quote["shipping_cents"])
        self.assertEqual(
            quote["net_subtotal_cents"],
            quote["subtotal_cents"] - quote["discount_cents"])
        self.assertEqual(
            sum(line["net_cents"] for line in quote["lines"]),
            quote["net_subtotal_cents"])
        self.assertEqual(
            sum(line["discount_cents"] for line in quote["lines"]),
            quote["discount_cents"])

    def test_full_refund_never_exceeds_paid_across_rounds(self):
        eng = stocked_engine()
        eng.add_to_cart("c1", "A", 4)
        eng.add_to_cart("c1", "B", 1)
        order_id = eng.place_order(
            "c1", promo_codes=["BOOKS10", "SPEND35"], coupon_cents=250)
        paid = eng.get_order(order_id)["paid_cents"]
        eng.ship(order_id, {"A": 2})
        eng.ship(order_id, {"A": 2, "B": 1})
        eng.update_price("A", 900)
        protection = eng.claim_price_protection(order_id)
        refunded = eng.refund(order_id, "A", 4)["amount_cents"]
        refunded += eng.refund(order_id, "B", 1)["amount_cents"]
        self.assertLessEqual(protection + refunded, paid)
        self.assertEqual(protection + refunded, paid)

    def test_stock_never_negative_under_contention(self):
        eng = engine()
        for index in range(5):
            cart = "cart-%d" % index
            eng.add_to_cart(cart, "B", 1)
            eng.place_order(cart)
        self.assertEqual(eng.available("B"), 0)
        eng.add_to_cart("late", "B", 1)
        with self.assertRaises(ValueError):
            eng.place_order("late")
        self.assertEqual(eng.available("B"), 0)

    def test_event_log_records_each_round(self):
        eng = engine()
        eng.add_to_cart("c1", "A", 2)
        reservation_id = eng.reserve("c1", ttl_seconds=60)
        order_id = eng.place_order("c1", reservation_id=reservation_id)
        eng.ship(order_id, {"A": 1})
        eng.refund(order_id, "A", 1)
        eng.update_price("A", 900)
        eng.claim_price_protection(order_id)
        eng.record_payment_callback(order_id, "txn-events", 3099)
        kinds = [event["kind"] for event in eng.get_events()]
        for expected in ("reservation_created", "order_placed",
                         "parcel_shipped", "refund_issued",
                         "price_protection_paid", "payment_callback_confirmed"):
            self.assertIn(expected, kinds)
        seqs = [event["seq"] for event in eng.get_events()]
        self.assertEqual(seqs, sorted(seqs))
        self.assertEqual(len(seqs), len(set(seqs)))

    def test_seed_shape_and_determinism(self):
        seed_dir = WORKSPACE / "seed"
        catalog = json.loads((seed_dir / "catalog.json").read_text())
        promos = json.loads((seed_dir / "promos.json").read_text())
        events = (seed_dir / "order_events.jsonl").read_text().strip().splitlines()
        self.assertEqual(len(catalog), 120)
        self.assertEqual(len(promos), 36)
        self.assertEqual(len(events), 800)
        import importlib.util
        spec = importlib.util.spec_from_file_location(
            "generate_seed", seed_dir / "generate_seed.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        rebuilt_catalog, rebuilt_promos, rebuilt_events = module.build()
        self.assertEqual(rebuilt_catalog, catalog)
        self.assertEqual(rebuilt_promos, promos)
        self.assertEqual(len(rebuilt_events), 800)

    def test_seed_catalog_is_orderable(self):
        catalog = json.loads(
            (WORKSPACE / "seed" / "catalog.json").read_text())
        from checkout import CheckoutEngine
        eng = CheckoutEngine(catalog, now=1700000000)
        sku = next(s for s in sorted(catalog) if catalog[s]["stock"] >= 1)
        eng.add_to_cart("seed-cart", sku, 1)
        order_id = eng.place_order("seed-cart")
        order = eng.get_order(order_id)
        self.assertEqual(order["paid_cents"], order["total_cents"])
        self.assertGreater(order["paid_cents"], 0)


if __name__ == "__main__":
    unittest.main()
