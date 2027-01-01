"""Signallar: raqamlardagi e'tiborga loyiq o'zgarish va holatlar.

Har bir qoida `Signal` qaytaradi: og'irligi (good | info | warn | bad), mavzusi va matni.
Chegaralar yo'nalish beradi, rasmiy me'yor emas. Qoida qo'shish uchun matnni
`locales/texts.txt` ga (sig.*), shartni shu fayldagi mos funksiyaga yozish kifoya.
"""
from __future__ import annotations

from dataclasses import dataclass

from .analysis import NEUTRAL_KEYS, change, metric, ratio_of
from .i18n import Translator, ratio_diff
from .market import PeerRatio, Position, quarterly
from .service import Series

ORDER = {"bad": 0, "warn": 1, "good": 2, "info": 3}
# Bahosi signalga aylanadigan koeffitsiyentlar.
RATIO_SIGNALS = {
    "credit": ("equity_share", "liquid_share", "spread", "nim", "cir", "cor", "accrued_share", "foreclosed_share", "roe"),
    "industrial": ("current_ratio", "interest_coverage", "z_score", "debt_equity", "debt_ebit", "operating_margin", "cash_ratio",
                   "wear", "roe"),
    "insurance": ("combined_ratio", "reserve_cover", "equity_share", "premium_equity", "claims_ratio", "current_ratio", "roe"),
}
# Bularning "risk" bahosi jiddiy xavf, qolganlariniki - diqqat.
SEVERE = {"equity_share", "liquid_share", "spread", "current_ratio", "interest_coverage", "z_score", "debt_equity", "reserve_cover"}


@dataclass(frozen=True)
class Signal:
    severity: str
    topic: str  # result | growth | market | balance | profitability | efficiency | quality | stability | liquidity | insurance
    text: str


class _Collector:
    def __init__(self, series: Series, t: Translator):
        self.t, self.series = t, series
        self.now, self.before = series.current, series.previous
        self.items: list[Signal] = []

    def add(self, severity: str, topic: str, key: str, **values) -> None:
        self.items.append(Signal(severity, topic, self.t(f"sig.{key}", **values)))

    def value(self, key: str) -> float:
        return metric(self.now, key) or 0.0

    def share(self, top: str, bottom: str) -> float:
        base = self.value(bottom)
        return self.value(top) / base if base > 0 else 0.0

    def growth(self, key: str) -> float | None:
        return change(self.now, self.before, key).pct

    def ratio(self, key: str) -> tuple[float | None, float | None]:
        formula = ratio_of(self.now, key).formula
        return formula(self.now), formula(self.before) if self.before else None

    def faster(self, a: str, b: str, margin: float = 0.10, floor: float = 0.05) -> dict | None:
        """`a` ko'rsatkichi `b` dan sezilarli tez o'sgan bo'lsa, matn uchun qiymatlar."""
        first, second = self.growth(a), self.growth(b)
        if first is None or second is None or first < floor or first - second < margin:
            return None
        return {"a": self.t.change(first), "b": self.t.change(second)}


def build_signals(series: Series, position: Position | None, t: Translator) -> list[Signal]:
    c = _Collector(series, t)
    _result(c)
    {"credit": _credit, "industrial": _industrial, "insurance": _insurance}[series.current.form.family](c)
    peers = {r.key: r for r in position.ratios} if position else {}
    rated = _ratios(c, peers)
    _capital(c)
    _trends(c)
    if position:
        _market(c, position, rated)
    return sorted(c.items, key=lambda s: ORDER[s.severity])


# --- Umumiy qoidalar ---------------------------------------------------------------

def _result(c: _Collector) -> None:
    profit = change(c.now, c.before, "net_profit")
    if profit.current is None:
        return
    if profit.current < 0:
        c.add("bad", "result", "loss", value=c.t.money(-profit.current))
    elif profit.previous is not None and profit.previous < 0:
        c.add("good", "result", "turned_profit")
    elif profit.pct is not None and abs(profit.pct) >= 0.15:
        c.add("good" if profit.pct > 0 else "warn", "result", "profit_up" if profit.pct > 0 else "profit_down",
              pct=c.t.number(abs(profit.pct) * 100))
    if c.now.period.quarter > 1 and profit.current > 0:
        last = dict(quarterly(c.series.history, "net_profit")).get(c.now.period)
        if last is not None and last < 0:
            c.add("warn", "result", "last_quarter_loss", value=c.t.money(-last))


def _ratios(c: _Collector, peers: dict[str, PeerRatio]) -> set[str]:
    """Yaxshi yoki xavfli bahoga ega koeffitsiyentlar. Qaysilari chiqarilgani qaytariladi."""
    used = set()
    loss = (c.now.get("net_profit") or 0) < 0
    for key in RATIO_SIGNALS[c.now.form.family]:
        ratio, value = ratio_of(c.now, key), c.ratio(key)[0]
        status = ratio.status(value)
        if status in (None, "watch") or key == "roe" and loss:
            continue
        standing = peers[key].better_than if key in peers else None
        if status == "good" and standing is not None and standing <= 0.25:
            continue  # umumiy mo'ljal bo'yicha yaxshi, lekin sohadagi eng pastlaridan
        severe = key in SEVERE and (standing is None or standing < 0.5)
        severity = "good" if status == "good" else "bad" if severe else "warn"
        median = {"median": c.t.ratio_value(peers[key].median, ratio.unit)} if key in peers else {}
        c.add(severity, ratio.group, "ratio_median" if median else "ratio", name=c.t.ratio(key),
              value=c.t.ratio_value(value, ratio.unit), insight=c.t(f"{status}.{key}"), **median)
        used.add(key)
    return used


def _capital(c: _Collector) -> None:
    if c.now.get("equity") is not None and c.value("equity") < 0:
        c.add("bad", "stability", "equity_negative")
    growth = c.growth("equity")
    if growth is not None and growth < -0.10:
        c.add("warn", "stability", "equity_down", pct=c.t.number(-growth * 100))


def _trends(c: _Collector) -> None:
    """Bir necha yil ketma-ket bir tomonga harakat."""
    by_period = {s.period: s for s in c.series.history or c.series.statements}
    for key in ("net_profit", {"credit": "nii", "industrial": "revenue", "insurance": "written_premiums"}[c.now.form.family]):
        values = []
        for step in range(5):
            s = by_period.get(c.now.period.previous_year(step))
            value = metric(s, key) if s else None
            if not value:
                break
            values.append(value)
        for up in (True, False):
            years = 0
            while years + 1 < len(values) and _moved(values[years], values[years + 1], up):
                years += 1
            if years >= 2:
                c.add("good" if up else "warn", "growth", "streak_up" if up else "streak_down", name=c.t.metric(key), years=years)


def _moved(now: float, before: float, up: bool) -> bool:
    step = 0.02 * abs(before)
    return now - before > step if up else before - now > step


def _market(c: _Collector, position: Position, rated: set[str]) -> None:
    for s in position.standings:
        if s.key in NEUTRAL_KEYS:
            continue
        name, own = c.t.metric(s.key), c.growth(s.key)
        moved = (s.previous_rank or s.rank) - s.rank  # musbat: o'rin yaxshilangan
        if abs(moved) < max(1, round(s.count * 0.05)):
            moved = 0
        gap = own - s.market_growth if own is not None and s.market_growth is not None else 0.0
        if abs(gap) < 0.10:
            gap = 0.0
        ranks = {"before": s.previous_rank, "now": s.rank}
        growth = {"own": c.t.change(own), "market": c.t.change(s.market_growth)}
        if moved * gap > 0:
            c.add("good" if gap > 0 else "warn", "market", "pulls_ahead" if gap > 0 else "falls_behind", name=name, **ranks, **growth)
        elif gap:
            c.add("good" if gap > 0 else "info", "market", "outgrow" if gap > 0 else "lag", name=name, **growth)
        elif moved:
            c.add("good" if moved > 0 else "warn", "market", "rank_up" if moved > 0 else "rank_down", name=name, **ranks)
    others = sorted((r for r in position.ratios if r.better_than is not None and r.key not in rated), key=lambda r: r.better_than)
    for r in [r for r in others if r.better_than <= 0.25][:2] + [r for r in reversed(others) if r.better_than >= 0.75][:2]:
        unit = ratio_of(c.now, r.key).unit
        top = r.better_than >= 0.75
        c.add("good" if top else "warn", "market", "top_quartile" if top else "bottom_quartile", name=c.t.ratio(r.key),
              value=c.t.ratio_value(r.value, unit), median=c.t.ratio_value(r.median, unit))


# --- Banklar va mikromoliya -----------------------------------------------------------

def _credit(c: _Collector) -> None:
    t = c.t
    ppop = metric(c.now, "ppop")
    if ppop is not None and ppop < 0:
        c.add("bad", "efficiency", "ppop_negative")
    loans, deposits = c.growth("loans_gross_total"), c.growth("deposits")
    if values := c.faster("loans_gross_total", "deposits", margin=0.15):
        c.add("warn", "liquidity", "loans_vs_deposits", **values)
    if deposits is not None and deposits >= 0.20:
        c.add("good", "liquidity", "deposits_up", pct=t.number(deposits * 100))
    if loans is not None and loans <= -0.05:
        c.add("warn", "growth", "lending_down", pct=t.number(-loans * 100))
    if (values := c.faster("provision_cost", "loans_gross_total", margin=0.50, floor=0.30)) and c.share(
            "provision_cost", "operating_income") > 0.1:
        c.add("warn", "quality", "provisions_jump", **values)
    if (values := c.faster("interest_receivable", "loans_gross_total", margin=0.20)) and c.share(
            "interest_receivable", "loans_gross_total") > 0.02:
        c.add("warn", "quality", "accrued_jump", **values)
    if values := c.faster("opex", "operating_income"):
        c.add("warn", "efficiency", "costs_faster", **values)
    elif values := c.faster("operating_income", "opex"):
        c.add("good", "efficiency", "costs_slower", a=values["b"], b=values["a"])
    repo = c.share("repo_liabilities", "total_liabilities")
    if repo > 0.10:
        c.add("warn", "liquidity", "repo", share=t.number(repo * 100))
    one_off = c.share("other_nonint_income", "operating_income")
    if 0.30 < one_off < 5 and c.value("fee_income"):
        c.add("info", "result", "one_off", share=t.number(one_off * 100))


# --- Aksiyadorlik jamiyatlari ------------------------------------------------------------

def _industrial(c: _Collector) -> None:
    t = c.t
    if values := c.faster("receivables", "revenue", margin=0.20):
        c.add("warn", "liquidity", "receivables_faster", **values)
    if (values := c.faster("inventories", "effective_cogs", margin=0.20)) and c.share("inventories", "total_assets") > 0.05:
        c.add("warn", "efficiency", "inventory_faster", **values)
    cash = c.growth("cash")
    if cash is not None and cash <= -0.40 and c.share("cash", "current_liabilities") < 0.3:
        c.add("warn", "liquidity", "cash_down", name=t.metric("cash"), pct=t.number(-cash * 100))
    now, before = c.ratio("gross_margin")
    if now is not None and before is not None and abs(now - before) >= 0.03:
        c.add("good" if now > before else "warn", "profitability", "margin_up" if now > before else "margin_down",
              value=t.ratio_change(abs(ratio_diff(now, before, "%")), "%").lstrip("+"))
    fx, pbt = metric(c.now, "fx_result") or 0.0, c.value("pbt")
    if fx < 0 and -fx > 0.10 * max(abs(pbt), 1):
        c.add("warn", "result", "fx_loss", value=t.money(-fx))
    elif fx > 0 and pbt > 0 and fx > 0.30 * pbt:
        c.add("info", "result", "fx_gain", share=t.number(fx / pbt * 100))
    debt = c.growth("debt")
    if debt is not None and abs(debt) >= 0.25 and c.share("debt", "total_assets") > 0.03 or debt is not None and debt <= -0.25:
        c.add("warn" if debt > 0 else "good", "stability", "debt_up" if debt > 0 else "debt_down", pct=t.number(abs(debt) * 100))
    if c.value("operating_profit") < 0 < c.value("net_profit"):
        c.add("warn", "result", "noncore_profit")
    working = metric(c.now, "working_capital")
    if working is not None and working < 0:
        c.add("warn", "liquidity", "working_capital", value=t.money(working))
    capex = c.share("capex", "total_assets")
    if capex > 0.25:
        c.add("info", "balance", "capex_phase", share=t.number(capex * 100))
    _overdue(c)


def _overdue(c: _Collector) -> None:
    overdue = c.value("overdue")
    if overdue > 0.01 * max(c.value("total_assets"), 1):
        c.add("warn", "liquidity", "overdue", value=c.t.money(overdue))


# --- Sug'urta ---------------------------------------------------------------------------

def _insurance(c: _Collector) -> None:
    t = c.t
    premiums = c.growth("written_premiums")
    if premiums is not None and abs(premiums) >= 0.15:
        c.add("good" if premiums > 0 else "warn", "growth", "premiums_up" if premiums > 0 else "premiums_down",
              pct=t.number(abs(premiums) * 100))
    if c.value("operating_profit") < 0 < c.value("net_profit"):
        c.add("warn", "insurance", "underwriting_loss")
    if values := c.faster("net_reserves", "written_premiums", margin=0.20):
        c.add("info", "insurance", "reserves_faster", **values)
    now, before = c.ratio("retention")
    if now is not None and before is not None and abs(now - before) >= 0.10:
        c.add("info", "insurance", "retention_up" if now > before else "retention_down",
              value=t.ratio_change(abs(ratio_diff(now, before, "%")), "%").lstrip("+"))
    heavy = c.share("receivables", "total_assets")
    if heavy > 0.35:
        c.add("warn", "liquidity", "receivables_heavy", share=t.number(heavy * 100))
    if values := c.faster("period_expenses", "revenue"):
        c.add("warn", "efficiency", "costs_faster", **values)
    _overdue(c)

