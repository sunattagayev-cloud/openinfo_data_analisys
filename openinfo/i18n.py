"""Tarjima va raqamlarni tilga mos yozish.

Barcha matnlar `locales/*.txt` da: har satr "kalit | o'zbekcha | русский | English".
Yangi til qo'shish uchun shu jadvallarga ustun va LANGUAGES ga nom qo'shiladi.
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from .periods import Period

LANGUAGES = {"uz": "O'zbekcha", "ru": "Русский", "en": "English"}
DASH = "–"
# Summalar ming so'mda saqlanadi: (bo'luvchi, birlik kaliti).
UNITS = ((1e9, "trn"), (1e6, "bn"), (1e3, "mn"), (1.0, "th"))
RATIO_DIGITS = 2  # koeffitsiyentlar: verguldan keyin nechta raqam
_ROMAN = {1: "I", 2: "II", 3: "III", 4: "IV"}


LOCALES = Path(__file__).parent / "locales"


def messages() -> dict[str, tuple[str, ...]]:
    """Barcha matnlar. `locales/` dagi fayl tahrirlansa, qaytadan o'qiladi."""
    files = sorted(LOCALES.glob("*.txt"))
    return _read(tuple((path, path.stat().st_mtime_ns) for path in files))


@lru_cache(maxsize=1)
def _read(files: tuple[tuple[Path, int], ...]) -> dict[str, tuple[str, ...]]:
    table: dict[str, tuple[str, ...]] = {}
    for path, _ in files:
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if not line.strip() or line.startswith("#"):
                continue
            key, *texts = line.split(" | ")
            if len(texts) != len(LANGUAGES):
                raise ValueError(f"{path.name}:{number}: {len(LANGUAGES)} ta tarjima kerak, {len(texts)} ta bor")
            if key in table:
                raise ValueError(f"{path.name}:{number}: takroriy kalit {key}")
            table[key] = tuple(texts)
    return table


class Translator:
    def __init__(self, language: str = "uz"):
        self.language = language if language in LANGUAGES else "uz"
        self._index = list(LANGUAGES).index(self.language)
        self._messages = messages()

    def __call__(self, key: str, **values) -> str:
        text = self._messages[key][self._index]
        return text.format(**values) if values else text

    def has(self, key: str) -> bool:
        return key in self._messages

    def metric(self, key: str) -> str:
        return self(f"metric.{key}")

    def ratio(self, key: str) -> str:
        return self(f"ratio.{key}")

    # --- Raqamlar ---

    def number(self, value: float | None, digits: int = 1) -> str:
        if value is None:
            return DASH
        text = f"{abs(value):,.{digits}f}"
        if self.language != "en":
            text = text.replace(",", "\u00a0").replace(".", ",")
        return f"−{text}" if value < 0 and any(c in "123456789" for c in text) else text

    def money(self, value: float | None, digits: int = 1, short: bool = False) -> str:
        """Eng qulay birlikda: trln so'mda 1 dan kichik bo'lsa mlrd, u ham 1 dan kichik bo'lsa mln va hokazo."""
        if value is None:
            return DASH
        divisor, unit = pick_unit(value, digits)
        if unit == "th":
            digits = 0
        return f"{self.number(value / divisor, digits)}\u00a0{self(('short.' if short else 'unit.') + unit)}"

    def percent(self, value: float | None, digits: int = 1) -> str:
        return DASH if value is None else f"{self.number(value * 100, digits)}%"

    def share(self, value: float | None) -> str:
        """Ulush: juda kichik bo'lsa ikki xona aniqlik, "0,0%" ko'rinmasin."""
        return self.percent(value, 2 if value and abs(value) < 0.001 else 1)

    def change(self, value: float | None) -> str:
        """Ishorali foiz: +12,3%. O'n barobardan katta o'sish "×18,8", mingdan kattasi ">×1000" ko'rinishida."""
        if value is not None and value >= 999:
            return f">×{self.number(1000, 0)}"
        if value is not None and value >= 9:
            return f"×{self.number(value + 1)}"
        return DASH if value is None else signed(self.percent(value))

    def ratio_value(self, value: float | None, unit: str) -> str:
        if value is None:
            return DASH
        if unit == "%":
            return self.percent(value, RATIO_DIGITS)
        if unit == "x":
            return self.number(value, RATIO_DIGITS)
        return f"{self.number(value, RATIO_DIGITS)}\u00a0{self('unit.' + unit)}"

    def ratio_change(self, diff: float | None, unit: str) -> str:
        """Farq: `ratio_diff` natijasi."""
        if diff is None:
            return DASH
        if is_flat(diff, unit):
            return "0"
        if unit == "%":
            return signed(f"{self.number(diff * 100, RATIO_DIGITS)}\u00a0{self('unit.pp')}")
        return signed(self.ratio_value(diff, unit))

    # --- Davrlar ---

    def period(self, period: Period) -> str:
        return self(f"period.{period.quarter}", year=period.year)

    def quarter(self, period: Period) -> str:
        """Alohida chorak nomi (jamlangan emas)."""
        name = f"Q{period.quarter}" if self.language == "en" else _ROMAN[period.quarter]
        return self("quarter.short", quarter=name, year=period.year)

    @property
    def separators(self) -> str:
        """Plotly uchun: kasr va minglik ajratuvchilari."""
        return ".," if self.language == "en" else ",\u00a0"


def pick_unit(value: float, digits: int = 1) -> tuple[float, str]:
    """Eng katta mos birlik. 999,96 mlrd "1000,0 mlrd" emas, "1,0 trln" bo'ladi, 960 mlrd esa mlrd da qoladi."""
    for divisor, unit in UNITS:
        if round(abs(value) / divisor, digits + 3) >= 1:
            return divisor, unit
    return UNITS[-1]


def signed(text: str) -> str:
    return text if text.startswith(("−", DASH)) else f"+{text}"


def ratio_diff(now: float | None, before: float | None, unit: str) -> float | None:
    """Ekranda ko'ringan (yaxlitlangan) qiymatlar farqi: jadvaldagi uch raqam bir-biriga mos kelsin."""
    if now is None or before is None:
        return None
    digits = RATIO_DIGITS + 2 * (unit == "%")
    return round(round(now, digits) - round(before, digits), digits)


def is_flat(diff: float, unit: str) -> bool:
    """Yaxlitlanganda nolga teng o'zgarish."""
    return abs(diff) < (0.00005 if unit == "%" else 0.005)
