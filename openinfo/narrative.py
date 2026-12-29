"""Tahlil natijasidan o'zbekcha xulosa matnlarini tuzish (qoidalar asosida, AI ishlatilmaydi)."""
from __future__ import annotations

from dataclasses import dataclass, field

from .analysis import RATIOS, Change, change, label, layout, metric, profit_bridge, structure
from .formatting import money, number, ratio_value, signed
from .parser import Statement
from .service import Series


@dataclass
class Narrative:
    headline: str
    profit: list[str] = field(default_factory=list)
    balance: list[str] = field(default_factory=list)
    ratios: list[str] = field(default_factory=list)
    strengths: list[str] = field(default_factory=list)
    concerns: list[str] = field(default_factory=list)


# Har koeffitsiyent uchun: (yaxshi, o'rtacha, e'tibor talab).
_INSIGHTS: dict[str, tuple[str, str, str]] = {
    "roa": ("aktivlar yaxshi daromad keltirmoqda", "aktivlardan olinayotgan foyda past",
            "aktivlar foyda emas, zarar keltirmoqda"),
    "roe": ("aksiyadorlar kapitali yaxshi daromad bermoqda", "kapital daromadligi past",
            "zarar o'z kapitalini kamaytirmoqda"),
    "cir": ("operatsion xarajatlar daromadga nisbatan nazoratda", "daromadning katta qismi operatsion xarajatlarga ketmoqda",
            "operatsion xarajatlar daromadning asosiy qismini yutmoqda"),
    "cor": ("zaxiraga ajratmalar kam, kredit xatari past", "zaxiraga ajratmalar sezilarli",
            "zaxiraga ajratmalar yuqori, kredit portfeli sifatini tekshirish kerak"),
    "equity_share": ("yo'qotishlarni qoplash uchun kapital zaxirasi yetarli", "kapital zaxirasi o'rtacha",
                     "kapital zaxirasi kam, tashqi mablag'larga bog'liqlik yuqori"),
    "liquid_share": ("to'lovlar uchun likvid mablag' yetarli", "likvid mablag'lar zaxirasi cheklangan",
                     "likvid mablag'lar ulushi past"),
    "operating_margin": ("asosiy faoliyat barqaror foyda bermoqda", "asosiy faoliyat foydasi tushumga nisbatan kichik",
                         "asosiy faoliyat zarar keltirmoqda"),
    "net_margin": ("har so'm tushumdan qoladigan foyda yaxshi", "tushumdan qoladigan sof foyda kichik",
                   "faoliyat zarar bilan yakunlangan"),
    "current_ratio": ("joriy aktivlar qisqa muddatli majburiyatlarni ishonchli qoplaydi",
                      "joriy aktivlar majburiyatlarni qoplaydi, ammo zaxira kam",
                      "joriy aktivlar qisqa muddatli majburiyatlarni to'liq qoplamaydi"),
    "quick_ratio": ("majburiyatlarni zaxiralarni sotmasdan ham yopish mumkin",
                    "majburiyatlarni yopish qisman tovar zaxiralarini sotishga bog'liq",
                    "tez pulga aylanadigan aktivlar yetarli emas"),
    "cash_ratio": ("qo'ldagi pul qisqa muddatli to'lovlar uchun yetarli", "qo'ldagi pul zaxirasi cheklangan",
                   "darhol to'lash uchun pul mablag'lari kam"),
    "debt_equity": ("kredit yuki o'z kapitaliga nisbatan me'yorida", "kredit yuki sezilarli",
                    "kredit yuki o'z kapitaliga nisbatan yuqori"),
    "interest_coverage": ("foyda foiz to'lovlarini bemalol qoplaydi", "foyda foiz to'lovlarini kichik zaxira bilan qoplaydi",
                          "foyda foiz to'lovlarini ishonchli qoplamaydi"),
    "claims_ratio": ("sug'urta xizmatlari tannarxi tushumga nisbatan past", "tannarx tushumning katta qismini oladi",
                     "tannarx tushumning asosiy qismini yutmoqda"),
    "expense_ratio": ("davr xarajatlari nazoratda", "davr xarajatlari tushumga nisbatan sezilarli",
                      "davr xarajatlari tushumga nisbatan juda yuqori"),
    "reserve_cover": ("sug'urta zaxiralari pul va investitsiyalar bilan to'liq qoplangan",
                      "zaxiralar deyarli to'liq qoplangan", "zaxiralar pul va investitsiyalar bilan to'liq qoplanmagan"),
}


def foiz(value: float, digits: int = 1) -> str:
    return f"{number(abs(value) * 100, digits)} foiz"


def movement(name: str, ch: Change) -> str | None:
    """Bitta ko'rsatkich o'zgarishini gap qilib yozish."""
    if ch.current is None:
        return None
    now = money(ch.current)
    if ch.previous is None:
        return f"{name} {now}ni tashkil etdi."
    before = money(ch.previous)
    pct = ch.pct
    if pct is None:
        return f"{name} {now}ni tashkil etdi, bir yil avval bu ko'rsatkich {before} edi."
    if abs(pct) < 0.01:
        return f"{name} deyarli o'zgarmadi va {now}ni tashkil etdi."
    if pct >= 1:
        return f"{name} {number(ch.current / ch.previous)} barobar oshib, {now}ga yetdi (bir yil avval {before})."
    if pct > 0:
        return f"{name} {foiz(pct)}ga oshib, {now}ga yetdi (bir yil avval {before})."
    return f"{name} {foiz(pct)}ga kamayib, {now}ni tashkil etdi (bir yil avval {before})."


def profit_sentence(ch: Change) -> str:
    if ch.current is None:
        return "Hisobotda sof foyda ko'rsatilmagan."
    now, now_abs = money(ch.current), money(abs(ch.current))
    if ch.previous is None:
        return f"Sof foyda {now}ni tashkil etdi." if ch.current >= 0 else f"Davr {now_abs} zarar bilan yakunlandi."
    before_abs = money(abs(ch.previous))
    if ch.current < 0 <= ch.previous:
        return f"Bir yil avvalgi {before_abs} foyda o'rniga {now_abs} zarar ko'rildi."
    if ch.current >= 0 > ch.previous:
        return f"Bir yil avvalgi {before_abs} zarardan so'ng {now} sof foyda olindi."
    if ch.current < 0:
        verb = "qisqardi" if ch.current > ch.previous else "ortdi"
        return f"Zarar {before_abs}dan {now_abs}ga {verb}."
    return movement("Sof foyda", ch) or ""


def build_narrative(series: Series) -> Narrative:
    current, previous = series.current, series.previous
    result = Narrative(headline=_headline(current, previous))
    result.profit = _profit(series)
    result.balance = _balance(current, previous)
    result.ratios = _ratios(current, previous)
    _verdicts(result, current, previous)
    return result


def _headline(current: Statement, previous: Statement | None) -> str:
    return f"{current.period.label}: {_lower_first(profit_sentence(change(current, previous, 'net_profit')))}"


def _profit(series: Series) -> list[str]:
    current, previous = series.current, series.previous
    keys = {"credit": ("nii", "nonint_income", "opex"), "industrial": ("revenue", "gross_profit", "operating_profit"),
            "insurance": ("written_premiums", "revenue", "period_expenses")}[current.form.family]
    texts = [movement(label(current, k), change(current, previous, k)) for k in keys]

    steps = profit_bridge(current, previous) if previous else None
    if steps:
        best, worst = max(steps, key=lambda s: s[1]), min(steps, key=lambda s: s[1])
        parts = []
        if best[1] > 0:
            parts.append(f"eng ko'p oshirgan omil: {_lower_first(best[0])} ({signed(money(best[1]))})")
        if worst[1] < 0:
            parts.append(f"eng ko'p kamaytirgan omil: {_lower_first(worst[0])} ({money(worst[1])})")
        if parts:
            texts.append(f"Sof foydani {'; '.join(parts)}.")

    if len(series.statements) >= 3:
        first = series.statements[0]
        main = layout(current).kpis[0] if current.form.family != "credit" else "total_assets"
        start, end = metric(first, main), metric(current, main)
        years = current.period.year - first.period.year
        if start and start > 0 and end and end > 0:
            growth = (end / start) ** (1 / years) - 1
            verb = "o'sdi" if growth >= 0 else "kamaydi"
            texts.append(f"{first.period.year}–{current.period.year}-yillarda {_lower_first(label(current, main))} "
                         f"yiliga o'rtacha {foiz(growth)}ga {verb}.")
    return [t for t in texts if t]


def _balance(current: Statement, previous: Statement | None) -> list[str]:
    texts = [movement("Jami aktivlar", change(current, previous, "total_assets")),
             movement("O'z kapitali", change(current, previous, "equity"))]
    total = current.get("total_assets")
    for side, intro in (("assets", "Aktivlarning"), ("funding", "Mablag' manbalarining")):
        parts = sorted(structure(current, side), key=lambda p: p[1], reverse=True)
        if not parts or not total:
            continue
        name, value = parts[0]
        text = f"{intro} eng katta qismi, {foiz(value / total)}i, {_lower_first(name)} hissasiga to'g'ri keladi"
        before = dict(structure(previous, side)).get(name) if previous else None
        if before is not None and previous.get("total_assets"):
            shift = value / total - before / previous.get("total_assets")
            if abs(shift) >= 0.01:
                text += f" (bir yil avval {foiz(before / previous.get('total_assets'))})"
        texts.append(text + ".")
    if current.form.family == "credit":
        for key in ("net_loans", "deposits"):
            if metric(current, key):
                texts.append(movement(label(current, key), change(current, previous, key)))
    elif current.form.family == "industrial":
        texts.append(movement("Kredit va qarzlar", change(current, previous, "debt")) if metric(current, "debt") else None)
    return [t for t in texts if t]


def _ratios(current: Statement, previous: Statement | None) -> list[str]:
    """Eng muhim 3-4 koeffitsiyent bo'yicha izoh."""
    keys = {"credit": ("roe", "cir", "cor", "equity_share"),
            "industrial": ("net_margin", "current_ratio", "equity_share", "interest_coverage"),
            "insurance": ("claims_ratio", "expense_ratio", "reserve_cover", "equity_share")}[current.form.family]
    texts = []
    for ratio in RATIOS[current.form.family]:
        if ratio.key not in keys:
            continue
        now = ratio.formula(current)
        if now is None:
            continue
        text = f"{ratio.label} {ratio_value(now, ratio.unit)}"
        before = ratio.formula(previous) if previous else None
        if before is not None:
            text += f" (bir yil avval {ratio_value(before, ratio.unit)})"
        status = ratio.status(now)
        if status and ratio.key in _INSIGHTS:
            text += f": {_insight(ratio.key, status)}"
        texts.append(text + ".")
    return texts


def _verdicts(result: Narrative, current: Statement, previous: Statement | None) -> None:
    for ratio in RATIOS[current.form.family]:
        value = ratio.formula(current)
        status = ratio.status(value)
        if ratio.key not in _INSIGHTS or status not in ("good", "risk"):
            continue
        text = f"{ratio.label} {ratio_value(value, ratio.unit)}: {_insight(ratio.key, status)}."
        (result.strengths if status == "good" else result.concerns).append(text)

    overdue = _add(current.get("overdue_receivables"), current.get("overdue_payables"))
    if overdue:
        result.concerns.append(f"Muddati o'tgan qarzdorlik mavjud: {money(overdue)}.")
    if not previous:
        return

    net = change(current, previous, "net_profit")
    if net.pct is not None and net.current is not None and net.current > 0:
        if net.pct >= 0.10:
            result.strengths.insert(0, "Sof foyda bir yil avvalgidan sezilarli yuqori.")
        elif net.pct <= -0.10:
            result.concerns.insert(0, "Sof foyda bir yil avvalgidan sezilarli past.")

    sales, debtors = change(current, previous, "revenue").pct, change(current, previous, "receivables").pct
    if sales is not None and debtors is not None and debtors - sales > 0.15 and debtors > 0.10:
        result.concerns.append(f"Debitorlik qarzi ({signed(number(debtors * 100))}%) tushumdan ({signed(number(sales * 100))}%) "
                               "tezroq o'smoqda: to'lovlarni undirish sekinlashgan bo'lishi mumkin.")
    cash_key = "liquid_assets" if current.form.family == "credit" else "cash"
    cash = change(current, previous, cash_key).pct
    if cash is not None and cash <= -0.30:
        result.concerns.append(f"{label(current, cash_key)} bir yilda {foiz(cash)}ga kamaygan.")
    equity = change(current, previous, "equity").pct
    if equity is not None and equity <= -0.05:
        result.concerns.append(f"O'z kapitali bir yilda {foiz(equity)}ga qisqargan.")


def _insight(key: str, status: str) -> str:
    return _INSIGHTS[key][("good", "watch", "risk").index(status)]


def _add(*values: float | None) -> float:
    return sum(v for v in values if v)


def _lower_first(text: str) -> str:
    # Qisqartmalar (ROA, REPO) o'zgarmasin.
    return text if len(text) > 1 and text[1].isupper() else text[:1].lower() + text[1:]
