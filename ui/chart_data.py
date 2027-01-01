"""Grafiklar uchun ma'lumot: chizish usuliga bog'liq bo'lmagan qism (Plotly va HTML grafiklari uchun umumiy)."""
from __future__ import annotations

from dataclasses import dataclass
from math import ceil, floor, log10

from openinfo.analysis import layout, metric, part_name, profit_bridge, structure, structure_total
from openinfo.i18n import Translator, pick_unit
from openinfo.market import Standing, quarterly
from openinfo.parser import Statement
from openinfo.periods import Period
from openinfo.service import Series

BALANCE_KEYS = {"credit": ("total_assets", "loans_gross_total", "deposits", "equity"),
                "industrial": ("total_assets", "current_assets", "debt", "equity"),
                "insurance": ("total_assets", "net_reserves", "equity")}


@dataclass(frozen=True)
class Part:
    """Tarkibning bitta guruhi: har bir davrdagi summasi va ulushi."""
    slot: int | None  # rang raqami; None - "boshqa"
    label: str
    amounts: list[float]
    shares: list[float]


def result_keys(series: Series) -> list[str]:
    return [k for k in layout(series.current).results if any(metric(s, k) for s in series.statements)]


def bridge_rows(current: Statement, previous: Statement | None, t: Translator) -> list[tuple[str, float, str]] | None:
    """(nomi, summa, turi): turi "total" - boshi va oxiri, "step" - omil ta'siri."""
    steps = profit_bridge(current, previous) if previous else None
    if not steps:
        return None
    return [(t("sec.bridge_start", period=t.period(previous.period)), previous.get("net_profit"), "total"),
            *[(t("part.other") if key == "other" else t.metric(key), value, "step") for key, value in steps],
            (t("sec.bridge_start", period=t.period(current.period)), current.get("net_profit"), "total")]


def dynamics_points(series: Series, key: str, limit: int = 12) -> list[tuple[Period, float]]:
    """Alohida choraklar natijasi; uchtadan kam bo'lsa bo'sh."""
    points = [(p, v) for p, v in quarterly(series.history, key) if p <= series.current.period][-limit:]
    return points if len(points) >= 3 else []


def dynamics_keys(series: Series) -> list[str]:
    keys = dict.fromkeys(("net_profit", *layout(series.current).results))
    return [k for k in keys if dynamics_points(series, k) and any(metric(s, k) for s in series.history)]


def balance_history(series: Series, limit: int = 13) -> tuple[list[Statement], list[str]]:
    """Asosiy qoldiqlar: uzluksiz choraklar va ko'rsatiladigan ko'rsatkichlar (ko'pi bilan to'rtta)."""
    history = _unbroken([s for s in series.history if s.period <= series.current.period and s.get("total_assets")][-limit:])
    keys = [k for k in BALANCE_KEYS[series.current.form.family] if sum(bool(metric(s, k)) for s in history) >= 3][:4]
    return (history, keys) if len(history) >= 3 and keys else ([], [])


def composition(series: Series, side: str, t: Translator) -> tuple[list[Statement], list[Part]]:
    """Aktivlar, mablag' manbalari, daromadlar yoki xarajatlar tarkibi."""
    rows = [(s, parts) for s in series.statements if (parts := structure(s, side))]
    if not rows:
        return [], []
    latest, found = rows[-1][1], []
    for i, (name, _) in enumerate(latest):
        amounts = [dict(parts).get(name, 0.0) for _, parts in rows]
        shares = [v / structure_total(s, side) for v, (s, _) in zip(amounts, rows)]
        if max(shares) >= 0.0005:
            found.append(Part(None if name == "other" else i, t(f"part.{part_name(name, latest)}"), amounts, shares))
    return [s for s, _ in rows], found


def leader_rows(standing: Standing) -> list[tuple[str, str, float, bool]]:
    """(qisqa nom, to'liq nom, summa, shu tashkilotmi)."""
    return [(f"{standing.rank if own else i}. {shorten(name)}", name, value, own) for i, (name, value, own) in enumerate(standing.top, 1)]


def money_ticks(low: float, high: float) -> list[float]:
    low, high = min(low, 0.0), max(high, 0.0)
    span = high - low or 1.0
    power = 10 ** floor(log10(span / 4))
    step = next(m * power for m in (1, 2, 2.5, 5, 10) if m * power >= span / 4)
    return [i * step for i in range(ceil(low / step), floor(high / step) + 1)]


def tick_label(value: float, t: Translator) -> str:
    """O'qdagi belgi: "750 mlrd", "1,5 trln"."""
    if not value:
        return "0"
    scaled = value / pick_unit(value)[0]
    digits = next((d for d in (0, 1, 2) if abs(scaled - round(scaled, d)) < 1e-6), 2)
    return t.money(value, digits, short=True)


def _unbroken(statements: list[Statement]) -> list[Statement]:
    """Oxiridan boshlab uzluksiz choraklar: o'qdagi masofalar bir xil vaqtni bildirsin."""
    start = len(statements) - 1
    while start > 0 and statements[start - 1].period.next_quarter() == statements[start].period:
        start -= 1
    return statements[max(start, 0):] if len(statements) - start >= 3 else statements


def shorten(name: str, width: int = 26) -> str:
    """Tashkiliy shakl va qo'shtirnoqlarsiz qisqa nom."""
    text = " ".join(w for w in name.translate(str.maketrans("", "", '"“”«»<>')).split()
                    if w.upper().strip(".") not in {"AJ", "АJ", "ATB", "АТБ", "AO", "АО", "XAB", "AITB", "ATIB", "QK", "ST", "XATB", "AT", "MCHJ", "АЖ", "МЧЖ"})
    text = text or name
    return text if len(text) <= width else text[: width - 1].rstrip() + "…"
