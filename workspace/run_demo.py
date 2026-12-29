"""Offline smoke demo: load the seed and price one synthetic cart."""

import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from checkout import CheckoutEngine


def main():
    seed_dir = pathlib.Path(__file__).resolve().parent / "seed"
    catalog = json.loads((seed_dir / "catalog.json").read_text(encoding="utf-8"))
    in_stock = [sku for sku in sorted(catalog) if catalog[sku]["stock"] >= 2][:2]
    engine = CheckoutEngine(catalog, now=1700000000)
    for sku in in_stock:
        engine.add_to_cart("demo-cart", sku, 2)
    quote = engine.quote("demo-cart")
    print("products=%d demo_lines=%d subtotal_cents=%d tax_cents=%d "
          "shipping_cents=%d total_cents=%d"
          % (len(catalog), len(quote["lines"]), quote["subtotal_cents"],
             quote["tax_cents"], quote["shipping_cents"], quote["total_cents"]))


if __name__ == "__main__":
    main()
