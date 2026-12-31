"""Operational reporting views over checkout state.

Reports are read-only projections served through the HTTP report
route for operators inspecting a running service. They never mutate catalog,
cart, order, ledger or event state, and every amount stays in
integer cents so a report can be reconciled against the ledger.
"""

import copy

from checkout.money_allocation import MoneyLedgerView


def catalog_report(catalog):
    categories = {}
    total_stock = 0
    total_value = 0
    for sku in sorted(catalog):
        item = catalog[sku]
        bucket = categories.setdefault(item["category"], {
            "sku_count": 0, "units_on_hand": 0, "inventory_value_cents": 0,
            "min_price_cents": None, "max_price_cents": None,
        })
        bucket["sku_count"] += 1
        bucket["units_on_hand"] += int(item["stock"])
        bucket["inventory_value_cents"] += int(item["stock"]) * int(item["price_cents"])
        price = int(item["price_cents"])
        if bucket["min_price_cents"] is None or price < bucket["min_price_cents"]:
            bucket["min_price_cents"] = price
        if bucket["max_price_cents"] is None or price > bucket["max_price_cents"]:
            bucket["max_price_cents"] = price
        total_stock += int(item["stock"])
        total_value += int(item["stock"]) * price
    return {
        "sku_count": len(catalog),
        "units_on_hand": total_stock,
        "inventory_value_cents": total_value,
        "categories": categories,
    }


def quote_report(quote):
    lines = quote.get("lines", [])
    return {
        "cart_id": quote.get("cart_id"),
        "line_count": len(lines),
        "unit_count": sum(int(line["qty"]) for line in lines),
        "subtotal_cents": int(quote.get("subtotal_cents", 0)),
        "discount_cents": int(quote.get("discount_cents", 0)),
        "net_subtotal_cents": int(quote.get("net_subtotal_cents", 0)),
        "tax_cents": int(quote.get("tax_cents", 0)),
        "shipping_cents": int(quote.get("shipping_cents", 0)),
        "total_cents": int(quote.get("total_cents", 0)),
        "identity_holds": (
            int(quote.get("total_cents", 0))
            == int(quote.get("net_subtotal_cents", 0))
            + int(quote.get("tax_cents", 0))
            + int(quote.get("shipping_cents", 0))),
    }


def order_report(order):
    lines = order.get("lines", [])
    refundable = sum(int(line.get("refundable_cents", 0)) for line in lines)
    return {
        "order_id": order.get("order_id") or order.get("id"),
        "cart_id": order.get("cart_id"),
        "status": order.get("status"),
        "paid_cents": int(order.get("paid_cents", 0)),
        "refunded_cents": int(order.get("refunded_cents", 0)),
        "protection_cents": int(order.get("protection_cents", 0)),
        "headroom_cents": (
            int(order.get("paid_cents", 0))
            - int(order.get("refunded_cents", 0))
            - int(order.get("protection_cents", 0))),
        "refundable_total_cents": refundable,
        "refundable_matches_paid": refundable == int(order.get("paid_cents", 0)),
        "shipped_units": sum(int(qty) for qty in order.get("shipped", {}).values()),
        "ordered_units": sum(int(line["qty"]) for line in lines),
        "parcel_count": len(order.get("parcels", {})),
        "callback_confirmed": bool(order.get("callback_confirmed", False)),
    }


def ledger_report(ledger):
    by_kind = MoneyLedgerView(ledger).total_by_kind()
    by_order = {}
    for entry in ledger:
        kind = entry["kind"]
        amount = int(entry["amount_cents"])
        order_id = entry.get("order_id")
        bucket = by_order.setdefault(order_id, {"entries": 0, "net_cents": 0})
        bucket["entries"] += 1
        if kind in ("refund", "price_protection"):
            bucket["net_cents"] -= amount
        elif kind == "payment_capture":
            bucket["net_cents"] += amount
    return {"entry_count": len(ledger), "by_kind": by_kind, "by_order": by_order}


def event_report(events):
    by_kind = {}
    sequences = []
    for event in events:
        by_kind[event["kind"]] = by_kind.get(event["kind"], 0) + 1
        sequences.append(int(event["seq"]))
    return {
        "event_count": len(events),
        "by_kind": by_kind,
        "first_sequence": sequences[0] if sequences else None,
        "last_sequence": sequences[-1] if sequences else None,
        "sequence_sorted": sequences == sorted(sequences),
        "sequence_unique": len(sequences) == len(set(sequences)),
    }


def reservation_report(reservations):
    by_status = {}
    held_units = 0
    for record in reservations.values():
        status = record.get("status", "unknown")
        by_status[status] = by_status.get(status, 0) + 1
        if status == "active":
            held_units += sum(int(qty) for qty in record.get("items", {}).values())
    return {
        "reservation_count": len(reservations),
        "by_status": by_status,
        "active_held_units": held_units,
    }


def build_runtime_report(catalog, quote_lines, ledger, events):
    quote = {
        "cart_id": "probe",
        "lines": copy.deepcopy(quote_lines),
        "subtotal_cents": sum(int(line["gross_cents"]) for line in quote_lines),
        "discount_cents": sum(int(line["discount_cents"]) for line in quote_lines),
        "net_subtotal_cents": sum(int(line["net_cents"]) for line in quote_lines),
        "tax_cents": sum(int(line["tax_cents"]) for line in quote_lines),
        "shipping_cents": 0,
    }
    quote["total_cents"] = (
        quote["net_subtotal_cents"] + quote["tax_cents"] + quote["shipping_cents"])
    return {
        "catalog": catalog_report(catalog),
        "quote": quote_report(quote),
        "ledger": ledger_report(ledger),
        "events": event_report(events),
    }
