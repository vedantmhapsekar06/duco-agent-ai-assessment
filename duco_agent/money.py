"""Exact INR arithmetic and Indian digit grouping."""

from decimal import Decimal, ROUND_HALF_UP

ZERO = Decimal("0.00")
PAISE = Decimal("0.01")


def money(value) -> Decimal:
    """Convert to a Decimal rounded to paise (half-up)."""
    return Decimal(str(value)).quantize(PAISE, rounding=ROUND_HALF_UP)


def format_inr(value, symbol: str = "₹") -> str:
    """Format using the Indian system, e.g. 450000 -> ₹4,50,000."""
    amount = money(value)
    sign = "-" if amount < 0 else ""
    whole, _, paise = f"{abs(amount):.2f}".partition(".")
    if len(whole) > 3:
        head, tail = whole[:-3], whole[-3:]
        groups = []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        groups.insert(0, head)
        whole = ",".join(groups) + "," + tail
    decimals = "" if paise == "00" else f".{paise}"
    return f"{sign}{symbol}{whole}{decimals}"
