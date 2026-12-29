"""Raqamlarni o'zbekcha ko'rinishda yozish (vergulli kasr, bo'sh joyli minglik)."""
from __future__ import annotations

# Hisobotlar ming so'mda; (chegara, bo'luvchi, birlik) ming so'm hisobida.
_UNITS = ((1e9, 1e9, "trln so'm"), (1e6, 1e6, "mlrd so'm"), (1e3, 1e3, "mln so'm"), (0, 1, "ming so'm"))
DASH = "–"


def number(value: float | None, digits: int = 1) -> str:
    if value is None:
        return DASH
    text = f"{abs(value):,.{digits}f}".replace(",", " ").replace(".", ",")
    negative = value < 0 and any(c not in "0, " for c in text)
    return f"−{text}" if negative else text


def unit_for(values) -> tuple[float, str]:
    top = max((abs(v) for v in values if v is not None), default=0)
    for limit, divisor, name in _UNITS:
        if top >= limit:
            return divisor, name
    return 1, "ming so'm"


def money(value: float | None, digits: int = 1) -> str:
    if value is None:
        return DASH
    divisor, unit = unit_for([value])
    return f"{number(value / divisor, digits)} {unit}"


def percent(value: float | None, digits: int = 1) -> str:
    return DASH if value is None else f"{number(value * 100, digits)}%"


def signed(text: str) -> str:
    return text if text.startswith(("−", DASH)) else f"+{text}"


def ratio_value(value: float | None, unit: str) -> str:
    if value is None:
        return DASH
    if unit == "%":
        return percent(value)
    if unit == "kun":
        return f"{number(value, 0)} kun"
    return number(value, 2)


def is_flat(diff: float, unit: str) -> bool:
    """Yaxlitlanganda nolga teng o'zgarish."""
    return abs(diff) < {"%": 0.0005, "kun": 0.5}.get(unit, 0.005)


def ratio_change(diff: float | None, unit: str) -> str:
    if diff is None:
        return DASH
    if is_flat(diff, unit):
        return "o'zgarmadi"
    if unit == "%":
        return signed(f"{number(diff * 100, 1)} f.p.")
    if unit == "kun":
        return signed(f"{number(diff, 0)} kun")
    return signed(number(diff, 2))
