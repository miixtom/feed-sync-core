"""Screen matched PL/DE listings for a possible currency mix-up, offline."""
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, ROUND_HALF_UP, localcontext

from landed_cost import amount, CENT


@dataclass(frozen=True)
class Offer:
    # Use verified, shared catalog identifiers, never inferred title similarity.
    product: str
    variant: str
    condition: str
    units: int
    currency: str
    price: Decimal


@dataclass(frozen=True)
class Comparison:
    reference_pln: Decimal
    difference_pct: Decimal
    possible_currency_mixup: bool


def compare(pl: Offer, de: Offer, pln_per_eur: Decimal, rate_day: date,
            as_of: date) -> Comparison:
    """Compare gross item prices only. Raise ValueError for unsupported inputs.

    Allow Friday's rate on Monday. The signal requires identical numeric
    amounts and a cheaper PLN listing. A real clearance sale can also match.
    This does not establish a pricing error, market value or delivered savings.
    """
    if type(rate_day) is not date or type(as_of) is not date or not (
            0 <= (as_of - rate_day).days <= 3):
        raise ValueError("Missing, future or stale rate date")
    if (pl.currency, de.currency) != ("PLN", "EUR"):
        raise ValueError("Expected PLN and EUR respectively")
    for field in ("product", "variant", "condition"):
        value = getattr(pl, field)
        if not isinstance(value, str) or not value.strip() or value != getattr(de, field):
            raise ValueError(f"Unknown or different {field}")
    if any(type(o.units) is not int or o.units <= 0 for o in (pl, de)) or pl.units != de.units:
        raise ValueError("Unknown or different pack size")

    with localcontext() as ctx:
        ctx.prec = 40
        local, foreign, rate = map(amount, (pl.price, de.price, pln_per_eur))
        if not local or not foreign or not rate:
            raise ValueError("Prices and rate must be positive")
        if any(p != p.quantize(CENT) for p in (local, foreign)):
            raise ValueError("Prices require whole cents")
        if rate != rate.quantize(Decimal("0.00000001")):
            raise ValueError("Rate requires at most eight decimal places")
        converted = foreign * rate
        reference = converted.quantize(CENT, rounding=ROUND_HALF_UP)
        if not reference:
            raise ValueError("Reference below currency precision")
        gap = (converted - local) * 100 / converted
        return Comparison(reference, gap.quantize(CENT, rounding=ROUND_HALF_UP),
                          local == foreign and local < reference)
