from decimal import Decimal
from pathlib import Path


def to_json(value):
    """Make artifacts JSON-safe; rupee amounts stay exact."""
    if isinstance(value, Decimal):
        return int(value) if value == value.to_integral_value() else str(value)
    if isinstance(value, dict):
        return {k: to_json(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [to_json(v) for v in value]
    if isinstance(value, Path):
        return value.name
    return value
