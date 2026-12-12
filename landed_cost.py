"""Conservative landed-cost limits, with no claims about real delivery."""
from decimal import Decimal, InvalidOperation, ROUND_FLOOR

CENT = Decimal("0.01")

def amount(value):
    if isinstance(value, bool) or value is None:
        raise ValueError("Invalid amount")
    try:
        x = Decimal(str(value))
    except (InvalidOperation, ValueError):
        raise ValueError("Invalid amount") from None
    if not x.is_finite() or x < 0 or x > Decimal("100000000"):
        raise ValueError("Invalid amount")
    return x

def floor_cent(value):
    return value.quantize(CENT, rounding=ROUND_FLOOR)

def shipping_limit(price, reference, discount_pct=50, fixed_cost=0):
    """Same currency throughout. None if even zero shipping fails."""
    p, r, d, f = map(amount, (price, reference, discount_pct, fixed_cost))
    if r <= 0 or d >= 100:
        raise ValueError("Invalid reference or threshold")
    budget = floor_cent(r * (1 - d / 100)) - p - f
    return floor_cent(budget) if budget >= 0 else None

def foreign_shipping_limit(price_eur, verified_reference_pln, rate_pln_per_eur,
                           discount_pct=50, fx_buffer_pct=2, fixed_cost_pln=0):
    """Maximum EUR delivery cost under a conservative PLN budget.
    Requires comparable PLN reference and supplied exchange rate.
    Does not imply shipping to Poland is possible.
    """
    p, r, rate, d, buffer, fixed = map(amount, (
        price_eur, verified_reference_pln, rate_pln_per_eur,
        discount_pct, fx_buffer_pct, fixed_cost_pln))
    if not rate or not r or d >= 100 or buffer > 100:
        raise ValueError("Invalid reference, rate or threshold")
    cap = floor_cent(r * (1 - d / 100)) - fixed
    budget = cap / (rate * (1 + buffer / 100)) - p
    return floor_cent(budget) if budget >= 0 else None


def purchase_limit(shipping, reference, discount_pct=50, fixed_cost=0):
    """Maximum positive product price given shipping in the same currency."""
    # Price and shipping enter the landed cost symmetrically.
    limit = shipping_limit(shipping, reference, discount_pct, fixed_cost)
    return limit if limit else None


def foreign_purchase_limit(shipping_eur, verified_reference_pln, rate_pln_per_eur,
                           discount_pct=50, fx_buffer_pct=2, fixed_cost_pln=0):
    """Hypothetical maximum positive EUR price, not proof of delivery to PL."""
    limit = foreign_shipping_limit(shipping_eur, verified_reference_pln, rate_pln_per_eur,
                                   discount_pct, fx_buffer_pct, fixed_cost_pln)
    return limit if limit else None
