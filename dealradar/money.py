"""One decimal-price boundary for imports, retailer feeds and manual entry."""

from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import re


# Prices are persisted as SQLite INTEGER cents, not floating-point dollars.
MAX_PRICE_CENTS = (1 << 63) - 1
_MAX_PRICE = Decimal(MAX_PRICE_CENTS) / 100
_PRICE = re.compile(
    r"(?:\$\s*|USD\s*)?"
    r"(?P<amount>[+-]?(?:(?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]+)"
    r"(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?)"
    r"(?:\s+USD)?", re.IGNORECASE,
)


def validate_cents(value: object, field: str) -> None:
    if type(value) is not int or not 0 <= value <= MAX_PRICE_CENTS:
        raise ValueError(f"{field} must be integer cents between 0 and {MAX_PRICE_CENTS}")


def price_to_cents(value: object, field: str = "Price") -> int:
    """Parse a complete price; never strip arbitrary text or round binary floats."""
    if isinstance(value, bool) or not isinstance(value, (str, int, float, Decimal)):
        raise ValueError(f"{field} must be a valid price")
    match = _PRICE.fullmatch(str(value).strip())
    if match is None:
        raise ValueError(f"{field} must be a valid price")
    try:
        amount = Decimal(match["amount"].replace(",", ""))
        if not amount.is_finite() or not 0 <= amount <= _MAX_PRICE:
            raise ValueError(f"{field} is outside the supported nonnegative price range")
        return int(amount.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP) * 100)
    except InvalidOperation:
        raise ValueError(f"{field} must be a valid price") from None


def optional_price_to_cents(value: object, field: str = "Price") -> int | None:
    if value is None or (isinstance(value, str) and not value.strip()):
        return None
    return price_to_cents(value, field)
