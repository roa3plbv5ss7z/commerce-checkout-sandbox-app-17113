"""Behavior matrix: nop fails, both solutions pass, controls fail.

Writes the four real logs beside this script and exits 0 only when
every variant matches its expectation. Live integration tests skip
in this offline matrix because the harness strips live variables;
they run for real in the compose verify service.
"""

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from harness import replace_in_file, replace_once, run_variant

HERE = pathlib.Path(__file__).resolve().parent
CHECKOUT = "workspace/checkout/"

CONTROLS = [
    ("promo_order_reversed",
     "threshold tested against gross subtotal instead of after-category",
     replace_in_file(
         CHECKOUT + "pricing_promotions.py",
         'if after_category - threshold_discount >= promo["threshold_cents"]:',
         'if subtotal - threshold_discount >= promo["threshold_cents"]:')),
    ("reservation_never_expires",
     "expiry comparison disabled so held stock never returns",
     replace_in_file(
         CHECKOUT + "inventory_reservation.py",
         'if record["status"] == "active" and record["expires_at"] <= now:',
         'if record["status"] == "active" and record["expires_at"] < 0:')),
    ("refund_uncapped",
     "shared refund and protection cap removed from refund path",
     replace_once(
         '        cap = order["paid_cents"] - order["refunded_cents"] - order["protection_cents"]\n        amount = min(amount, cap)\n        if amount < 0:\n            amount = 0\n        line["refunded_qty"] += qty',
         '        if amount < 0:\n            amount = 0\n        line["refunded_qty"] += qty')),
    ("callback_replay_credits",
     "replayed callback credits the paid amount a second time",
     replace_in_file(
         CHECKOUT + "payment_idempotency.py",
         '            return {\n                "duplicate": True,\n                "credited_cents": 0,',
         '            return {\n                "duplicate": True,\n                "credited_cents": int(amount_cents),')),
    ("tax_truncated",
     "tax rounded down instead of half up",
     replace_in_file(
         CHECKOUT + "tax_calculator.py",
         "return round_half_up(net_cents * tax_bps, 10000)",
         "return net_cents * tax_bps // 10000")),
]


def describe(name, result, expect_pass):
    verdict = "PASS" if result["exit_code"] == 0 else "FAIL"
    expected = "PASS" if expect_pass else "FAIL"
    ok = verdict == expected
    line = ("%s: exit=%d tests=%d result=%s expected=%s %s"
            % (name, result["exit_code"], result["tests_run"], verdict,
               expected, result["failure_summary"] or ""))
    print("%s seconds=%.3f" % (name, result["seconds"]))
    return ok, line


def main():
    all_ok = True
    nop = run_variant()
    ok, line = describe("nop", nop, expect_pass=False)
    all_ok = all_ok and ok
    (HERE / "nop_check.out").write_text(
        line + "\n" + nop["output_tail"] + "\n", encoding="utf-8")
    print(line)
    oracle = run_variant(patch_name="reference.patch")
    ok, line = describe("oracle", oracle, expect_pass=True)
    all_ok = all_ok and ok
    (HERE / "oracle_check.out").write_text(
        line + "\n" + oracle["output_tail"] + "\n", encoding="utf-8")
    print(line)
    alt = run_variant(patch_name="alt_impl.patch")
    ok, line = describe("alt_impl", alt, expect_pass=True)
    all_ok = all_ok and ok
    (HERE / "alt_check.out").write_text(
        line + "\n" + alt["output_tail"] + "\n", encoding="utf-8")
    print(line)
    control_lines = []
    for name, description, transform in CONTROLS:
        result = run_variant(patch_name="reference.patch",
                             engine_transform=transform)
        ok, line = describe("control:" + name, result, expect_pass=False)
        all_ok = all_ok and ok
        control_lines.append(line + " | " + description)
        print(control_lines[-1])
    (HERE / "anti_cheat_controls.out").write_text(
        "\n".join(control_lines) + "\n", encoding="utf-8")
    print("matrix_ok=%s" % str(all_ok).lower())
    return 0 if all_ok else 1


if __name__ == "__main__":
    sys.exit(main())
