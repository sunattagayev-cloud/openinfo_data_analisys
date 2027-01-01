"""Faoliyati tugatilgan tashkilotlar tahlilga kiritilmaydi: na ro'yxatga, na bozor o'rni, ulush va medianaga.

1. Litsenziyasi chaqirib olinganlar `data/closed.csv` da: STIR, sana va rasmiy manba. Yangi satr qo'shilsa,
   ikkala variantda ham hisobga olinadi (jamlanmani qayta yig'ish shart emas).
2. Litsenziyali sohalarda uzoq vaqt hisobot bermayotganlar ham chiqariladi: amaldagi bank yoki sug'urtalovchi
   har chorakda hisobot topshiradi. Aksiyadorlik jamiyatlariga bu qoida qo'llanmaydi, ularga litsenziya kerak emas.
"""
from __future__ import annotations

import csv
import re
from collections import Counter
from dataclasses import dataclass
from datetime import date
from functools import lru_cache
from pathlib import Path

from .i18n import Translator
from .periods import Period

FILE = Path(__file__).resolve().parent.parent / "data" / "closed.csv"
LICENSED = ("bank", "insurance", "microfinance")
SILENT_QUARTERS = 6  # shuncha chorakdan ko'p orqada qolgan tashkilot ishlamayapti deb olinadi


@dataclass(frozen=True)
class Closed:
    inn: str
    name: str
    sector: str
    date: date
    source: str

    def note(self, t: Translator) -> str:
        return t("pick.closed", name=self.name, date=self.date.strftime("%d.%m.%Y"))


def closed() -> dict[str, Closed]:
    return _read(stamp())


def stamp() -> float:
    """Ro'yxat o'zgarganini bildiradi: keshlar shunga qarab yangilanadi."""
    return FILE.stat().st_mtime


@lru_cache(maxsize=2)
def _read(modified: float) -> dict[str, Closed]:
    with FILE.open(encoding="utf-8-sig", newline="") as file:
        rows = [{key: (value or "").strip() for key, value in row.items() if key} for row in csv.DictReader(file)]
    return {r["stir"]: Closed(r["stir"], r["nomi"], r["soha"], date.fromisoformat(r["sana"]), r["manba"]) for r in rows if r["stir"]}


def is_closed(inn) -> bool:
    return str(inn or "") in closed()


def find_closed(text: str) -> Closed | None:
    """Qidirilgan nom yoki STIR litsenziyasi chaqirilgan tashkilotnikimi."""
    words = _plain(text).split()
    if len("".join(words)) < 4:
        return None
    return next((c for c in closed().values() if text.strip() == c.inn or all(w in _plain(c.name) for w in words)), None)


def _plain(text: str) -> str:
    return re.sub(r"[\"“”«»()]", "", re.sub(r"[‘’ʻʼ`´]", "'", text)).lower()


def silent(sector: str, latest: dict[int, Period]) -> set[int]:
    """Litsenziyali sohada hisobot berishni to'xtatganlar. `latest` - har bir tashkilotning oxirgi davri."""
    if sector not in LICENSED or not latest:
        return set()
    counts = Counter(latest.values())
    newest = max(p for p, n in counts.items() if n >= min(3, max(counts.values())))  # bitta xato sana me'yor bo'lib qolmasin
    return {org for org, period in latest.items() if _index(newest) - _index(period) > SILENT_QUARTERS}


def _index(period: Period) -> int:
    return period.year * 4 + period.quarter
