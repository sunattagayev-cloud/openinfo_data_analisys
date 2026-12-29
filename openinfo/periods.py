"""Hisobot qaysi davrga tegishli ekanini aniqlash.

`reporting_year` maydoni ishonchli emas: ba'zi tashkilotlar u yerga hisobot
topshirilgan sanani yozadi, eski hisobotlarda esa u bo'sh. Shuning uchun chorak
`quarter_no` kodidan olinadi, yil esa e'lon qilingan sana bilan tekshiriladi:
davr e'lon qilingan kundan keyin tugashi mumkin emas.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

from .config import QUARTER_CODES

_QUARTER_END = {1: (3, 31), 2: (6, 30), 3: (9, 30), 4: (12, 31)}
_ROMAN = {1: "I chorak", 2: "I yarim yillik", 3: "9 oylik", 4: "yil yakuni"}


@dataclass(frozen=True, order=True)
class Period:
    year: int
    quarter: int = 4  # 4 = to'liq yil

    @property
    def months(self) -> int:
        return self.quarter * 3

    @property
    def end(self) -> date:
        return date(self.year, *_QUARTER_END[self.quarter])

    @property
    def label(self) -> str:
        return f"{self.year}-yil" if self.quarter == 4 else f"{self.year}-yil {_ROMAN[self.quarter]}"

    def previous_year(self, n: int = 1) -> "Period":
        return Period(self.year - n, self.quarter)


def parse_date(value: str | None) -> date | None:
    try:
        return date.fromisoformat((value or "")[:10])
    except ValueError:
        return None


def detect_period(row: dict, kind: str) -> Period | None:
    published = parse_date(row.get("pub_date")) or parse_date(row.get("created_at"))
    reporting = parse_date(row.get("reporting_year"))
    anchor = reporting or published
    if anchor is None:
        return None

    if kind == "annual":
        quarter = 4
    else:
        quarter = QUARTER_CODES.get(str(row.get("quarter_no") or "").strip())
        if quarter is None:  # notanish kod: davr oxirini sanadan taxmin qilamiz
            quarter = max(1, (anchor - timedelta(days=20)).month // 3)

    period = Period(anchor.year, quarter)
    if published:
        while period.end > published + timedelta(days=3):
            period = Period(period.year - 1, quarter)
    return period
