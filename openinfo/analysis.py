"""Ko'rsatkichlar o'zgarishi, koeffitsiyentlar, foyda ko'prigi va ma'lumot sifati tekshiruvi.

Koeffitsiyentlar uchun mo'ljallar (`good`, `watch`) umumiy amaliyotdan olingan
yo'nalish, rasmiy me'yor emas. Ularni shu faylning o'zida o'zgartirish mumkin.
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from .formatting import money
from .parser import Statement

Values = Callable[[str], float | None]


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
    found = [v for v in (s.get(k) for k in keys) if v is not None]
    return sum(found) if found else None


def _diff(a: float | None, b: float | None) -> float | None:
    return None if a is None or b is None else a - b


def _div(a: float | None, b: float | None) -> float | None:
    return None if a is None or not b or b < 0 else a / b


DERIVED: dict[str, Callable[[Statement], float | None]] = {
    "deposits": lambda s: _sum(s, "demand_deposits", "savings_deposits", "term_deposits"),
    "liquid_assets": lambda s: _sum(s, "cash", "central_bank", "other_banks"),
    "loans_gross_total": lambda s: _sum(s, "gross_loans", "gross_leasing"),
    # Zaxiraga ajratma: hisobotdagi yakunlar farqidan, chunki alohida satr doim to'liq emas.
    "provision_cost": lambda s: _diff(s.get("nii"), s.get("nii_after")),
    "bank_income": lambda s: _diff(_sum(s, "nii", "nonint_income"), s.get("nonint_expense") or 0),
    # Tannarx ham yakunlardan: tushum - yalpi foyda.
    "effective_cogs": lambda s: _diff(s.get("revenue"), s.get("gross_profit")),
    "all_taxes": lambda s: _sum(s, "tax", "other_tax"),
    "debt": lambda s: _sum(s, "long_bank_loans", "long_loans", "short_bank_loans", "short_loans", "current_debt_part"),
    "written_premiums": lambda s: _sum(s, "direct_premiums", "accepted_premiums"),
    "insurance_investments": lambda s: _sum(s, "cash", "short_investments", "long_investments"),
    "all_liabilities": lambda s: _sum(s, "total_liabilities", "net_reserves"),
}

DERIVED_LABELS = {
    "deposits": "Depozitlar",
    "liquid_assets": "Likvid aktivlar",
    "loans_gross_total": "Kredit va lizing portfeli, brutto",
    "provision_cost": "Zaxiraga ajratmalar",
    "debt": "Kredit va qarzlar",
    "written_premiums": "Yozilgan sug'urta mukofotlari",
}


def metric(s: Statement, key: str) -> float | None:
    return DERIVED[key](s) if key in DERIVED else s.get(key)


def label(s: Statement, key: str) -> str:
    if key in DERIVED_LABELS:
        return DERIVED_LABELS[key]
    return next((line.label for line in s.form.lines if line.key == key), key)


# --- Koeffitsiyentlar ---------------------------------------------------------

@dataclass(frozen=True)
class Ratio:
    key: str
    group: str
    label: str
    unit: str  # % | x | kun
    formula: Callable[[Statement], float | None]
    hint: str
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


def _yearly(s: Statement, value: float | None) -> float | None:
    return None if value is None else value * 12 / s.period.months


def _m(key: str) -> Callable[[Statement], float | None]:
    return lambda s: metric(s, key)


def _share(top: str, bottom: str) -> Callable[[Statement], float | None]:
    return lambda s: _div(metric(s, top), metric(s, bottom))


def _yearly_share(top: str, bottom: str) -> Callable[[Statement], float | None]:
    return lambda s: _div(_yearly(s, metric(s, top)), metric(s, bottom))


def _days(balance: str, flow: str) -> Callable[[Statement], float | None]:
    def compute(s: Statement) -> float | None:
        share = _div(metric(s, balance), _yearly(s, metric(s, flow)))
        return None if share is None else share * 365
    return compute


def _interest_coverage(s: Statement) -> float | None:
    interest = s.get("interest_cost")
    return _div(None if s.get("pbt") is None or interest is None else s.get("pbt") + interest, interest)


_ROA = Ratio("roa", "Rentabellik", "Aktivlar rentabelligi (ROA)", "%", _yearly_share("net_profit", "total_assets"),
             "Yillik hisobdagi sof foyda / davr oxiridagi aktivlar", True, 0.015, 0.0)
_ROE = Ratio("roe", "Rentabellik", "Kapital rentabelligi (ROE)", "%", _yearly_share("net_profit", "equity"),
             "Yillik hisobdagi sof foyda / davr oxiridagi o'z kapitali", True, 0.12, 0.0)

_CREDIT = (
    _ROA, _ROE,
    Ratio("nim", "Rentabellik", "Sof foizli marja", "%", _yearly_share("nii", "total_assets"),
          "Yillik hisobdagi sof foizli daromad / jami aktivlar", True),
    Ratio("cir", "Samaradorlik", "Xarajat / daromad (CIR)", "%", _share("opex", "bank_income"),
          "Operatsion xarajatlar / (sof foizli + sof foizsiz daromad)", False, 0.50, 0.70),
    Ratio("cor", "Kredit sifati", "Risk qiymati (CoR)", "%", _yearly_share("provision_cost", "loans_gross_total"),
          "Yillik hisobdagi zaxiraga ajratmalar / brutto kredit portfeli", False, 0.02, 0.05),
    Ratio("reserve", "Kredit sifati", "Zaxira darajasi", "%", _share("loan_reserve", "loans_gross_total"),
          "Kredit yo'qotishlari zaxirasi / brutto kredit portfeli"),
    Ratio("equity_share", "Barqarorlik", "Kapital / aktivlar", "%", _share("equity", "total_assets"),
          "O'z kapitali / jami aktivlar", True, 0.12, 0.08),
    Ratio("liquid_share", "Likvidlik", "Likvid aktivlar ulushi", "%", _share("liquid_assets", "total_assets"),
          "Naqd pul va banklardagi mablag'lar / jami aktivlar", True, 0.12, 0.06),
    Ratio("ldr", "Likvidlik", "Kreditlar / depozitlar", "%", _share("loans_gross_total", "deposits"),
          "Brutto kredit portfeli / depozitlar"),
)

_INDUSTRIAL = (
    Ratio("gross_margin", "Rentabellik", "Yalpi marja", "%", _share("gross_profit", "revenue"),
          "Yalpi foyda / sof tushum", True),
    Ratio("operating_margin", "Rentabellik", "Operatsion marja", "%", _share("operating_profit", "revenue"),
          "Asosiy faoliyat foydasi / sof tushum", True, 0.10, 0.0),
    Ratio("net_margin", "Rentabellik", "Sof foyda marjasi", "%", _share("net_profit", "revenue"),
          "Sof foyda / sof tushum", True, 0.05, 0.0),
    Ratio("roa", "Rentabellik", "Aktivlar rentabelligi (ROA)", "%", _ROA.formula, _ROA.hint, True, 0.05, 0.0),
    _ROE,
    Ratio("current_ratio", "Likvidlik", "Joriy likvidlik", "x", _share("current_assets", "current_liabilities"),
          "Joriy aktivlar / joriy majburiyatlar", True, 1.5, 1.0),
    Ratio("quick_ratio", "Likvidlik", "Tez likvidlik", "x",
          lambda s: _div(_sum(s, "cash", "short_investments", "receivables"), s.get("current_liabilities")),
          "(Pul + qisqa investitsiya + debitorlik) / joriy majburiyatlar", True, 1.0, 0.7),
    Ratio("cash_ratio", "Likvidlik", "Mutlaq likvidlik", "x",
          lambda s: _div(_sum(s, "cash", "short_investments"), s.get("current_liabilities")),
          "(Pul + qisqa investitsiya) / joriy majburiyatlar", True, 0.2, 0.1),
    Ratio("equity_share", "Barqarorlik", "Avtonomiya koeffitsiyenti", "%", _share("equity", "total_assets"),
          "O'z kapitali / jami aktivlar", True, 0.5, 0.3),
    Ratio("debt_equity", "Barqarorlik", "Kredit va qarzlar / kapital", "x", _share("debt", "equity"),
          "Bank kreditlari va qarzlar / o'z kapitali", False, 1.0, 2.0),
    Ratio("interest_coverage", "Barqarorlik", "Foizlarni qoplash", "x", _interest_coverage,
          "(Soliqqacha foyda + foiz xarajatlari) / foiz xarajatlari", True, 3.0, 1.5),
    Ratio("asset_turnover", "Samaradorlik", "Aktivlar aylanishi", "x", _yearly_share("revenue", "total_assets"),
          "Yillik hisobdagi tushum / jami aktivlar", True),
    Ratio("receivable_days", "Samaradorlik", "Debitorlik aylanish davri", "kun", _days("receivables", "revenue"),
          "Debitorlik qarzi / kunlik tushum", False),
    Ratio("inventory_days", "Samaradorlik", "Zaxiralar aylanish davri", "kun", _days("inventories", "effective_cogs"),
          "Tovar-moddiy zaxiralar / kunlik tannarx", False),
)

_INSURANCE = (
    Ratio("retention", "Sug'urta faoliyati", "O'zida qoldirish darajasi", "%",
          lambda s: _div(_diff(metric(s, "written_premiums"), s.get("ceded_premiums") or 0), metric(s, "written_premiums")),
          "(Yozilgan mukofotlar - qayta sug'urtaga berilgan) / yozilgan mukofotlar"),
    Ratio("claims_ratio", "Sug'urta faoliyati", "Tannarx / tushum", "%", _share("effective_cogs", "revenue"),
          "Sug'urta xizmatlari tannarxi / sof tushum", False, 0.50, 0.75),
    Ratio("expense_ratio", "Sug'urta faoliyati", "Davr xarajatlari / tushum", "%", _share("period_expenses", "revenue"),
          "Davr xarajatlari / sof tushum", False, 0.40, 0.70),
    Ratio("net_margin", "Rentabellik", "Sof foyda marjasi", "%", _share("net_profit", "revenue"),
          "Sof foyda / sof tushum", True, 0.05, 0.0),
    Ratio("roa", "Rentabellik", "Aktivlar rentabelligi (ROA)", "%", _ROA.formula, _ROA.hint, True, 0.03, 0.0),
    _ROE,
    Ratio("reserve_cover", "Barqarorlik", "Zaxiralarning qoplanishi", "x", _share("insurance_investments", "net_reserves"),
          "(Pul + investitsiyalar) / sof sug'urta zaxiralari", True, 1.0, 0.8),
    Ratio("equity_share", "Barqarorlik", "Kapital / aktivlar", "%", _share("equity", "total_assets"),
          "O'z kapitali / jami aktivlar", True, 0.35, 0.20),
    Ratio("current_ratio", "Likvidlik", "Joriy likvidlik", "x", _share("current_assets", "current_liabilities"),
          "Joriy aktivlar / joriy majburiyatlar", True, 1.5, 1.0),
)

RATIOS: dict[str, tuple[Ratio, ...]] = {"credit": _CREDIT, "industrial": _INDUSTRIAL, "insurance": _INSURANCE}


# --- Dashboard tarkibi --------------------------------------------------------

@dataclass(frozen=True)
class Layout:
    kpis: tuple[str, ...]
    results: tuple[str, ...]
    assets: tuple[tuple[str, tuple[str, ...]], ...]
    funding: tuple[tuple[str, tuple[str, ...]], ...]
    bridge: tuple[tuple[str, str, int], ...]  # (yorliq, ko'rsatkich, ishora)


LAYOUTS: dict[str, Layout] = {
    "credit": Layout(
        kpis=("net_profit", "nii", "net_loans", "total_assets", "equity"),
        results=("nii", "nonint_income", "opex", "net_profit"),
        assets=(("Kreditlar va lizing", ("net_loans", "net_leasing", "factoring")),
                ("Likvid aktivlar", ("cash", "central_bank", "other_banks")),
                ("Investitsiya va qimmatli qog'ozlar", ("investments", "trading", "repo_assets")),
                ("Asosiy vositalar va boshqa mulk", ("fixed_assets", "intangibles", "other_property"))),
        funding=(("Depozitlar", ("demand_deposits", "savings_deposits", "term_deposits")),
                 ("Olingan kredit va qarzlar", ("borrowings", "due_banks", "due_central_bank", "bonds", "subordinated",
                                                "repo_liabilities")),
                 ("O'z kapitali", ("equity",))),
        bridge=(("Sof foizli daromad", "nii", 1), ("Zaxiraga ajratmalar", "provision_cost", -1),
                ("Foizsiz daromadlar", "nonint_income", 1), ("Foizsiz xarajatlar", "nonint_expense", -1),
                ("Operatsion xarajatlar", "opex", -1), ("Boshqa yo'qotishlar", "other_provisions", -1),
                ("Soliq", "all_taxes", -1)),
    ),
    "industrial": Layout(
        kpis=("revenue", "gross_profit", "net_profit", "total_assets", "equity"),
        results=("revenue", "gross_profit", "operating_profit", "net_profit"),
        assets=(("Asosiy vositalar", ("fixed_assets", "intangibles")),
                ("Kapital qo'yilmalar", ("capex",)),
                ("Investitsiyalar", ("long_investments", "short_investments")),
                ("Tovar-moddiy zaxiralar", ("inventories",)),
                ("Debitorlik qarzi", ("receivables",)),
                ("Pul mablag'lari", ("cash",))),
        funding=(("O'z kapitali", ("equity",)),
                 ("Uzoq muddatli majburiyatlar", ("long_liabilities",)),
                 ("Joriy majburiyatlar", ("current_liabilities",))),
        bridge=(("Tushum", "revenue", 1), ("Tannarx", "effective_cogs", -1), ("Davr xarajatlari", "period_expenses", -1),
                ("Boshqa daromadlar", "other_income", 1), ("Moliyaviy daromadlar", "financial_income", 1),
                ("Moliyaviy xarajatlar", "financial_expense", -1), ("Soliq", "all_taxes", -1)),
    ),
    "insurance": Layout(
        kpis=("written_premiums", "revenue", "net_profit", "total_assets", "equity"),
        results=("revenue", "gross_profit", "operating_profit", "net_profit"),
        assets=(("Investitsiyalar", ("long_investments", "short_investments")),
                ("Asosiy vositalar", ("fixed_assets",)),
                ("Debitorlik qarzi", ("receivables",)),
                ("Pul mablag'lari", ("cash",))),
        funding=(("O'z kapitali", ("equity",)),
                 ("Sug'urta zaxiralari, sof", ("net_reserves",)),
                 ("Majburiyatlar", ("total_liabilities",))),
        bridge=(("Sof tushum", "revenue", 1), ("Tannarx", "effective_cogs", -1), ("Davr xarajatlari", "period_expenses", -1),
                ("Boshqa daromadlar", "other_income", 1), ("Moliyaviy daromadlar", "financial_income", 1),
                ("Moliyaviy xarajatlar", "financial_expense", -1), ("Soliq", "all_taxes", -1)),
    ),
}

# O'sishi yomon hisoblanadigan ko'rsatkichlar.
COST_KEYS = {"opex", "interest_expense", "nonint_expense", "provision_cost", "other_provisions", "cogs", "effective_cogs",
             "period_expenses", "financial_expense", "tax", "ceded_premiums"}


def layout(s: Statement) -> Layout:
    return LAYOUTS[s.form.family]


def structure(s: Statement, side: str) -> list[tuple[str, float]]:
    """Aktivlar yoki mablag' manbalari tarkibi. Guruhlarga kirmagan qismi - "Boshqa"."""
    total = s.get("total_assets")
    if not total:
        return []
    parts = [(name, _sum(s, *keys) or 0.0) for name, keys in getattr(layout(s), side)]
    rest = total - sum(v for _, v in parts)
    return [*parts, ("Boshqa", rest if rest > total * 0.0005 else 0.0)]


def profit_bridge(current: Statement, previous: Statement) -> list[tuple[str, float]] | None:
    """O'tgan yil sof foydasidan joriy sof foydagacha omillar ta'siri.

    Hisobot satrlari yakunga aniq qo'shilmasa, qoldiq alohida ko'rsatiladi.
    """
    start, end = previous.get("net_profit"), current.get("net_profit")
    if start is None or end is None:
        return None
    steps: list[tuple[str, float]] = []
    for name, key, sign in layout(current).bridge:
        diff = (metric(current, key) or 0.0) - (metric(previous, key) or 0.0)
        if diff:
            steps.append((name, sign * diff))
    rest = (end - start) - sum(v for _, v in steps)
    if abs(rest) > 0.01 * max(abs(start), abs(end), 1):
        steps.append(("Boshqa / tafovut", rest))
    return steps


# --- Ma'lumot sifati ----------------------------------------------------------

def quality_issues(current: Statement, previous: Statement | None) -> list[str]:
    """Hisobotning o'zidagi nomuvofiqliklar. Raqamlar tuzatilmaydi, faqat ogohlantiriladi."""
    issues = list(current.notes)

    def check(left: float | None, right: float | None, message: str, tolerance: float = 0.005) -> bool:
        if left is None or right is None:
            return False
        gap = abs(left - right)
        if gap <= tolerance * max(abs(left), abs(right), 1):
            return False
        issues.append(f"{message} (farq: {money(gap)}).")
        return True

    check(current.get("total_assets"), _sum(current, "total_liabilities", "net_reserves", "equity"),
          "Balans tenglashmaydi: aktivlar majburiyat va kapital yig'indisiga teng emas")

    if current.form.family == "credit":
        check(current.get("nii"), _diff(current.get("interest_income"), current.get("interest_expense")),
              "Sof foizli daromad foizli daromad va xarajat ayirmasiga mos kelmaydi")
    else:
        broken = check(metric(current, "effective_cogs"), current.get("cogs"),
                       "Tannarx satri tushum va yalpi foyda ayirmasiga mos kelmaydi")
        earlier = current.comparative.get("cogs") or (previous.get("cogs") if previous else None)
        if broken and earlier and current.get("cogs") == earlier:
            issues[-1] += (" Bu satrda o'tgan yilgi raqam aynan takrorlangan, ehtimol xato kiritilgan. "
                           "Tahlilda yalpi foydadan hisoblangan tannarx ishlatildi.")
        check(current.get("pbt"),
              _diff(_sum(current, "operating_profit", "financial_income", "extraordinary"),
                    current.get("financial_expense") or 0),
              "Soliqqacha foyda operatsion va moliyaviy natijalar yig'indisiga mos kelmaydi", 0.01)
        check(current.get("net_profit"), _diff(current.get("pbt"), metric(current, "all_taxes") or 0),
              "Sof foyda soliqqacha foyda va soliq ayirmasiga mos kelmaydi", 0.01)

    if previous:
        now, before = current.get("total_assets"), previous.get("total_assets")
        if now and before and not 0.02 < now / before < 50:
            issues.append("Aktivlar o'tgan yilga nisbatan keskin farq qiladi: hisobotlardan biri "
                          "boshqa o'lchov birligida (so'm yoki ming so'm) topshirilgan bo'lishi mumkin.")
        stated, own = current.comparative.get("net_profit"), previous.get("net_profit")
        if not previous.is_comparative and stated and own is not None:
            check(stated, own, f"{previous.period.label} sof foydasi keyingi hisobotda boshqacha ko'rsatilgan", 0.02)
    return issues
