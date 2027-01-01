"""Raqamlardan matnli tahlil: asosiy xulosa va bo'limlar bo'yicha qisqa fikrlar."""
from __future__ import annotations

from dataclasses import dataclass, field
from math import log

from .analysis import RATIOS, Change, change, dupont, layout, metric, part_name, profit_bridge, ratio_of, structure, structure_total
from .i18n import Translator, signed
from .market import Position, quarterly
from .parser import Statement
from .periods import Period
from .service import Notice, Series


@dataclass
class Narrative:
    headline: str
    summary: list[str]  # har bo'limdan eng muhim fikrlar
    results: list[str]
    balance: list[str]
    market: list[str]
    ratios: list[str]
    warnings: list[str]  # hisobot topilmagan, balans chala va hokazo
    mismatches: list[str]  # tuzatib bo'lmagan ichki nomuvofiqliklar
    corrections: dict[Period, list[str]] = field(default_factory=dict)  # avtomatik tuzatilgan xatolar


def build_narrative(series: Series, position: Position | None, t: Translator) -> Narrative:
    market = _market(series, position, t) if position else []
    results, balance = _results(series, t), _balance(series, t)
    summary = [results[:1], _drivers(series, t), balance[:1], market[:1], _roe(series, t)]
    return Narrative(_headline(series, t), [text for part in summary for text in part], results, balance, market,
                     _ratios(series, t), [notice_text(n, t) for n in series.notices], _mismatches(series, t),
                     {s.period: texts for s in reversed(series.statements) if (texts := _corrections(s, t))})


def lower_first(text: str) -> str:
    return text if len(text) > 1 and text[1].isupper() else text[:1].lower() + text[1:]


# --- O'zgarish haqida gap --------------------------------------------------------------

def sentence(t: Translator, key: str, ch: Change) -> str | None:
    if ch.current is None:
        return None
    name, now, before = t.metric(key), t.money(ch.current), t.money(ch.previous)
    if ch.previous is None:
        return t("say.value", name=name, now=now)
    if ch.pct is None:
        return t("say.value_before", name=name, now=now, before=before)
    if abs(ch.pct) < 0.005:
        return t("say.flat", name=name, now=now)
    if ch.pct >= 1:
        return t("say.times", name=name, times=t.number(ch.current / ch.previous), now=now, before=before)
    return t("say.up" if ch.pct > 0 else "say.down", name=name, pct=t.number(abs(ch.pct) * 100), now=now, before=before)


def profit_sentence(t: Translator, ch: Change) -> str:
    if ch.current is None:
        return t("say.no_profit")
    now, before = ch.current, ch.previous
    if now >= 0 and (before is None or before >= 0):
        return sentence(t, "net_profit", ch)
    values = {"now": t.money(abs(now)), "before": t.money(abs(before or 0))}
    if now >= 0:
        return t("say.loss_to_profit", **values)
    if before is None or before == 0:
        return t("say.loss", **values)
    if before > 0:
        return t("say.profit_to_loss", **values)
    return t("say.loss_smaller" if now > before else "say.loss_bigger", **values)


def _headline(series: Series, t: Translator) -> str:
    text = profit_sentence(t, change(series.current, series.previous, "net_profit"))
    return t("say.headline", period=t.period(series.current.period), text=lower_first(text), full=text)


def _changes(series: Series, t: Translator, keys: tuple[str, ...]) -> list[str]:
    texts = (sentence(t, key, change(series.current, series.previous, key)) for key in keys if metric(series.current, key))
    return [text for text in texts if text]


# --- Natija -------------------------------------------------------------------------------

def _results(series: Series, t: Translator) -> list[str]:
    current = series.current
    main = [key for key in layout(current).results if key not in ("net_profit", "pbt")][:3]
    texts = _changes(series, t, tuple(main))
    texts += _drivers(series, t)
    texts += [text for side in ("income", "expenses") if (text := _biggest(series, side, t))]
    if current.period.quarter > 1 and current.kind == "quarter":
        alone = dict(quarterly(series.history, "net_profit"))
        now, before = alone.get(current.period), alone.get(current.period.previous_year())
        if now is not None and before is not None:
            texts.append(t("say.last_quarter", now=t.money(now), before=t.money(before)))
    texts += _average_growth(series, t, main[0])
    return texts


def _drivers(series: Series, t: Translator) -> list[str]:
    """Sof foydani eng ko'p oshirgan va kamaytirgan omillar."""
    if not series.previous:
        return []
    steps = [step for step in profit_bridge(series.current, series.previous) or [] if step[0] != "other"]
    texts = []
    for sign, pick, key in ((1, max, "up"), (-1, min, "down")):
        best = pick(steps, key=lambda s: s[1], default=None)
        if best and best[1] * sign > 0:
            texts.append(t(f"say.bridge_{key}", name=lower_first(t.metric(best[0])), value=signed(t.money(best[1]))))
    return texts


def _average_growth(series: Series, t: Translator, key: str) -> list[str]:
    first, last = metric(series.statements[0], key), metric(series.current, key)
    years = series.current.period.year - series.statements[0].period.year
    if years < 2 or not first or not last or first <= 0 or last <= 0:
        return []
    rate = (last / first) ** (1 / years) - 1
    return [t("say.cagr_up" if rate >= 0 else "say.cagr_down", name=t.metric(key), years=years, pct=t.number(abs(rate) * 100))]


def _biggest(series: Series, side: str, t: Translator) -> str | None:
    """Tarkibdagi eng katta guruh va uning bir yil avvalgi ulushi."""
    parts = [p for p in structure(series.current, side) if p[0] != "other"]
    if not parts or max(v for _, v in parts) <= 0:
        return None
    name, value = max(parts, key=lambda p: p[1])
    before = dict(structure(series.previous, side)) if series.previous else {}
    was = t("say.was", before=t.percent(before[name] / structure_total(series.previous, side))) if before.get(name) else ""
    return t(f"say.biggest_{side}", name=lower_first(t(f"part.{part_name(name, parts)}")), share=t.percent(value / structure_total(series.current, side)),
             was=was)


# --- Balans ---------------------------------------------------------------------------------

_BALANCE_KEYS = {
    "credit": ("total_assets", "loans_gross_total", "deposits", "equity"),
    "industrial": ("total_assets", "current_assets", "debt", "equity"),
    "insurance": ("total_assets", "insurance_investments", "net_reserves", "equity"),
}


def _balance(series: Series, t: Translator) -> list[str]:
    current = series.current
    texts = _changes(series, t, tuple(k for k in _BALANCE_KEYS[current.form.family] if t.has(f"metric.{k}")))
    assets = dict(structure(current, "assets"))
    if assets and assets["other"] > 0.7 * structure_total(current, "assets"):
        texts.append(t("say.no_assets_detail"))
        return texts
    return texts + [text for side in ("assets", "funding") if (text := _biggest(series, side, t))]


# --- Bozor ---------------------------------------------------------------------------------

def _market(series: Series, position: Position, t: Translator) -> list[str]:
    texts = []
    for s in position.standings[:3]:
        share = t("say.market_share", share=t.share(s.share)) if s.share is not None else ""
        was = t("say.market_was", rank=s.previous_rank) if s.previous_rank and s.previous_rank != s.rank else ""
        texts.append(t("say.market_rank", name=t.metric(s.key), count=s.count, rank=s.rank, share=share, was=was))
    for s in position.standings[:2]:
        own = change(series.current, series.previous, s.key).pct
        if own is not None and s.market_growth is not None:
            texts.append(t("say.market_growth", name=t.metric(s.key), own=t.change(own), market=t.change(s.market_growth)))
    rated = sorted((r for r in position.ratios if r.better_than is not None), key=lambda r: -r.better_than)

    def listed(ratios) -> str:
        return "; ".join(t("say.market_item", name=lower_first(t.ratio(r.key)), value=t.ratio_value(r.value, unit),
                           median=t.ratio_value(r.median, unit)) for r in ratios for unit in [ratio_of(series.current, r.key).unit])

    if best := [r for r in rated if r.better_than > 0.5][:2]:
        texts.append(t("say.market_best", names=listed(best)))
    if worst := [r for r in reversed(rated) if r.better_than < 0.5][:2]:
        texts.append(t("say.market_worst", names=listed(worst)))
    return texts


# --- Koeffitsiyentlar ------------------------------------------------------------------------

def _ratios(series: Series, t: Translator) -> list[str]:
    current, previous = series.current, series.previous
    texts = _roe(series, t)
    for ratio in RATIOS[current.form.family]:
        value = ratio.formula(current)
        status = ratio.status(value)
        if status is None:
            continue
        earlier = ratio.formula(previous) if previous else None
        was = t("say.was", before=t.ratio_value(earlier, ratio.unit)) if earlier is not None else ""
        texts.append(t("say.ratio", name=t.ratio(ratio.key), value=t.ratio_value(value, ratio.unit), was=was,
                       insight=t(f"{status}.{ratio.key}")))
    return texts


def _roe(series: Series, t: Translator) -> list[str]:
    now, before = dupont(series.current), dupont(series.previous) if series.previous else None
    if not now or not before or abs(now.roe - before.roe) < 0.01:
        return []
    return [t("say.dupont", before=t.ratio_value(before.roe, "%"), now=t.ratio_value(now.roe, "%"), factor=t(f"dupont.{_driver(now, before)}"))]


def _driver(now, before) -> str:
    """ROE o'zgarishida eng katta ulushga ega omil."""
    if now.margin * before.margin <= 0:
        return "margin"  # foydadan zararga yoki aksincha
    ratios = {k: getattr(now, k) / getattr(before, k) if getattr(before, k) else 0.0 for k in ("margin", "turnover", "leverage")}
    # Ishorasi o'zgargan omil (masalan, daromad yoki kapital manfiyga o'tgan) eng kuchlisi.
    return max(ratios, key=lambda k: abs(log(ratios[k])) if ratios[k] > 0 else float("inf"))


# --- Ma'lumot sifati ---------------------------------------------------------------------------

def _mismatches(series: Series, t: Translator) -> list[str]:
    texts = []
    for s in (series.current, series.previous):
        for m in s.broken if s else []:
            name = line_name(s, m.section, m.code, t)
            gap = abs(m.value - m.expected)
            if name and gap > 0.05 * max(abs(m.value), abs(m.expected)):
                texts.append(t("warn.broken", name=f"{t.period(s.period)}, {lower_first(name)}", gap=t.money(gap)))
    return texts


def notice_text(notice: Notice, t: Translator) -> str:
    return t(notice.key, **{k: t.period(v) if isinstance(v, Period) else t.money(v) for k, v in notice.values.items()})


def line_name(s: Statement, section: str, code: str, t: Translator) -> str | None:
    """Ko'rsatkichning tarjimasi; hisobotning ikkinchi darajali satri bo'lsa None."""
    for line in s.form.lines:
        if line.code == code and (line.kind == "stock") == (section == "balance"):
            return t.metric(line.key)
    return None


def _corrections(s: Statement, t: Translator) -> list[str]:
    texts, minor = [], 0
    for fix in s.fixes:
        name = line_name(s, fix.section, fix.code, t) if fix.code else t(f"fix.section.{fix.section}")
        old, new = _distinct(fix.old, fix.new, t)
        text = t(f"fix.{fix.kind}", name=name, old=old, new=new) if name else None
        if text is None or text in texts:
            minor += text is None
        else:
            texts.append(text)
    return texts + ([t("fix.minor", count=minor)] if minor else [])


def _distinct(old: float, new: float, t: Translator) -> tuple[str, str]:
    """Ikki yaqin summa yaxlitlanganda bir xil ko'rinib qolmasin."""
    for digits in (1, 2, 3):
        texts = t.money(old, digits), t.money(new, digits)
        if texts[0] != texts[1]:
            break
    return texts
