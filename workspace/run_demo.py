"""Smoke demo: load the fixture catalog and price one synthetic cart."""

import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from checkout import CheckoutEngine


def catalog_path():
    here = pathlib.Path(__file__).resolve()
    candidates = [
        here.parents[1] / "fixtures" / "catalog.json",
        pathlib.Path("/app/fixtures/catalog.json"),
        pathlib.Path.cwd() / "fixtures" / "catalog.json",
    ]
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    return candidates[0]


def main():
    catalog = json.loads(catalog_path().read_text(encoding="utf-8"))
    in_stock = [sku for sku in sorted(catalog) if catalog[sku]["stock"] >= 2][:2]
    engine = CheckoutEngine(catalog, now=1700000000)
    report = engine.report()
    for sku in in_stock:
        engine.add_to_cart("smoke-cart", sku, 2)
    quote = engine.quote("smoke-cart")
    print("products=%d demo_lines=%d subtotal_cents=%d tax_cents=%d "
          "shipping_cents=%d total_cents=%d report_skus=%d health=%s"
          % (len(catalog), len(quote["lines"]), quote["subtotal_cents"],
             quote["tax_cents"], quote["shipping_cents"],
             quote["total_cents"], report["catalog"]["sku_count"],
             engine.health_status()["status"]))


if __name__ == "__main__":
    main()
