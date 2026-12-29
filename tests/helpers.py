import os
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
WORKSPACE = pathlib.Path(os.environ.get("CHECKOUT_WORKSPACE", ROOT / "workspace"))
sys.path.insert(0, str(WORKSPACE))

from checkout import CheckoutEngine  # noqa: E402


def catalog():
    return {
        "A": {"price_cents": 1000, "category": "books", "tax_bps": 1000, "stock": 10},
        "B": {"price_cents": 2500, "category": "games", "tax_bps": 2000, "stock": 5},
        "C": {"price_cents": 499, "category": "books", "tax_bps": 0, "stock": 20},
        "D": {"price_cents": 105, "category": "kitchen", "tax_bps": 1000, "stock": 20},
        "E": {"price_cents": 333, "category": "garden", "tax_bps": 0, "stock": 20},
    }


def engine(now=1700000000):
    return CheckoutEngine(catalog(), now=now)


def stocked_engine():
    eng = engine()
    eng.register_promo("BOOKS10", "category_percent", category="books", bps=1000)
    eng.register_promo("SPEND35", "threshold_fixed", threshold_cents=3500, off_cents=300)
    return eng
