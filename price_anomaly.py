"""Screen matched PL/DE listings for a possible currency mix-up, offline."""
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal, ROUND_HALF_UP, localcontext
from unicodedata import normalize
import re

from landed_cost import amount, CENT


@dataclass(frozen=True)
class Offer:
    # Use verified, shared ASCII catalog tokens (1–128 characters), not titles.
    # Condition is an exact canonical code, never a raw display label.
    product: str
    variant: str
    condition: str
    units: int
    currency: str
    price: Decimal
    # The source adapter must independently verify all four identity fields
    # for this listing. Equal labels or similar titles are insufficient.
    identity_verified: bool = field(default=False, kw_only=True)


@dataclass(frozen=True)
class CatalogIdentity:
    """An exact identity established from independent catalog evidence.

    Callers must build the catalog separately from untrusted offer labels.
    Membership is not proof of the authenticity of the underlying evidence.
    """
    product: str
    variant: str
    condition: str
    units: int

    def __post_init__(self):
        # Enforce this before a set can collapse True or 1.0 into 1.
        if type(self.units) is not int or self.units <= 0:
            raise ValueError("Catalog pack size must be a positive integer")


@dataclass(frozen=True)
class Comparison:
    reference_pln: Decimal
    difference_pct: Decimal
    possible_currency_mixup: bool


# Whole missing-value markers used by PL, DE and English-language feeds.
# Adapters must still reject any source-specific placeholders before verification.
_MISSING_LABELS = frozenset({
    "", "na", "none", "null", "unknown", "unknownvalue", "missing",
    "unspecified", "notspecified", "notavailable", "notapplicable", "notprovided",
    "brak", "brakdanych", "brakinformacji", "nieznany", "nieznana", "nieznane",
    "unavailable", "notknown", "unknowncondition", "nichtbekannt",
    "nieokreślono", "brakwartości",
    "unbekannt", "nichtverfügbar", "nichtverfuegbar", "keineangabe",
    "keineangaben", "nichtangegeben",
})


# Offline contract: adapters supply canonical catalog tokens, not raw display
# labels, and map the exact verified condition into a closed vocabulary.
_CATALOG_TOKEN = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:/-]{0,127}")
_CONDITIONS = frozenset({
    "new", "used", "used-like-new", "used-very-good", "used-good",
    "used-acceptable", "refurbished", "open-box",
})


def _known_label(value: str) -> bool:
    if not isinstance(value, str):
        return False
    # Normalize only for rejecting missing-value markers, never for matching.
    label = normalize("NFKC", value).casefold()
    # Keep the dots in the abbreviation distinct from a legitimate ND code.
    if "".join(label.split()) in {"n.d.", "n.d"}:
        return False
    return "".join(c for c in label if c.isalnum()) not in _MISSING_LABELS


def compare(pl: Offer, de: Offer, pln_per_eur: Decimal, rate_day: date,
            as_of: date, *,
            verified_catalog: frozenset[CatalogIdentity] | None = None) -> Comparison:
    """Compare gross item prices only. Raise ValueError for unsupported inputs.

    Allow Friday's rate on Monday. The signal requires identical numeric
    amounts and a cheaper PLN listing. A real clearance sale can also match.
    This does not establish a pricing error, market value or delivered savings.
    Require an independently established, exact catalog entry as well as both
    listing attestations. Never populate the catalog from the compared raw
    offer labels or use a permissive fallback when evidence is unavailable.
    """
    if type(rate_day) is not date or type(as_of) is not date or not (
            0 <= (as_of - rate_day).days <= 3):
        raise ValueError("Missing, future or stale rate date")
    if (pl.currency, de.currency) != ("PLN", "EUR"):
        raise ValueError("Expected PLN and EUR respectively")
    if pl.identity_verified is not True or de.identity_verified is not True:
        raise ValueError("Both listings require verified identity")
    for field in ("product", "variant", "condition"):
        value = getattr(pl, field)
        valid = (_known_label(value) and
                 (value in _CONDITIONS if field == "condition" else
                  _CATALOG_TOKEN.fullmatch(value) is not None))
        if not valid or value != getattr(de, field):
            raise ValueError(f"Unknown or different {field}")
    if any(type(o.units) is not int or o.units <= 0 for o in (pl, de)) or pl.units != de.units:
        raise ValueError("Unknown or different pack size")

    identity = CatalogIdentity(pl.product, pl.variant, pl.condition, pl.units)
    if type(verified_catalog) is not frozenset or identity not in verified_catalog:
        raise ValueError("Exact independent catalog evidence required")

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
