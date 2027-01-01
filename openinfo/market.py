"""Bozor jamlanmasi: sohadagi barcha tashkilotlar ko'rsatkichlari, o'rin, ulush va mediana.

`data/market/<soha>.json` fayllarini GitHub Actions haftada bir yangilaydi (tools/market_build.py).
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from statistics import median

from . import status
from .analysis import layout, metric, ratio_of
from .parser import Sheet, Statement
from .periods import Period
from .schemas import FORMS

DATA = Path(__file__).resolve().parent.parent / "data" / "market"
SECTOR_FORM = {"bank": "bank", "insurance": "insurance", "jsc": "jsc", "microfinance": "microfinance"}
MIN_PEERS = 5  # bundan kam tashkilot bo'lsa, o'rin va mediana ma'nosiz


def period_key(period: Period) -> str:
    return f"{period.year}Q{period.quarter}"


def parse_key(key: str) -> Period:
    year, quarter = key.split("Q")
    return Period(int(year), int(quarter))


@dataclass
class Member:
    id: int
    name: str
    short: str
    ticker: str
    branch: str  # OKONX bo'yicha tarmoq kodi (faqat AJ)
    periods: dict[str, dict[str, float]] = field(default_factory=dict)
    flags: dict[str, str] = field(default_factory=dict)  # davr -> "partial" | "restored" (history.py)
    inn: str = ""

    def statement(self, period: Period, form: str) -> Statement | None:
        metrics = self.periods.get(period_key(period))
        if not metrics:
            return None
        lines = {line.key: 0.0 for line in FORMS[form].lines} if metrics else {}
        kind = "annual" if period.quarter == 4 else "quarter"
        return Statement(FORMS[form], kind, period, {**lines, **metrics}, Sheet(form, kind))


@dataclass
class Market:
    sector: str
    updated: str
    members: dict[int, Member]

    @property
    def form(self) -> str:
        return SECTOR_FORM[self.sector]

    def history(self, org_id: int) -> list[Statement]:
        member = self.members.get(org_id)
        if not member:
            return []
        found = [member.statement(parse_key(key), self.form) for key in sorted(member.periods)]
        return [s for s in found if s]


def load_market(sector: str, folder: Path = DATA) -> Market | None:
    """Faylda hamma tashkilot turadi, litsenziyasi chaqirib olinganlar shu yerda chiqarib tashlanadi."""
    path = folder / f"{sector}.json"
    if not path.exists():
        return None
    data = json.loads(path.read_text(encoding="utf-8"))
    return Market(sector, data["updated"], {m["id"]: Member(m["id"], m["name"], m["short"], m["ticker"], m["branch"], m["periods"],
                                                           m.get("flags", {}), m.get("inn", ""))
                                           for m in data["members"] if not status.is_closed(m.get("inn"))})


@lru_cache(maxsize=8)
def _loaded(sector: str, modified: tuple[float, float]) -> Market | None:
    return load_market(sector)


def shared_market(sector: str) -> Market | None:
    """Xotirada saqlanadigan jamlanma: fayl yangilansa yoki modul qayta yuklansa, qaytadan o'qiladi."""
    path = DATA / f"{sector}.json"
    return _loaded(sector, (path.stat().st_mtime, status.stamp())) if path.exists() else None


# --- O'rin va ulush ---------------------------------------------------------------

@dataclass(frozen=True)
class Standing:
    """Hajm ko'rsatkichi bo'yicha o'rin."""
    key: str
    value: float
    rank: int
    count: int
    share: float | None
    previous_rank: int | None
    previous_share: float | None
    market_growth: float | None  # bozor jamining o'sishi (ikkala davrda ham hisobot berganlar bo'yicha)
    top: tuple[tuple[str, float, bool], ...]  # (nomi, qiymat, shu tashkilotmi)


@dataclass(frozen=True)
class PeerRatio:
    """Koeffitsiyent bo'yicha soha bilan solishtirish."""
    key: str
    value: float
    median: float
    rank: int  # 1 = eng yaxshi
    count: int
    better_than: float | None  # nechta foiz tashkilotdan yaxshi


@dataclass
class Position:
    scope: str  # "sector" yoki tarmoq kodi
    period: Period
    standings: list[Standing]
    ratios: list[PeerRatio]


def _peers(market: Market, period: Period, current: Statement, org_id: int, branch: str | None) -> dict[int, tuple[str, Statement]]:
    peers = {}
    for member in market.members.values():
        if branch and member.branch != branch or member.id == org_id:
            continue
        statement = member.statement(period, market.form)
        if statement and member.flags.get(period_key(period)) != "partial":
            peers[member.id] = (member.short, statement)
    peers[org_id] = ("", current)
    return peers


def member_flag(market: Market | None, org_id: int, period: Period) -> str | None:
    member = market.members.get(org_id) if market else None
    return member.flags.get(period_key(period)) if member else None


def position(market: Market, current: Statement, previous: Statement | None, org_id: int, name: str,
             branch: str | None = None) -> Position | None:
    now = _peers(market, current.period, current, org_id, branch)
    if len(now) < MIN_PEERS:
        return None
    before = _peers(market, previous.period, previous, org_id, branch) if previous else {}
    standings = [s for key in layout(current).market if (s := _standing(key, now, before, org_id, name))]
    ratios = [r for key in layout(current).peers if (r := _peer_ratio(key, now, org_id))]
    return Position(branch or "sector", current.period, standings, ratios)


def _values(key: str, peers: dict[int, tuple[str, Statement]]) -> dict[int, float]:
    found = {i: metric(s, key) for i, (_, s) in peers.items()}
    return {i: v for i, v in found.items() if v}


def _standing(key: str, now, before, org_id: int, name: str) -> Standing | None:
    values, earlier = _values(key, now), _values(key, before)
    if org_id not in values or len(values) < MIN_PEERS:
        return None
    ordered = sorted(values, key=values.get, reverse=True)
    total = sum(v for v in values.values() if v > 0)
    additive = key != "net_profit"  # foydada zararlar bor: ulush ma'nosiz
    previous_rank = previous_share = None
    if org_id in earlier and len(earlier) >= MIN_PEERS:
        previous_rank = sorted(earlier, key=earlier.get, reverse=True).index(org_id) + 1
        previous_share = earlier[org_id] / sum(v for v in earlier.values() if v > 0) if additive else None
    both = [i for i in values if i in earlier]
    base = sum(earlier[i] for i in both)
    growth = sum(values[i] for i in both) / base - 1 if len(both) >= MIN_PEERS and base > 0 and additive else None
    top = tuple((name if i == org_id else now[i][0], values[i], i == org_id) for i in ordered[:10])
    if org_id not in ordered[:10]:
        top = (*top, (name, values[org_id], True))
    return Standing(key, values[org_id], ordered.index(org_id) + 1, len(ordered),
                    values[org_id] / total if additive and total > 0 and values[org_id] > 0 else None,
                    previous_rank, previous_share, growth, top)


def _peer_ratio(key: str, now, org_id: int) -> PeerRatio | None:
    if org_id not in now:
        return None
    ratio = ratio_of(now[org_id][1], key)
    values = {i: ratio.formula(s) for i, (_, s) in now.items()}
    values = {i: v for i, v in values.items() if v is not None and v != 0}
    if org_id not in values or len(values) < MIN_PEERS:
        return None
    best_first = sorted(values, key=values.get, reverse=ratio.higher_is_better is not False)
    rank = best_first.index(org_id) + 1
    better = (len(values) - rank) / (len(values) - 1) if ratio.higher_is_better is not None else None
    return PeerRatio(key, values[org_id], median(values.values()), rank, len(values), better)


def quarterly(history: list[Statement], key: str) -> list[tuple[Period, float]]:
    """Yil boshidan jamlangan natijani alohida choraklarga ajratish."""
    by_period = {s.period: s for s in history}
    result = []
    for period in sorted(by_period):
        value = metric(by_period[period], key)
        if value is None:
            continue
        if period.quarter > 1:
            before = by_period.get(Period(period.year, period.quarter - 1))
            earlier = metric(before, key) if before else None
            if earlier is None:
                continue
            value -= earlier
        result.append((period, value))
    return result
