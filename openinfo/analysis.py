"""Hosilaviy ko'rsatkichlar, koeffitsiyentlar, tarkib, foyda ko'prigi va DuPont tahlili.

Bu yerda matn yo'q: nomlar `locales/` dagi tarjimalardan kalit orqali olinadi.
Koeffitsiyent mo'ljallari (`good`, `watch`) umumiy amaliyotdan olingan yo'nalish,
rasmiy me'yor emas. Ularni shu faylning o'zida o'zgartirish mumkin.
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from .parser import Statement


@dataclass(frozen=True)
class Change:
    current: float | None
    previous: float | None

    @property
    def diff(self) -> float | None:
        if self.current is None or self.previous is None:
            return None
        return self.current - self.previous

    @property
    def pct(self) -> float | None:
        """Foizli o'zgarish. Baza yoki natija manfiy bo'lsa foizning ma'nosi yo'q - None."""
        if self.diff is None or self.previous is None or self.previous <= 0 or self.current < 0:
            return None
        return self.diff / self.previous


def change(current: Statement, previous: Statement | None, key: str) -> Change:
    return Change(metric(current, key), metric(previous, key) if previous else None)


# --- Hosilaviy ko'rsatkichlar -------------------------------------------------

def _sum(s: Statement, *keys: str) -> float | None:
    found = [v for v in (metric(s, k) for k in keys) if v is not None]
    return sum(found) if found else None


def _diff(a: float | None, b: float | None) -> float | None:
    return None if a is None or b is None else a - b


def _div(a: float | None, b: float | None) -> float | None:
    return None if a is None or not b or b < 0 else a / b


def _yearly(s: Statement, value: float | None) -> float | None:
    return None if value is None else value * 12 / s.period.months


DERIVED: dict[str, Callable[[Statement], float | None]] = {
    # Bank va mikromoliya
    "deposits": lambda s: _sum(s, "demand_deposits", "savings_deposits", "term_deposits"),
    "liquid_assets": lambda s: _sum(s, "cash", "central_bank", "other_banks"),
    "loans_gross_total": lambda s: _sum(s, "gross_loans", "gross_leasing"),
    # Zaxiraga ajratma yakunlar farqidan olinadi: alohida satr ko'pincha to'liq emas.
    "provision_cost": lambda s: _diff(s.get("nii"), s.get("nii_after")),
    "operating_income": lambda s: _diff(_sum(s, "nii", "nonint_income"), s.get("nonint_expense") or 0),
    "ppop": lambda s: _diff(metric(s, "operating_income"), s.get("opex")),
    "market_funding": lambda s: _sum(s, "borrowings", "due_banks", "due_central_bank", "bonds", "subordinated", "repo_liabilities"),
    "funding": lambda s: _sum(s, "deposits", "market_funding"),
    "earning_assets": lambda s: _sum(s, "net_loans", "net_leasing", "factoring", "investments", "trading", "repo_assets",
                                     "other_banks"),
    "other_nonint_income": lambda s: _diff(s.get("nonint_income"), _sum(s, "fee_income", "fx_income")),
    # Aksiyadorlik jamiyatlari
    "effective_cogs": lambda s: _diff(s.get("revenue"), s.get("gross_profit")),
    "all_taxes": lambda s: _sum(s, "tax", "other_tax"),
    "debt": lambda s: _sum(s, "long_bank_loans", "long_loans", "short_bank_loans", "short_loans", "current_debt_part"),
    "net_debt": lambda s: _diff(metric(s, "debt"), _sum(s, "cash", "short_investments")),
    "working_capital": lambda s: _diff(s.get("current_assets"), s.get("current_liabilities")),
    "ebit": lambda s: _sum(s, "pbt", "interest_cost"),
    "fx_result": lambda s: _diff(s.get("fx_gain"), s.get("fx_loss")),
    "overdue": lambda s: _sum(s, "overdue_receivables", "overdue_payables"),
    # Sug'urta
    "written_premiums": lambda s: _sum(s, "direct_premiums", "accepted_premiums"),
    "net_premiums": lambda s: _diff(metric(s, "written_premiums"), s.get("ceded_premiums") or 0),
    "insurance_investments": lambda s: _sum(s, "cash", "short_investments", "long_investments"),
}


def metric(s: Statement, key: str) -> float | None:
    return DERIVED[key](s) if key in DERIVED else s.get(key)


# --- Koeffitsiyentlar ---------------------------------------------------------

@dataclass(frozen=True)
class Ratio:
    key: str
    group: str  # profitability | efficiency | quality | stability | liquidity | insurance
    unit: str  # % | x | days | years
    formula: Callable[[Statement], float | None]
    higher_is_better: bool | None = None
    good: float | None = None
    watch: float | None = None

    def status(self, value: float | None) -> str | None:
        if value is None or self.good is None or self.watch is None:
            return None
        sign = 1 if self.higher_is_better else -1
        if value * sign >= self.good * sign:
            return "good"
        return "watch" if value * sign >= self.watch * sign else "risk"


def _share(top: str, bottom: str) -> Callable[[Statement], float | None]:
    return lambda s: _div(metric(s, top), metric(s, bottom))


def _yearly_share(top: str, bottom: str) -> Callable[[Statement], float | None]:
    return lambda s: _div(_yearly(s, metric(s, top)), metric(s, bottom))


def _days(balance: str, flow: str) -> Callable[[Statement], float | None]:
    def compute(s: Statement) -> float | None:
        share = _div(metric(s, balance), _yearly(s, metric(s, flow)))
        return None if share is None else share * 365
    return compute


def _loan_yield(s: Statement) -> float | None:
    """Ba'zi banklar kredit foizining katta qismini "boshqa foizli daromad" satriga yozadi: unda daromadlilik past chiqadi."""
    if (s.get("loan_interest") or 0) < 0.65 * (s.get("interest_income") or 0):
        return None
    return _yearly_share("loan_interest", "loans_gross_total")(s)


def _spread(s: Statement) -> float | None:
    return _diff(_loan_yield(s), _yearly_share("interest_expense", "funding")(s))


def _if_any(key: str, formula: Callable[[Statement], float | None]) -> Callable[[Statement], float | None]:
    """Ko'rsatkich hisobotda bo'lmasa (nol yoki manfiy), koeffitsiyent ham ko'rsatilmaydi."""
    return lambda s: formula(s) if (metric(s, key) or 0) > 0 else None


def _interest_coverage(s: Statement) -> float | None:
    return _div(metric(s, "ebit"), s.get("interest_cost"))


def _debt_to_ebit(s: Statement) -> float | None:
    ebit = _yearly(s, metric(s, "ebit"))
    debt = metric(s, "debt")
    return None if not debt or ebit is None or ebit <= 0 else debt / ebit


def _cash_cycle(s: Statement) -> float | None:
    parts = [_days("receivables", "revenue")(s), _days("inventories", "effective_cogs")(s),
             _days("trade_payables", "effective_cogs")(s)]
    return None if None in parts else parts[0] + parts[1] - parts[2]


def _z_score(s: Statement) -> float | None:
    """Altman Z'' (rivojlanayotgan bozorlar, ishlab chiqarishga bog'liq bo'lmagan variant)."""
    assets, liabilities = s.get("total_assets"), s.get("total_liabilities")
    ebit = _yearly(s, metric(s, "ebit"))
    if not assets or not liabilities or ebit is None or metric(s, "working_capital") is None:
        return None
    score = (6.56 * metric(s, "working_capital") + 3.26 * (s.get("retained_earnings") or 0) + 6.72 * ebit) / assets
    return score + 1.05 * min((s.get("equity") or 0) / liabilities, 10)


# Maxraji deyarli nol bo'lgan holatlar: bundan katta qiymat hech narsani anglatmaydi.
_LIMITS = {"%": 10, "x": 200, "days": 3650, "years": 100}


def _r(key, group, unit, formula, better=None, good=None, watch=None) -> Ratio:
    def bounded(s: Statement) -> float | None:
        value = formula(s)
        return None if value is None or abs(value) > _LIMITS[unit] else value
    return Ratio(key, group, unit, bounded, better, good, watch)


_CREDIT = (
    _r("roa", "profitability", "%", _yearly_share("net_profit", "total_assets"), True, 0.015, 0.0),
    _r("roe", "profitability", "%", _yearly_share("net_profit", "equity"), True, 0.12, 0.0),
    _r("nim", "profitability", "%", _yearly_share("nii", "earning_assets"), True, 0.05, 0.025),
    _r("loan_yield", "profitability", "%", _if_any("loan_interest", _loan_yield)),
    _r("funding_cost", "profitability", "%", _yearly_share("interest_expense", "funding"), False),
    _r("spread", "profitability", "%", _spread, True, 0.03, 0.0),
    _r("cir", "efficiency", "%", _share("opex", "operating_income"), False, 0.50, 0.70),
    _r("nonint_share", "efficiency", "%", lambda s: _div(s.get("nonint_income"), _sum(s, "nii", "nonint_income"))),
    _r("staff_share", "efficiency", "%", _share("staff_cost", "opex")),
    _r("cor", "quality", "%", _yearly_share("provision_cost", "loans_gross_total"), False, 0.02, 0.05),
    _r("reserve", "quality", "%", _share("loan_reserve", "loans_gross_total")),
    _r("accrued_share", "quality", "%", _share("interest_receivable", "loans_gross_total"), False, 0.04, 0.08),
    _r("foreclosed_share", "quality", "%", _if_any("other_property", _share("other_property", "total_assets")), False, 0.02, 0.05),
    _r("equity_share", "stability", "%", _share("equity", "total_assets"), True, 0.12, 0.08),
    _r("market_funding_share", "stability", "%", _share("market_funding", "funding"), False),
    _r("liquid_share", "liquidity", "%", _share("liquid_assets", "total_assets"), True, 0.12, 0.06),
    _r("ldr", "liquidity", "%", _if_any("deposits", _share("loans_gross_total", "deposits")), False),
    _r("demand_share", "liquidity", "%", _if_any("deposits", _share("demand_deposits", "deposits"))),
)

_INDUSTRIAL = (
    _r("gross_margin", "profitability", "%", _share("gross_profit", "revenue"), True),
    _r("operating_margin", "profitability", "%", _share("operating_profit", "revenue"), True, 0.10, 0.0),
    _r("net_margin", "profitability", "%", _share("net_profit", "revenue"), True, 0.05, 0.0),
    _r("roa", "profitability", "%", _yearly_share("net_profit", "total_assets"), True, 0.05, 0.0),
    _r("roe", "profitability", "%", _yearly_share("net_profit", "equity"), True, 0.12, 0.0),
    _r("current_ratio", "liquidity", "x", _share("current_assets", "current_liabilities"), True, 1.5, 1.0),
    _r("quick_ratio", "liquidity", "x",
       lambda s: _div(_sum(s, "cash", "short_investments", "receivables"), s.get("current_liabilities")), True, 1.0, 0.7),
    _r("cash_ratio", "liquidity", "x",
       lambda s: _div(_sum(s, "cash", "short_investments"), s.get("current_liabilities")), True, 0.2, 0.1),
    _r("equity_share", "stability", "%", _share("equity", "total_assets"), True, 0.5, 0.3),
    _r("debt_equity", "stability", "x", _share("debt", "equity"), False, 1.0, 2.0),
    _r("debt_ebit", "stability", "years", _debt_to_ebit, False, 3.0, 5.0),
    _r("interest_coverage", "stability", "x", _interest_coverage, True, 3.0, 1.5),
    _r("z_score", "stability", "x", _z_score, True, 2.6, 1.1),
    _r("asset_turnover", "efficiency", "x", _yearly_share("revenue", "total_assets"), True),
    _r("expense_share", "efficiency", "%", _share("period_expenses", "revenue"), False),
    _r("receivable_days", "efficiency", "days", _days("receivables", "revenue"), False),
    _r("inventory_days", "efficiency", "days", _days("inventories", "effective_cogs"), False),
    _r("payable_days", "efficiency", "days", _days("trade_payables", "effective_cogs")),
    _r("cash_cycle", "efficiency", "days", _cash_cycle, False),
    _r("wear", "efficiency", "%", _if_any("fixed_assets_cost", _share("depreciation", "fixed_assets_cost")), False, 0.50, 0.70),
)

_INSURANCE = (
    _r("claims_ratio", "insurance", "%", _share("effective_cogs", "revenue"), False, 0.50, 0.75),
    _r("expense_ratio", "insurance", "%", _share("period_expenses", "revenue"), False, 0.40, 0.70),
    _r("combined_ratio", "insurance", "%",
       lambda s: _div(_sum(s, "effective_cogs", "period_expenses"), s.get("revenue")), False, 0.95, 1.05),
    _r("retention", "insurance", "%", _share("net_premiums", "written_premiums")),
    _r("net_margin", "profitability", "%", _share("net_profit", "revenue"), True, 0.05, 0.0),
    _r("investment_yield", "profitability", "%", _yearly_share("financial_income", "insurance_investments"), True),
    _r("roa", "profitability", "%", _yearly_share("net_profit", "total_assets"), True, 0.03, 0.0),
    _r("roe", "profitability", "%", _yearly_share("net_profit", "equity"), True, 0.12, 0.0),
    _r("reserve_cover", "stability", "x", _share("insurance_investments", "net_reserves"), True, 1.0, 0.8),
    _r("equity_share", "stability", "%", _share("equity", "total_assets"), True, 0.35, 0.20),
    _r("premium_equity", "stability", "x", _yearly_share("net_premiums", "equity"), False, 2.0, 3.0),
    _r("receivables_premiums", "liquidity", "%", _yearly_share("receivables", "written_premiums"), False),
    _r("current_ratio", "liquidity", "x", _share("current_assets", "current_liabilities"), True, 1.5, 1.0),
)

RATIOS: dict[str, tuple[Ratio, ...]] = {"credit": _CREDIT, "industrial": _INDUSTRIAL, "insurance": _INSURANCE}


def ratio_of(s: Statement, key: str) -> Ratio:
    return next(r for r in RATIOS[s.form.family] if r.key == key)


# --- Dashboard tarkibi --------------------------------------------------------

Parts = tuple[tuple[str, tuple[str, ...]], ...]


@dataclass(frozen=True)
class Layout:
    kpis: tuple[str, ...]
    results: tuple[str, ...]
    assets: Parts
    funding: Parts
    income: Parts
    expenses: Parts
    bridge: tuple[tuple[str, int], ...]
    market: tuple[str, ...]  # bozor ulushi va o'rni hisoblanadigan ko'rsatkichlar
    peers: tuple[str, ...]  # soha bilan solishtiriladigan koeffitsiyentlar


LAYOUTS: dict[str, Layout] = {
    "credit": Layout(
        kpis=("net_profit", "nii", "operating_income", "loans_gross_total", "deposits", "total_assets", "equity"),
        results=("nii", "nonint_income", "opex", "provision_cost", "net_profit"),
        assets=(("loans", ("net_loans", "net_leasing", "factoring")), ("liquid", ("cash", "central_bank", "other_banks")),
                ("securities", ("investments", "trading", "repo_assets")),
                ("fixed", ("fixed_assets", "intangibles", "other_property"))),
        funding=(("deposits", ("demand_deposits", "savings_deposits", "term_deposits")),
                 ("borrowings", ("market_funding",)), ("equity", ("equity",))),
        income=(("loan_interest", ("loan_interest",)), ("other_interest", ("other_interest",)), ("fees", ("fee_income",)),
                ("fx", ("fx_income",)), ("other_income", ("other_nonint_income",))),
        expenses=(("interest", ("interest_expense",)), ("provisions", ("provision_cost", "other_provisions")),
                  ("nonint", ("nonint_expense",)), ("opex", ("opex",)), ("tax", ("tax",))),
        bridge=(("nii", 1), ("provision_cost", -1), ("nonint_income", 1), ("nonint_expense", -1), ("opex", -1),
                ("other_provisions", -1), ("tax", -1)),
        market=("total_assets", "loans_gross_total", "deposits", "equity", "net_profit"),
        peers=("roe", "roa", "nim", "cir", "cor", "equity_share", "liquid_share", "reserve"),
    ),
    "industrial": Layout(
        kpis=("revenue", "gross_profit", "operating_profit", "net_profit", "total_assets", "equity", "debt"),
        results=("revenue", "gross_profit", "operating_profit", "pbt", "net_profit"),
        assets=(("fixed", ("fixed_assets", "intangibles")), ("capex", ("capex",)),
                ("investments", ("long_investments", "short_investments")), ("inventories", ("inventories",)),
                ("receivables", ("receivables",)), ("cash", ("cash",))),
        funding=(("equity", ("equity",)), ("long_liabilities", ("long_liabilities",)),
                 ("current_liabilities", ("current_liabilities",))),
        income=(("revenue", ("revenue",)), ("other_income", ("other_income",)), ("financial_income", ("financial_income",))),
        expenses=(("cogs", ("effective_cogs",)), ("selling", ("selling_expenses",)), ("admin", ("admin_expenses",)),
                  ("other_opex", ("other_opex",)), ("financial_expense", ("financial_expense",)), ("tax", ("all_taxes",))),
        bridge=(("revenue", 1), ("effective_cogs", -1), ("period_expenses", -1), ("other_income", 1),
                ("financial_income", 1), ("financial_expense", -1), ("extraordinary", 1), ("all_taxes", -1)),
        market=("revenue", "total_assets", "equity", "net_profit"),
        peers=("gross_margin", "operating_margin", "net_margin", "roe", "current_ratio", "equity_share", "debt_equity",
               "asset_turnover", "receivable_days"),
    ),
    "insurance": Layout(
        kpis=("written_premiums", "revenue", "gross_profit", "net_profit", "net_reserves", "total_assets", "equity"),
        results=("written_premiums", "revenue", "gross_profit", "operating_profit", "net_profit"),
        assets=(("investments", ("long_investments", "short_investments")), ("fixed", ("fixed_assets",)),
                ("receivables", ("receivables",)), ("cash", ("cash",))),
        funding=(("equity", ("equity",)), ("reserves", ("net_reserves",)), ("liabilities", ("total_liabilities",))),
        income=(("revenue", ("revenue",)), ("other_income", ("other_income",)), ("financial_income", ("financial_income",))),
        expenses=(("claims", ("effective_cogs",)), ("admin", ("admin_expenses",)), ("other_period", ("other_period_expenses",)),
                  ("financial_expense", ("financial_expense",)), ("tax", ("all_taxes",))),
        bridge=(("revenue", 1), ("effective_cogs", -1), ("period_expenses", -1), ("other_income", 1),
                ("financial_income", 1), ("financial_expense", -1), ("extraordinary", 1), ("all_taxes", -1)),
        market=("written_premiums", "total_assets", "equity", "net_reserves", "net_profit"),
        peers=("claims_ratio", "expense_ratio", "combined_ratio", "retention", "net_margin", "roe", "equity_share",
               "reserve_cover"),
    ),
}
DERIVED["other_interest"] = lambda s: _diff(s.get("interest_income"), s.get("loan_interest"))
DERIVED["other_period_expenses"] = lambda s: _diff(s.get("period_expenses"), s.get("admin_expenses"))

# O'sishi yomon hisoblanadigan ko'rsatkichlar.
COST_KEYS = {"opex", "interest_expense", "nonint_expense", "provision_cost", "other_provisions", "cogs", "effective_cogs",
             "period_expenses", "financial_expense", "tax", "all_taxes", "ceded_premiums"}
# O'sishi o'z-o'zidan na yaxshi, na yomon.
NEUTRAL_KEYS = {"debt", "net_debt", "total_liabilities", "net_reserves"}


def layout(s: Statement) -> Layout:
    return LAYOUTS[s.form.family]


def structure(s: Statement, side: str) -> list[tuple[str, float]]:
    """Tarkib: aktivlar, mablag' manbalari, daromadlar yoki xarajatlar. Guruhga kirmagan qismi - "other"."""
    parts = [(name, _sum(s, *keys) or 0.0) for name, keys in getattr(layout(s), side)]
    if side in ("income", "expenses"):
        parts = [(name, max(value, 0.0)) for name, value in parts]
        return parts if sum(v for _, v in parts) > 0 else []
    total = s.get("total_assets")
    if not total:
        return []
    rest = total - sum(v for _, v in parts)
    if rest < -0.2 * total:  # satrlar jamidan ancha katta: hisobotdagi jami xato, ulushlar ma'nosiz
        return []
    return [*parts, ("other", rest if rest > total * 0.0005 else 0.0)]


def part_name(name: str, parts: list[tuple[str, float]]) -> str:
    """Kredit foizlari alohida ko'rsatilmagan bo'lsa, qolgani "boshqa" emas, umuman foizli daromad."""
    return "interest_income" if name == "other_interest" and not dict(parts).get("loan_interest") else name


def structure_total(s: Statement, side: str) -> float:
    return sum(v for _, v in structure(s, side)) if side in ("income", "expenses") else s.get("total_assets") or 0.0


def profit_bridge(current: Statement, previous: Statement) -> list[tuple[str, float]] | None:
    """O'tgan yil sof foydasidan joriy sof foydagacha omillar ta'siri.

    Hisobot satrlari yakunga aniq qo'shilmasa, qoldiq "other" deb alohida ko'rsatiladi.
    """
    start, end = previous.get("net_profit"), current.get("net_profit")
    if start is None or end is None:
        return None
    steps: list[tuple[str, float]] = []
    for key, sign in layout(current).bridge:
        diff = (metric(current, key) or 0.0) - (metric(previous, key) or 0.0)
        if diff:
            steps.append((key, sign * diff))
    rest = (end - start) - sum(v for _, v in steps)
    if abs(rest) > 0.01 * max(abs(start), abs(end), 1):
        steps.append(("other", rest))
    return steps


@dataclass(frozen=True)
class DuPont:
    margin: float
    turnover: float
    leverage: float

    @property
    def roe(self) -> float:
        return self.margin * self.turnover * self.leverage


def dupont(s: Statement) -> DuPont | None:
    """ROE = foyda marjasi x aktivlar aylanishi x kapital multiplikatori."""
    base = metric(s, "operating_income" if s.form.family == "credit" else "revenue")
    assets, equity, profit = s.get("total_assets"), s.get("equity"), s.get("net_profit")
    if not base or base <= 0 or not assets or not equity or equity <= 0 or profit is None:
        return None
    result = DuPont(profit / base, _yearly(s, base) / assets, assets / equity)
    return result if abs(result.roe) <= _LIMITS["%"] else None
