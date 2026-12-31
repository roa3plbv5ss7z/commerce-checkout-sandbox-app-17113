"""Deterministic synthetic seed for the checkout sandbox.

Fixed seed 17113 rebuilds the same 120 products, 36 promotion rules and
800 order events on every machine. No real customer, product or payment
data is used anywhere; every value below is invented by this generator.
"""

import json
import pathlib
import random

SEED = 17113
CATEGORIES = ["books", "games", "kitchen", "garden", "audio", "fitness"]
TAX_BPS = {"books": 1000, "games": 2000, "kitchen": 800,
           "garden": 800, "audio": 2000, "fitness": 1000}


def build():
    rng = random.Random(SEED)
    catalog = {}
    for index in range(120):
        category = CATEGORIES[index % len(CATEGORIES)]
        sku = "SKU-%03d" % (index + 1)
        catalog[sku] = {
            "price_cents": rng.randrange(199, 19999),
            "category": category,
            "tax_bps": TAX_BPS[category],
            "stock": rng.randrange(0, 80),
        }
    promos = []
    for index in range(36):
        if index % 2 == 0:
            promos.append({
                "code": "CAT%02d" % index,
                "kind": "category_percent",
                "category": CATEGORIES[index % len(CATEGORIES)],
                "bps": rng.choice([500, 1000, 1500, 2000]),
            })
        else:
            promos.append({
                "code": "THR%02d" % index,
                "kind": "threshold_fixed",
                "threshold_cents": rng.choice([3500, 5000, 7500, 10000]),
                "off_cents": rng.choice([300, 500, 800, 1200]),
            })
    skus = sorted(catalog)
    events = []
    clock = 1700000000
    for index in range(800):
        clock += rng.randrange(30, 3600)
        events.append({
            "seq": index + 1,
            "ts": clock,
            "kind": rng.choice(["cart_add", "quote", "reserve",
                                "order_placed", "refund_issued"]),
            "sku": rng.choice(skus),
            "qty": rng.randrange(1, 5),
        })
    return catalog, promos, events


def main():
    here = pathlib.Path(__file__).resolve().parent
    catalog, promos, events = build()
    (here / "catalog.json").write_text(
        json.dumps(catalog, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    (here / "promos.json").write_text(
        json.dumps(promos, indent=1) + "\n", encoding="utf-8")
    with open(here / "order_events.jsonl", "w", encoding="utf-8") as handle:
        for event in events:
            handle.write(json.dumps(event, sort_keys=True) + "\n")
    print("seed written: products=%d promos=%d events=%d"
          % (len(catalog), len(promos), len(events)))


if __name__ == "__main__":
    main()
