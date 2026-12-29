"""Semantic mutation testing against the grading suite.

Each mutant is one small meaning-changing edit to the reference engine,
applied in a fresh sandbox and run against the full suite. A mutant is
killed when the suite fails. The report is written to mutation_report.json
with real per-mutant exit codes and timings.
"""

import json
import pathlib
import sys
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from harness import replace_once, run_variant

HERE = pathlib.Path(__file__).resolve().parent

MUTANTS = [
    ("free_shipping_floor_up", "FREE_SHIPPING_FLOOR = 7500", "FREE_SHIPPING_FLOOR = 7501"),
    ("mid_shipping_floor_up", "MID_SHIPPING_FLOOR = 3500", "MID_SHIPPING_FLOOR = 3501"),
    ("mid_shipping_fee_up", "MID_SHIPPING_FEE = 499", "MID_SHIPPING_FEE = 500"),
    ("low_shipping_fee_down", "LOW_SHIPPING_FEE = 899", "LOW_SHIPPING_FEE = 898"),
    ("tax_truncated", "line[\"tax_cents\"] = _round_half_up(line[\"net_cents\"] * line[\"tax_bps\"], 10000)",
     "line[\"tax_cents\"] = line[\"net_cents\"] * line[\"tax_bps\"] // 10000"),
    ("tax_on_gross", "line[\"tax_cents\"] = _round_half_up(line[\"net_cents\"] * line[\"tax_bps\"], 10000)",
     "line[\"tax_cents\"] = _round_half_up(line[\"gross_cents\"] * line[\"tax_bps\"], 10000)"),
    ("category_discount_truncated", "cut = _round_half_up(remaining * promo[\"bps\"], 10000)",
     "cut = remaining * promo[\"bps\"] // 10000"),
    ("threshold_on_gross", "if after_category - threshold_discount >= promo[\"threshold_cents\"]:",
     "if subtotal - threshold_discount >= promo[\"threshold_cents\"]:"),
    ("threshold_strictly_greater", "if after_category - threshold_discount >= promo[\"threshold_cents\"]:",
     "if after_category - threshold_discount > promo[\"threshold_cents\"]:"),
    ("coupon_uncapped", "coupon_discount = min(max(int(coupon_cents), 0), after_category - threshold_discount)",
     "coupon_discount = max(int(coupon_cents), 0)"),
    ("allocation_leftover_first_line", "ranking = sorted(range(len(weights)), key=lambda i: remainders[i], reverse=True)",
     "ranking = list(range(len(weights)))"),
    ("available_ignores_reserved", "return self.stock[sku] - self.reserved[sku]",
     "return self.stock[sku]"),
    ("reservation_expiry_strict", "reservation[\"expires_at\"] <= self.now",
     "reservation[\"expires_at\"] < self.now"),
    ("reserve_ignores_availability", "if qty > self.available(sku):\n                raise ValueError(\"insufficient stock to reserve %s\" % sku)",
     "if qty > self.available(sku) + 1000000:\n                raise ValueError(\"insufficient stock to reserve %s\" % sku)"),
    ("order_ignores_stock", "if qty > self.available(sku) + held.get(sku, 0):",
     "if qty > self.available(sku) + held.get(sku, 0) + 1000000:"),
    ("stock_not_decremented", "self.stock[sku] -= qty", "self.stock[sku] -= 0"),
    ("shipping_not_in_refundable", "entry[\"refundable_cents\"] = line[\"net_cents\"] + line[\"tax_cents\"] + shipping_share",
     "entry[\"refundable_cents\"] = line[\"net_cents\"] + line[\"tax_cents\"]"),
    ("overship_allowed", "if order[\"shipped\"].get(sku, 0) + qty > ordered[sku]:",
     "if order[\"shipped\"].get(sku, 0) + qty > ordered[sku] + 1000000:"),
    ("refund_qty_uncapped", "if line[\"refunded_qty\"] + qty > line[\"qty\"]:",
     "if line[\"refunded_qty\"] + qty > line[\"qty\"] + 1000000:"),
    ("refund_parcel_unbounded", "if already + qty > parcel.get(sku, 0):",
     "if already + qty > parcel.get(sku, 0) + 1000000:"),
    ("refund_per_unit_floor", "target = _round_half_up(\n            line[\"refundable_cents\"] * (line[\"refunded_qty\"] + qty),\n            line[\"qty\"],\n        )",
     "target = (line[\"refundable_cents\"] // line[\"qty\"]) * (line[\"refunded_qty\"] + qty)"),
    ("protection_counts_refunded", "remaining_qty = line[\"qty\"] - line[\"refunded_qty\"]",
     "remaining_qty = line[\"qty\"]"),
    ("protection_baseline_not_moved", "line[\"protection_baseline_cents\"] = current",
     "line[\"protection_baseline_cents\"] = baseline"),
    ("protection_uncapped", "        cap = order[\"paid_cents\"] - order[\"refunded_cents\"] - order[\"protection_cents\"]\n        amount = min(amount, cap)\n        if amount < 0:\n            amount = 0\n        order[\"protection_cents\"] += amount",
     "        if amount < 0:\n            amount = 0\n        order[\"protection_cents\"] += amount"),
    ("callback_replay_not_duplicate", "return {\"duplicate\": True, \"credited_cents\": 0, \"confirmed_cents\": int(amount_cents)}",
     "return {\"duplicate\": False, \"credited_cents\": 0, \"confirmed_cents\": int(amount_cents)}"),
    ("callback_amount_unchecked", "if int(amount_cents) != order[\"paid_cents\"]:",
     "if int(amount_cents) < 0:"),
    ("callback_txn_reuse_allowed", "if seen[\"order_id\"] != order_id or seen[\"amount_cents\"] != int(amount_cents):",
     "if False:"),
    ("empty_cart_shipping_charged", "        if not lines:\n            shipping = 0",
     "        if not lines:\n            shipping = self.LOW_SHIPPING_FEE"),
]


def main():
    started = time.monotonic()
    results = []
    for name, old, new in MUTANTS:
        result = run_variant(patch_name="reference.patch",
                             engine_transform=replace_once(old, new))
        killed = result["exit_code"] != 0
        results.append({
            "mutant": name,
            "killed": killed,
            "exit_code": result["exit_code"],
            "tests_run": result["tests_run"],
            "failure_summary": result["failure_summary"],
        })
        print("%s killed=%s exit=%d %s" % (name, killed, result["exit_code"],
                                           result["failure_summary"] or ""))
    killed_count = sum(1 for item in results if item["killed"])
    report = {
        "mutants_total": len(results),
        "mutants_killed": killed_count,
        "kill_rate": round(killed_count / len(results), 4) if results else 0,
        "results": results,
    }
    (HERE / "mutation_report.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print("mutants=%d killed=%d kill_rate=%.4f seconds=%.3f"
          % (report["mutants_total"], killed_count, report["kill_rate"],
             time.monotonic() - started))
    return 0 if report["kill_rate"] >= 0.85 else 1


if __name__ == "__main__":
    sys.exit(main())
