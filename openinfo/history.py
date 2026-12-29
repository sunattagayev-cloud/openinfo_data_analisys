"""Tashkilotning boshqa davrlari bilan solishtirganda bilinadigan xatolar.

1. O'lchov birligi: hisobot ming so'm o'rniga so'mda (yoki mln so'mda) topshirilgan. Aktivlar 1000 barobar
   farq qilsa va ustav kapitali ham shunga mos bo'lsa, hisobot umumiy birlikka keltiriladi.
   Balans va moliyaviy natija alohida tekshiriladi.
2. Chala balans: bank balansning faqat bir qismini (masalan, milliy valyutadagisini) topshirgan. Aktivlar
   bir-ikki chorakka keskin kamayib, keyin yana tiklanadi, kapital esa o'zgarmaydi. Keyingi chorak
   hisobotining "davr boshi" ustunida to'liq raqamlar bo'lsa, balans o'shandan tiklanadi.
"""
from __future__ import annotations

from dataclasses import replace
from math import log10
from statistics import median

from .parser import Sheet, Statement, build_statement
from .periods import Period
from .repair import Fix

GAP = 2.0  # log10: 100 barobardan katta uzilish
STEPS = (-3, 0, 3)  # so'm -> ming so'm, o'zgarishsiz, mln so'm -> ming so'm
# Ming so'mda bundan katta aktivli tashkilot O'zbekistonda yo'q (400 trln so'm).
IMPOSSIBLE_ASSETS = 4e11


def normalize_units(statements: list[Statement], references: list[Statement] | None = None) -> list[Statement]:
    """Bir tashkilotning hisobotlarini ming so'mga keltirish. `references` - uning boshqa davrlardagi hisobotlari."""
    pool = [*statements, *(references or [])]
    balance = _balance_powers(pool)
    income = _income_powers(pool, balance)
    return [_rescale(s, balance[i], income[i]) if balance[i] or income[i] else s for i, s in enumerate(statements)]


def _balance_powers(pool: list[Statement]) -> list[int]:
    """Aktivlar boshqa davrlardan ~1000 barobar farq qilsa va ustav kapitali ham shuni tasdiqlasa, 10 ning darajasi."""
    assets = [log10(value) if (value := s.get("total_assets") or 0) > 0 else None for s in pool]
    known = [value for value in assets if value is not None]
    if not known:
        return [0] * len(pool)
    level = _main_level(known)
    charters = [log10(s.get("charter_capital")) for s, value in zip(pool, assets)
                if value is not None and (s.get("charter_capital") or 0) > 0 and abs(value - level) < GAP]
    powers = []
    for s, value in zip(pool, assets):
        power = 0 if value is None else _power(value, level)
        charter = s.get("charter_capital") or 0
        if charter > 0 and charters and value is not None and abs(value - level) >= GAP:
            exact = min((known_charter - log10(charter) for known_charter in charters), key=lambda x: abs(x - round(x)))
            if abs(exact - round(exact)) < 0.01 and 2 <= abs(round(exact)) <= 3:
                power = round(exact)  # ustav kapitali aynan 100 yoki 1000 barobar farq qiladi
            elif abs(log10(charter) + power - median(charters)) > 1.0:
                power = 0  # aktivlar haqiqatan keskin o'zgargan
        powers.append(power)
    return powers


def _main_level(logs: list[float]) -> float:
    """To'g'ri o'lchamdagi daraja: imkonsiz kattalari chiqarib tashlanadi, qolganidan eng ko'p uchraydigani olinadi."""
    ordered = sorted(logs)
    clusters = [[ordered[0]]]
    for value in ordered[1:]:
        if value - clusters[-1][-1] >= GAP:
            clusters.append([])
        clusters[-1].append(value)
    possible = [c for c in clusters if c[-1] <= log10(IMPOSSIBLE_ASSETS)]
    if not possible:  # barcha hisobotlar so'mda
        return median(clusters[0]) - 3
    return median(max(possible, key=lambda c: (len(c), -c[0])))  # teng bo'lsa kichigi: odatda xato - so'mda yozilgani


def _power(value: float, level: float) -> int:
    fitting = [step for step in STEPS if abs(value + step - level) < 1.0]
    return 0 if abs(value - level) < GAP or not fitting else fitting[0]


# --- Moliyaviy natija birligi --------------------------------------------------------

SEVERE, MILD = 100, 1  # ziddiyat og'irligi: ~1000 barobar farq va oddiy nomuvofiqlik


def _income_powers(pool: list[Statement], balance: list[int]) -> list[int]:
    """Moliyaviy natija odatda balans bilan bir xil birlikda, lekin ba'zan faqat bittasi xato.

    Dalil sifatida tushum ishlatiladi: yil boshidan jamlangan tushum choraklar bo'yicha kamaymaydi, keyingi yil
    hisobotining "o'tgan yil" ustuni esa shu hisobotga teng. Tashkilot yangi yoki to'xtab qolgan bo'lsa ham tushum
    keskin o'zgarishi mumkin, shuning uchun birlik faqat ~1000 barobar ziddiyatda va u to'liq yo'qolsa o'zgaradi.
    """
    powers = list(balance)

    def strain(i: int, power: int) -> int:
        return sum(_conflict(pool[i], power, other, powers[j]) for j, other in enumerate(pool) if j != i)

    # Bir nechta hisobot birga so'mda topshirilgan: tushum aktivlardan 100 barobar katta va boshqa davrlarga zid.
    huge = [i for i, s in enumerate(pool) if _too_big(s, powers[i], balance[i])]
    if any(_conflict(pool[i], powers[i], other, powers[j]) >= SEVERE for i in huge for j, other in enumerate(pool) if j not in huge):
        powers = [power - 3 if i in huge else power for i, power in enumerate(powers)]

    for _ in range(len(pool)):
        best = (0, 0, 0, 0)
        for i in range(len(pool)):
            now = strain(i, powers[i])
            for step in STEPS if now >= SEVERE else ():
                if _absurd_profit(pool[i], step - balance[i]):
                    continue
                after = strain(i, step)
                if after // SEVERE < now // SEVERE and after % SEVERE <= now % SEVERE:
                    best = max(best, (now - after, -step, i, step))
        if not best[0]:
            break
        powers[best[2]] = best[3]
    return powers


def _sales(s: Statement) -> float:
    return abs(s.get("interest_income") or s.get("revenue") or 0.0)


def _too_big(s: Statement, power: int, balance_power: int) -> bool:
    """Yillik tushum aktivlardan 100 barobar katta."""
    return _sales(s) * 12 / s.period.months * 10.0 ** (power - balance_power) > 100 * (s.get("total_assets") or 0)


def _absurd_profit(s: Statement, power: int) -> bool:
    return abs(s.get("net_profit") or 0) * 10.0 ** power > 3 * max(s.get("total_assets") or 0, 1)


def _conflict(a: Statement, power_a: int, b: Statement, power_b: int) -> int:
    if a.period > b.period:
        a, power_a, b, power_b = b, power_b, a, power_a
    if a.period.year == b.period.year:
        if not _sales(a) or not _sales(b) or a.period == b.period:
            return 0
        ratio = _sales(a) / _sales(b) * 10.0 ** (power_a - power_b)
        if ratio > 100 or ratio < a.period.months / b.period.months / 100:
            return SEVERE
        return MILD if ratio > 1.5 else 0
    if b.period == a.period.previous_year(-1):
        for line in b.form.lines:
            echo = b.sheet.income_previous.get(line.code) if line.key in ("revenue", "period_expenses") else None
            if echo and a.get(line.key):
                gap = abs(log10(abs(echo / a.get(line.key))) + power_b - power_a)
                return SEVERE if gap > GAP else MILD if gap > 0.3 else 0
    return 0


# --- Chala balans -------------------------------------------------------------------

DIP = 0.62  # qo'shni davrlardagi aktivlarning shu ulushidan past bo'lsa - uzilish


def partial_balances(statements: list[Statement]) -> set[Period]:
    """Aktivlari "chuqurga tushib" qaytgan davrlar. Bank balansi bir chorakda ikki barobar qisqarib, yana tiklanmaydi."""
    ordered = sorted((s for s in statements if s.form.family == "credit" and (s.get("total_assets") or 0) > 0),
                     key=lambda s: s.period)
    found = set()
    for i, s in enumerate(ordered):
        assets = s.get("total_assets")
        earlier = [x.get("total_assets") for x in ordered[max(0, i - 5):i]]
        later = [x.get("total_assets") for x in ordered[i + 1:i + 6]]
        if earlier and assets < DIP * max(earlier) and (not later or assets < DIP * max(later)):
            found.add(s.period)
    return found


def restore_partial(statements: list[Statement]) -> tuple[list[Statement], dict[Period, str]]:
    """Chala balanslarni keyingi chorakning "davr boshi" ustunidan tiklash. Ikkinchi qiymat: davr -> "restored" | "partial"."""
    partial = partial_balances(statements)
    by_period = {s.period: s for s in statements}
    flags, result = {}, []
    for s in statements:
        if s.period not in partial:
            result.append(s)
            continue
        flags[s.period] = "partial"
        following = by_period.get(s.period.next_quarter())
        if following and following.kind == "quarter" and any(following.sheet.begin.values()):
            sheet = replace(s.sheet, balance=dict(following.sheet.begin))
            candidate = build_statement(sheet, s.period, organization=s.organization, titles=s.titles, report_id=s.report_id,
                                        pub_date=s.pub_date, source_url=s.source_url)
            restored = candidate.get("total_assets") or 0
            opening = build_statement(replace(s.sheet, balance=dict(s.sheet.begin)), s.period).get("total_assets") or 0
            # Ikkala hisobotda "davr boshi" bir xil bo'lsa, u boshqa sananing raqami - ishlatib bo'lmaydi.
            if DIP * restored > (s.get("total_assets") or 0) and abs(restored - opening) > 1e-6 * restored:
                candidate.fixes = [Fix("restored", "balance", old=s.get("total_assets"), new=candidate.get("total_assets")),
                                   *candidate.fixes]
                flags[s.period], s = "restored", candidate
        result.append(s)
    return result, flags


def _rescale(s: Statement, balance_power: int, income_power: int) -> Statement:
    def scaled(values: dict[str, float], power: int) -> dict[str, float]:
        return {code: value * 10.0 ** power for code, value in values.items()} if power else values

    sheet: Sheet = replace(s.sheet, balance=scaled(s.sheet.balance, balance_power), begin=scaled(s.sheet.begin, balance_power),
                           income=scaled(s.sheet.income, income_power),
                           income_previous=scaled(s.sheet.income_previous, income_power))
    fresh = build_statement(sheet, s.period, organization=s.organization, titles=s.titles, report_id=s.report_id,
                            pub_date=s.pub_date, source_url=s.source_url, audit_report_url=s.audit_report_url,
                            is_comparative=s.is_comparative)
    fixes = [Fix("unit", section, new=10.0 ** power) for section, power in (("balance", balance_power), ("income", income_power)) if power]
    if len(fixes) == 2 and fixes[0].new == fixes[1].new:
        fixes = [replace(fixes[0], section="report")]
    fresh.fixes = [*fixes, *fresh.fixes]
    return fresh
