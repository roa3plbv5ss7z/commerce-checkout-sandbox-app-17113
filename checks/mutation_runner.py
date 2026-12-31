"""Semantic mutation testing against the grading suite.

Each mutant is one small meaning-changing edit to the reference
implementation, applied in a fresh sandbox and run against the full
offline suite. A mutant is killed when the suite fails. The report
is written to mutation_report.json with real per-mutant exit codes.
"""

import json
import pathlib
import sys
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from harness import replace_in_file, run_variant

HERE = pathlib.Path(__file__).resolve().parent
CHECKOUT = "workspace/checkout/"

MUTANTS = [
    ('free_shipping_floor_up', CHECKOUT + 'shipping_policy.py', 'FREE_SHIPPING_FLOOR = 7500', 'FREE_SHIPPING_FLOOR = 7501'),
    ('mid_shipping_floor_up', CHECKOUT + 'shipping_policy.py', 'MID_SHIPPING_FLOOR = 3500', 'MID_SHIPPING_FLOOR = 3501'),
    ('mid_shipping_fee_up', CHECKOUT + 'shipping_policy.py', 'MID_SHIPPING_FEE = 499', 'MID_SHIPPING_FEE = 500'),
    ('low_shipping_fee_down', CHECKOUT + 'shipping_policy.py', 'LOW_SHIPPING_FEE = 899', 'LOW_SHIPPING_FEE = 898'),
    ('empty_cart_shipping_charged', CHECKOUT + 'shipping_policy.py', '        if line_count <= 0:\n            return 0', '        if line_count <= 0:\n            return self.low_fee'),
    ('tax_truncated', CHECKOUT + 'tax_calculator.py', 'return round_half_up(net_cents * tax_bps, 10000)', 'return net_cents * tax_bps // 10000'),
    ('tax_on_gross', CHECKOUT + 'tax_calculator.py', 'line["tax_cents"] = self.line_tax_cents(\n                line["net_cents"], line["tax_bps"])', 'line["tax_cents"] = self.line_tax_cents(\n                line["gross_cents"], line["tax_bps"])'),
    ('category_discount_truncated', CHECKOUT + 'pricing_promotions.py', 'cut = round_half_up(remaining * promo["bps"], 10000)', 'cut = remaining * promo["bps"] // 10000'),
    ('threshold_on_gross', CHECKOUT + 'pricing_promotions.py', 'if after_category - threshold_discount >= promo["threshold_cents"]:', 'if subtotal - threshold_discount >= promo["threshold_cents"]:'),
    ('threshold_strictly_greater', CHECKOUT + 'pricing_promotions.py', 'if after_category - threshold_discount >= promo["threshold_cents"]:', 'if after_category - threshold_discount > promo["threshold_cents"]:'),
    ('coupon_uncapped', CHECKOUT + 'pricing_promotions.py', 'coupon_discount = min(max(int(coupon_cents), 0),\n                              after_category - threshold_discount)', 'coupon_discount = max(int(coupon_cents), 0)'),
    ('allocation_leftover_first_line', CHECKOUT + 'money_allocation.py', 'ranking = sorted(range(len(cleaned)),\n                     key=lambda i: remainders[i], reverse=True)', 'ranking = list(range(len(cleaned)))'),
    ('available_ignores_reserved', CHECKOUT + 'inventory_reservation.py', 'return self.stock[sku] - self.reserved[sku]', 'return self.stock[sku]'),
    ('reservation_expiry_strict', CHECKOUT + 'inventory_reservation.py', 'record["expires_at"] <= now', 'record["expires_at"] < now'),
    ('reserve_ignores_availability', CHECKOUT + 'inventory_reservation.py', 'if qty > self.available(sku):', 'if qty > self.available(sku) + 1000000:'),
    ('order_ignores_stock', CHECKOUT + 'checkout_orchestrator.py', 'if qty > self.reservations.available(sku) + held.get(sku, 0):', 'if qty > self.reservations.available(sku) + held.get(sku, 0) + 1000000:'),
    ('stock_not_decremented', CHECKOUT + 'engine.py', 'self.reservation_book.decrement_stock(quantities)', 'self.reservation_book.decrement_stock({})'),
    ('shipping_not_in_refundable', CHECKOUT + 'refund_engine.py', 'entry["refundable_cents"] = (line["net_cents"]\n                                         + line["tax_cents"] + share)', 'entry["refundable_cents"] = (line["net_cents"]\n                                         + line["tax_cents"])'),
    ('overship_allowed', CHECKOUT + 'shipping_policy.py', 'if shipped.get(sku, 0) + qty > ordered[sku]:', 'if shipped.get(sku, 0) + qty > ordered[sku] + 1000000:'),
    ('refund_amount_off_by_one', CHECKOUT + 'refund_engine.py', 'return target - line["refunded_cents"]', 'return target - line["refunded_cents"] + 1'),
    ('refund_parcel_unbounded', CHECKOUT + 'engine.py', 'if already + qty > parcel.get(sku, 0):', 'if already + qty > parcel.get(sku, 0) + 1000000:'),
    ('refund_per_unit_floor', CHECKOUT + 'refund_engine.py', '        target = cumulative_share(\n            line["refundable_cents"],\n            line["refunded_qty"] + qty, line["qty"])\n        return target - line["refunded_cents"]', '        return (line["refundable_cents"] // line["qty"]) * qty'),
    ('protection_counts_refunded', CHECKOUT + 'refund_engine.py', 'remaining_qty = line["qty"] - line.get("refunded_qty", 0)', 'remaining_qty = line["qty"]'),
    ('protection_baseline_not_moved', CHECKOUT + 'refund_engine.py', 'line["protection_baseline_cents"] = min(baseline, current)', 'line["protection_baseline_cents"] = baseline'),
    ('protection_uncapped', CHECKOUT + 'engine.py', '        cap = order["paid_cents"] - order["refunded_cents"] - order["protection_cents"]\n        amount = min(amount, cap)\n        if amount < 0:\n            amount = 0\n        order["protection_cents"] += amount', '        if amount < 0:\n            amount = 0\n        order["protection_cents"] += amount'),
    ('refund_uncapped', CHECKOUT + 'engine.py', '        cap = order["paid_cents"] - order["refunded_cents"] - order["protection_cents"]\n        amount = min(amount, cap)\n        if amount < 0:\n            amount = 0\n        line["refunded_qty"] += qty', '        if amount < 0:\n            amount = 0\n        line["refunded_qty"] += qty'),
    ('callback_replay_not_duplicate', CHECKOUT + 'payment_idempotency.py', '"duplicate": True,', '"duplicate": False,'),
    ('callback_replay_credits', CHECKOUT + 'payment_idempotency.py', '            return {\n                "duplicate": True,\n                "credited_cents": 0,', '            return {\n                "duplicate": True,\n                "credited_cents": int(amount_cents),'),
    ('callback_amount_unchecked', CHECKOUT + 'payment_idempotency.py', 'if int(amount_cents) != int(paid_cents):', 'if int(amount_cents) < 0:'),
    ('callback_txn_reuse_allowed', CHECKOUT + 'payment_idempotency.py', '            if (seen["order_id"] != order_id\n                    or seen["amount_cents"] != int(amount_cents)):', '            if False:'),
    ('total_excludes_shipping', CHECKOUT + 'checkout_orchestrator.py', 'result["total_cents"] = (summary["net_subtotal_cents"] + tax_cents\n                                 + shipping_cents)', 'result["total_cents"] = (summary["net_subtotal_cents"] + tax_cents)'),
    ('shipping_on_gross', CHECKOUT + 'checkout_orchestrator.py', 'shipping_cents = self.shipping.fee_cents(\n            summary["net_subtotal_cents"], len(lines))', 'shipping_cents = self.shipping.fee_cents(\n            summary["subtotal_cents"], len(lines))'),
]


def main():
    started = time.monotonic()
    results = []
    for name, relative_path, old, new in MUTANTS:
        result = run_variant(
            patch_name="reference.patch",
            engine_transform=replace_in_file(relative_path, old, new))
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
    return 0 if report["kill_rate"] >= 0.95 else 1


if __name__ == "__main__":
    sys.exit(main())
