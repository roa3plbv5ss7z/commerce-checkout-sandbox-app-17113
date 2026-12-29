import unittest

from helpers import engine


def placed_two_a(eng):
    eng.add_to_cart("c1", "A", 2)
    return eng.place_order("c1")


class Round4ProtectionCallback(unittest.TestCase):
    def test_price_protection_and_repeat_claim(self):
        eng = engine()
        order_id = placed_two_a(eng)
        self.assertEqual(eng.get_order(order_id)["paid_cents"], 3099)
        self.assertEqual(eng.claim_price_protection(order_id), 0)
        eng.update_price("A", 800)
        self.assertEqual(eng.claim_price_protection(order_id), 400)
        self.assertEqual(eng.claim_price_protection(order_id), 0)
        eng.update_price("A", 700)
        self.assertEqual(eng.claim_price_protection(order_id), 200)
        self.assertEqual(eng.get_order(order_id)["protection_cents"], 600)

    def test_protection_excludes_refunded_units(self):
        eng = engine()
        order_id = placed_two_a(eng)
        refund = eng.refund(order_id, "A", 1)
        self.assertEqual(refund["amount_cents"], 1550)
        eng.update_price("A", 800)
        self.assertEqual(eng.claim_price_protection(order_id), 200)

    def test_refund_and_protection_share_paid_cap(self):
        eng = engine()
        order_id = placed_two_a(eng)
        eng.update_price("A", 700)
        self.assertEqual(eng.claim_price_protection(order_id), 600)
        refund = eng.refund(order_id, "A", 2)
        self.assertEqual(refund["amount_cents"], 2499)
        order = eng.get_order(order_id)
        self.assertEqual(order["refunded_cents"] + order["protection_cents"],
                         order["paid_cents"])

    def test_protection_alone_capped_at_paid(self):
        eng = engine()
        eng.add_to_cart("c1", "A", 2)
        order_id = eng.place_order("c1", coupon_cents=1900)
        self.assertEqual(eng.get_order(order_id)["paid_cents"], 1009)
        eng.update_price("A", 0)
        self.assertEqual(eng.claim_price_protection(order_id), 1009)

    def test_callback_replay_is_idempotent(self):
        eng = engine()
        order_id = placed_two_a(eng)
        first = eng.record_payment_callback(order_id, "txn-1", 3099)
        self.assertFalse(first["duplicate"])
        self.assertEqual(first["credited_cents"], 0)
        replay = eng.record_payment_callback(order_id, "txn-1", 3099)
        self.assertTrue(replay["duplicate"])
        self.assertEqual(replay["credited_cents"], 0)
        order = eng.get_order(order_id)
        self.assertTrue(order["callback_confirmed"])
        self.assertEqual(order["paid_cents"], 3099)
        captures = [e for e in eng.ledger if e["kind"] == "payment_capture"]
        self.assertEqual(len(captures), 1)

    def test_callback_amount_mismatch_rejected(self):
        eng = engine()
        order_id = placed_two_a(eng)
        with self.assertRaises(ValueError):
            eng.record_payment_callback(order_id, "txn-2", 3000)
        self.assertFalse(eng.get_order(order_id)["callback_confirmed"])

    def test_callback_txn_cannot_move_between_orders(self):
        eng = engine()
        first_order = placed_two_a(eng)
        eng.add_to_cart("c2", "A", 2)
        second_order = eng.place_order("c2")
        eng.record_payment_callback(first_order, "txn-3", 3099)
        with self.assertRaises(ValueError):
            eng.record_payment_callback(second_order, "txn-3", 3099)

    def test_callback_after_refund_confirms_original_paid(self):
        eng = engine()
        order_id = placed_two_a(eng)
        eng.refund(order_id, "A", 1)
        result = eng.record_payment_callback(order_id, "txn-4", 3099)
        self.assertFalse(result["duplicate"])


if __name__ == "__main__":
    unittest.main()
