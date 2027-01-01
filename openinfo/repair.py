"""Hisobotdagi to'ldirish xatolarini avtomatik tuzatish.

Har bir tuzatish hisobot shaklining ichki tengliklari (identities.py) bilan asoslanadi:
o'zgartirishdan keyin bajariladigan tengliklar soni ortishi, birortasi ham buzilmasligi kerak.
Bir nechta teng kuchli izoh bo'lsa, raqamga tegilmaydi va tenglik `broken` ro'yxatida qoladi.

Bosqichlar:
1. "Brutto - zaxira = sof" guruhlari: bo'sh yoki boshqa qatorga yozilgan sof summani tiklash.
2. Bo'lim sarlavhasiga yozilgan yakunlarni o'z qatoriga ko'chirish.
3. Siljigan qatorlar.
4. Bo'sh qolgan yakunlar va qo'shiluvchilar.
5. Yagona noto'g'ri raqam: u qatnashgan barcha tengliklar bajariladigan yagona qiymat topilsa.

Sof foyda (PROTECTED) hech qachon boshqa raqamga almashtirilmaydi: tashkilot birinchi navbatda
shu qatorni tekshiradi, zanjirdagi oraliq yakunlarda esa xato ko'p.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from itertools import combinations, product

from .identities import RULES, Identity, NetGroup
from .schemas import COST_CODES, FORM_CODES, NON_NEGATIVE

TOLERANCE = 0.005
ABSURD = 5e15  # ming so'mda ham, so'mda ham mumkin bo'lmagan katta son
PROTECTED = {"bank": "292", "microfinance": "1200", "jsc": "270", "insurance": "320"}
# (soliqqacha natija, soliq, soliqdan keyingi natija)
TAX_LINES = {"bank": ("287", "288", "289"), "microfinance": ("900", "1000", "1100"), "jsc": ("240", "250", "270"),
             "insurance": ("290", "300", "320")}
# Nol bo'lishi mumkin bo'lmagan qator: ustav kapitali.
EQUITY = {"bank": "233", "microfinance": "360", "jsc": "480", "insurance": "570"}
REQUIRED = {"bank": "223", "microfinance": "310", "jsc": "410", "insurance": "500"}


@dataclass(frozen=True)
class Fix:
    kind: str  # unit | shift | alias | missing | value | extra
    section: str  # balance | income
    code: str = ""
    old: float = 0.0
    new: float = 0.0
    note: str = ""


@dataclass
class Repaired:
    values: dict[str, float]
    fixes: list[Fix] = field(default_factory=list)
    broken: list[Identity] = field(default_factory=list)

    def get(self, code: str) -> float:
        return self.values.get(code) or 0.0

    def set(self, kind: str, section: str, code: str, value: float, note: str = "") -> None:
        self.fixes.append(Fix(kind, section, code, self.get(code), value, note))
        self.values[code] = value


def close(a: float, b: float, tolerance: float = TOLERANCE) -> bool:
    return abs(a - b) <= max(tolerance * max(abs(a), abs(b)), 2)


def repair(values: dict[str, float], form: str, section: str) -> Repaired:
    rules: tuple[Identity, ...] = getattr(RULES[form], section)
    # Ayrim katakchalarga hisobvaraq raqami yoki STIR yozib yuborilgan.
    result = Repaired({code: value for code, value in values.items() if abs(value) < ABSURD})
    if not any(values.values()):
        return result
    _normalize_signs(result, form, section, rules)
    if any(rule.holds(result.values) is False for rule in rules if not rule.soft):
        if section == "balance":
            _restore_total(result, form)
            _fix_groups(result, form)
        _fix_aliases(result, form, section, rules)
        _fix_from_details(result, section, rules)
        if section == "income":
            _anchor_to_net_profit(result, form, rules)
        _fix_missing_totals(result, section, rules)
        _fix_swapped(result, form, section, rules)
        _fix_single_value(result, form, section, rules)
        _fix_shift(result, form, section, rules)
        _fix_missing_totals(result, section, rules)
        _fix_missing_parts(result, form, section, rules)
    if section == "balance":
        _fill_equity(result, form, rules)
    result.broken = [rule for rule in rules if not rule.soft and rule.holds(result.values) is False]
    return result


def _state(values: dict[str, float], rules: tuple[Identity, ...]) -> list[bool | None]:
    return [rule.holds(values) for rule in rules]


def _gain(before: list[bool | None], after: list[bool | None]) -> int:
    """Bajariladigan tengliklar nechtaga ko'paydi; bajarilayotgani buzilsa -1."""
    if any(b is True and a is False for b, a in zip(before, after)):
        return -1
    return sum(a is True for a in after) - sum(b is True for b in before)


def _weighted_gain(before: list[bool | None], after: list[bool | None], rules: tuple[Identity, ...]) -> float:
    if _gain(before, after) < 0:
        return -1.0
    return sum((0.5 if r.soft else 1.0) * ((a is True) - (b is True)) for b, a, r in zip(before, after, rules))


# --- 1. Ishoralar -----------------------------------------------------------------

def _normalize_signs(result: Repaired, form: str, section: str, rules: tuple[Identity, ...]) -> None:
    """Zaxira va xarajatlar ba'zan manfiy yoziladi. Bu xato emas, yozish uslubi - ro'yxatga kiritilmaydi."""
    codes = {g.reserve for g in RULES[form].groups} if section == "balance" else COST_CODES[form]
    for code in codes:
        value = result.get(code)
        if value >= 0:
            continue
        flipped = {**result.values, code: -value}
        # Manfiy xarajat (masalan, soliq qaytarilishi) tenglik bilan tasdiqlansa, o'zgarmaydi.
        if section == "balance" or _gain(_state(result.values, rules), _state(flipped, rules)) >= 0:
            result.values = flipped


# --- 2. Balans jamisi va "brutto - zaxira = sof" guruhlari --------------------------

def _restore_total(result: Repaired, form: str) -> None:
    total = RULES[form].total
    if not total:
        return
    if result.get(total) < 0:  # jami aktivlar qatoriga zarar yozib yuborilgan
        result.values[total] = 0.0
    header = RULES[form].aliases.get(total, "")
    other_side = {"bank": "234", "microfinance": "370"}[form]
    if result.get(total):
        # Jami aktivlar passivdan bir necha barobar farq qilsa, passiv tomoni (o'z tengligi bajarilsa) to'g'ri.
        liabilities = next(r for r in RULES[form].balance if r.result == other_side)
        passive = result.get(other_side) or liabilities.expected(result.values)
        if passive > 0 and liabilities.holds({**result.values, other_side: passive}) and not 0.5 < result.get(total) / passive < 2:
            result.set("value", "balance", total, passive)
        return
    for source in (other_side, header):
        if result.get(source) > 0:
            result.set("missing", "balance", total, result.get(source))
            return


def _is_confirmed(result: Repaired, group: NetGroup) -> bool:
    """Yozilgan sof summa brutto (yoki sarlavha) va zaxira ayirmasiga teng."""
    net, reserve = result.get(group.net), result.get(group.reserve)
    gross = sum(result.get(c) for c in group.gross) or result.get(group.header)
    return bool(net and gross and close(net, gross - reserve))


def _candidates(result: Repaired, group: NetGroup) -> list[float]:
    """Sof summa uchun ehtimoliy qiymatlar, ishonchlilik tartibida."""
    net, reserve, header = result.get(group.net), result.get(group.reserve), result.get(group.header)
    gross = sum(result.get(c) for c in group.gross)
    options = [net] if _is_confirmed(result, group) else []
    if gross:
        options.append(gross - reserve)
    if net:
        options.append(net)
    if header:
        options += [header, header - reserve]
    if gross:
        options.append(gross)
    if not options and reserve:
        options = [reserve, 0.0]  # brutto ham, sof ham yo'q: qo'shni (zaxira) qatoriga yozilgan sof summa
    unique: list[float] = []
    for value in options:
        if value >= 0 and not any(close(value, seen, 1e-6) for seen in unique):
            unique.append(value)
    return unique or [0.0]


def _fix_groups(result: Repaired, form: str) -> None:
    rules = RULES[form]
    if not rules.groups:
        return
    total_rule = next(r for r in rules.balance if r.result == rules.total and len(r.terms) > 5)
    for code, _ in total_rule.terms:  # jami summa pastki qatorga ham ko'chirib qo'yilgan
        if result.get(code) and result.get(code) == result.get(rules.total):
            result.set("extra", "balance", code, 0.0)
    repeated = set()
    for group in rules.groups:
        _unshift_group(result, group)
        if _drop_repeated(result, group):
            repeated.add(group.net)
    # Takror olib tashlangach brutto, zaxira va sof summa bir-birini tasdiqlaydi: boshqa variant qidirilmaydi.
    options = [[result.get(g.net)] if g.net in repeated and result.get(g.net) else _candidates(result, g) for g in rules.groups]
    # Balans jamisiga eng yaqin variant tanlanadi; ishonchliligi pastroq har bir qadam 0,3% tafovutga teng "jarima" oladi.
    def cost(combination: tuple[int, ...]) -> float:
        nets = {g.net: options[i][k] for i, (g, k) in enumerate(zip(rules.groups, combination))}
        gap = abs(result.get(rules.total) - total_rule.expected({**result.values, **nets})) / abs(result.get(rules.total) or 1)
        return (0.0 if gap < 0.001 else gap) + 0.003 * sum(combination)

    combination = min(product(*(range(len(o)) for o in options)), key=cost)
    if cost(combination) - 0.003 * sum(combination) > 0:
        # Hech bir variant jamini aniq bermadi: tasdiqlangan sof summalarga tegmaymiz.
        options = [o[:1] if _is_confirmed(result, g) else o for o, g in zip(options, rules.groups)]
        combination = min(product(*(range(len(o)) for o in options)), key=cost)
    chosen = {g.net: options[i][k] for i, (g, k) in enumerate(zip(rules.groups, combination))}
    for group in rules.groups:
        old, new = result.get(group.net), chosen[group.net]
        if not close(old, new, 1e-4):
            misplaced = not old and new == result.get(group.reserve) and not any(result.get(c) for c in (*group.gross, group.header))
            kind = ("shift" if misplaced else "alias" if not old and close(new, result.get(group.header), 1e-6)
                    else "missing" if not old else "value")
            result.set(kind, "balance", group.net, new)
            if misplaced:
                result.values[group.reserve] = 0.0
        _complete_group(result, group)


def _unshift_group(result: Repaired, group: NetGroup) -> None:
    """Zaxira va sof summa bir qator yuqoriga siljigan: 193 = zaxira, 194 = sof, 195 bo'sh."""
    if len(group.gross) != 2 or result.get(group.net):
        return
    gross, second, third = (result.get(c) for c in (*group.gross, group.reserve))
    if gross and second and third and close(gross, second + third, 1e-5):
        result.set("shift", "balance", group.net, third)
        result.values[group.gross[1]], result.values[group.reserve] = 0.0, second


def _drop_repeated(result: Repaired, group: NetGroup) -> bool:
    """Kredit summasi lizing qatorida ham takrorlangan: 192 = 193, sof summa esa bittasidan kelib chiqadi."""
    if len(group.gross) != 2:
        return False
    first, second = (result.get(c) for c in group.gross)
    net = result.get(group.net) or result.get(group.header)
    found = bool(first and net and close(first, second, 1e-6) and close(net, first - result.get(group.reserve), 1e-4))
    if found:
        result.set("extra", "balance", group.gross[1], 0.0)
    return found


def _complete_group(result: Repaired, group: NetGroup) -> None:
    """Sof summa ma'lum bo'lgach, yetishmayotgan brutto yoki zaxirani tiklash."""
    net, reserve = result.get(group.net), result.get(group.reserve)
    gross = sum(result.get(c) for c in group.gross)
    if net > 0 and not gross:
        result.set("missing", "balance", group.gross[0], net + reserve)
    elif net > 0 and not reserve and gross - net > 0.001 * gross:
        result.set("missing", "balance", group.reserve, gross - net)
    elif net > 0 and reserve and close(net, gross, 1e-5) and reserve > 0.01 * gross:
        result.set("extra", "balance", group.reserve, 0.0)


# --- 3. Yakunlar --------------------------------------------------------------------

def _fix_from_details(result: Repaired, section: str, rules: tuple[Identity, ...]) -> None:
    """Yakunga kirmagan qator o'z tafsilotidan tiklanadi: masalan, ustav kapitali = oddiy + imtiyozli aksiyalar."""
    details = {r.result: r.expected(result.values) for r in rules if r.soft and r.holds(result.values) is False and len(r.terms) > 1}
    details = {code: value for code, value in details.items() if value > 0 and section == "balance"}
    for rule in rules:
        if rule.soft or rule.holds(result.values) is not False:
            continue
        codes = [c for c in rule.codes if c in details]
        for size in range(1, len(codes) + 1):
            for chosen in combinations(codes, size):
                if rule.holds({**result.values, **{c: details[c] for c in chosen}}):
                    for code in chosen:
                        result.set("value" if result.get(code) else "missing", section, code, details[code])
                    return


def _anchor_to_net_profit(result: Repaired, form: str, rules: tuple[Identity, ...]) -> None:
    """Sof foydadan orqaga qarab: tushib qolgan soliq va soliqqacha foydani tiklash."""
    before_tax, tax, after_tax = TAX_LINES[form]
    net = result.get(PROTECTED[form])
    if not net:
        return
    pbt = result.get(before_tax)
    if pbt < 0 < net and close(-pbt, net):  # zarar "foyda" ustuniga yozilgan
        result.set("value", "income", PROTECTED[form], -net)
        net = -net
    last = next(r for r in rules if r.result == PROTECTED[form])
    if after_tax != PROTECTED[form] and not result.get(after_tax):
        value = last.solve(after_tax, result.values)
        if value:
            result.set("missing", "income", after_tax, value)
    result_after = result.get(after_tax)
    if not result.get(tax) and 0 < pbt - result_after < 0.4 * pbt and not close(pbt, result_after) and result_after > 0:
        result.set("missing", "income", tax, pbt - result_after)
    if not pbt:
        rule = next(r for r in rules if before_tax in dict(r.terms) and r.result == after_tax)
        value = rule.solve(before_tax, result.values)
        if value:
            result.set("missing", "income", before_tax, value)


def _fill_equity(result: Repaired, form: str, rules: tuple[Identity, ...]) -> None:
    """Bo'sh qolgan kapital: o'z qismlari yig'indisi, ular ham bo'sh bo'lsa - passiv minus majburiyatlar."""
    code = EQUITY[form]
    if result.get(code):
        return
    own = next(r for r in rules if r.result == code)
    parent = next(r for r in rules if code in dict(r.terms))
    value = own.expected(result.values)
    if not value and result.get(parent.result) and any(result.get(c) for c, _ in parent.terms):
        value = parent.solve(code, result.values)
    if abs(value) > 2:
        result.set("missing", "balance", code, value)


def _fix_aliases(result: Repaired, form: str, section: str, rules: tuple[Identity, ...]) -> None:
    own = {code for rule in rules for code in rule.codes}
    for code, header in RULES[form].aliases.items():
        if code in own and result.get(header) and not result.get(code):
            result.set("alias", section, code, result.get(header))


def _fix_missing_totals(result: Repaired, section: str, rules: tuple[Identity, ...]) -> None:
    """Bo'sh qolgan yakun qo'shiluvchilar yig'indisidan hisoblanadi (yuqoridagi yakunlargacha ketma-ket)."""
    for _ in range(4):
        changed = False
        for rule in rules:
            code = rule.result
            if result.get(code) or rule.holds(result.values) is not False:
                continue
            # O'z qo'shiluvchilaridan yoki o'zi kiradigan yuqori yakundan: qaysi biri ko'proq tenglikni bajarsa.
            values = [] if rule.soft and not result.get(rule.terms[1][0]) else [rule.expected(result.values)]
            values += [r.solve(code, result.values) for r in rules
                       if code in dict(r.terms) and result.get(r.result) and not r.soft]
            before = _state(result.values, rules)
            scored = [(_weighted_gain(before, _state({**result.values, code: v}, rules), rules), -i, v)
                      for i, v in enumerate(values) if v]
            if scored and max(scored)[0] >= 0:
                result.set("missing", section, code, max(scored)[2])
                changed = True
        if not changed:
            return


def _fix_missing_parts(result: Repaired, form: str, section: str, rules: tuple[Identity, ...]) -> None:
    """Bo'sh qo'shiluvchi: yagona nomzod bo'lsa va kamida ikki tenglikni tiklasa."""
    for rule in rules:
        if rule.soft or rule.holds(result.values) is not False:
            continue
        before, options = _state(result.values, rules), []
        for code, _ in rule.terms:
            if result.get(code):
                continue
            value = rule.solve(code, result.values)
            if value > 0 or code not in NON_NEGATIVE[form][section]:
                gain = _gain(before, _state({**result.values, code: value}, rules))
                if gain >= 2:
                    options.append((code, value))
        if len(options) == 1:
            result.set("missing", section, *options[0])


def _fix_swapped(result: Repaired, form: str, section: str, rules: tuple[Identity, ...]) -> None:
    """Yaqin turgan ikki qatorning raqamlari almashib qolgan (masalan, zaxiradan oldingi va keyingi foizli daromad)."""
    order, before = FORM_CODES[form][section], _state(result.values, rules)
    suspects = {code for rule, state in zip(rules, before) if state is False and not rule.soft for code in rule.codes}
    options = []
    for i, first in enumerate(order):
        for second in order[i + 1:i + 4]:
            a, b = result.get(first), result.get(second)
            if not a or not b or close(a, b) or not {first, second} & suspects or PROTECTED[form] in (first, second):
                continue
            swapped = {**result.values, first: b, second: a}
            clean = all(r.holds(swapped) is not False for r in rules if not r.soft and {first, second} & set(r.codes))
            gain = _gain(before, _state(swapped, rules))
            if clean and gain >= 2:
                options.append((gain, first, second))
    if len(options) == 1:
        _, first, second = options[0]
        a, b = result.get(first), result.get(second)
        result.set("shift", section, first, b)
        result.set("shift", section, second, a)


# --- 4. Yagona noto'g'ri raqam --------------------------------------------------------

def _fix_single_value(result: Repaired, form: str, section: str, rules: tuple[Identity, ...]) -> None:
    for _ in range(4):
        before = _state(result.values, rules)
        options: dict[str, tuple[int, float, tuple[str, ...]]] = {}
        for rule, state in zip(rules, before):
            if state is not False or rule.soft:
                continue
            for code in rule.codes:
                value = rule.solve(code, result.values)
                old = result.get(code)
                # Qatorni olib tashlash tenglikni tiklasa (ortiqcha raqam), aniq nol qo'yiladi.
                if abs(value) <= 2 or old and rule.holds({**result.values, code: 0.0}):
                    value = 0.0
                if value and _has_evidence(result, form, section, code, old, value):
                    gain = _gain(before, _state({**result.values, code: value}, rules))
                    if gain > 0 and code != PROTECTED[form]:
                        options[code] = (gain + 1, value, (code,))
                        continue
                if code == PROTECTED[form] and section == "income" or value < 0 and code in NON_NEGATIVE[form][section]:
                    continue
                if section == "income" and code == TAX_LINES[form][1] and value > 0.5 * abs(result.get(TAX_LINES[form][0])):
                    continue
                for codes in {(code,), tuple(_mirrors(result, code, rules))}:
                    candidate = {**result.values, **{c: value for c in codes}}
                    # O'zgargan raqam qatnashgan har bir tenglik bajarilishi shart.
                    if any(code in r.codes and not r.soft and r.holds(candidate) is False for r in rules):
                        continue
                    gain = _gain(before, _state(candidate, rules))
                    if gain > options.get(code, (0, 0.0, ()))[0]:
                        options[code] = (gain, value, codes)
        if not options:
            return
        top = max(option[0] for option in options.values())
        best = [code for code, option in options.items() if option[0] == top]
        required = REQUIRED[form] if section == "balance" else ""
        if required in options and not result.get(required):
            best = [required]
        if len(best) != 1:
            return
        _, value, codes = options[best[0]]
        kind = "extra" if not value else "value" if result.get(best[0]) else "missing"
        for code in codes:
            result.set(kind, section, code, value)


def _has_evidence(result: Repaired, form: str, section: str, code: str, old: float, value: float) -> bool:
    """Hisoblangan qiymat hisobotning o'zida ham bor: qo'shni qator yoki sarlavhada, yoki faqat nol/vergul xatosi."""
    if old and any(close(old * factor, value, 1e-5) for factor in (10, 100, 1000, 0.1, 0.01, 0.001, -1)):
        return True
    if form == "bank" and code.isdigit():
        near = (int(code) + step for step in (-2, -1, 1, 2))
        return any(close(result.get(str(n)), value, 1e-6) for n in near if result.get(str(n)))
    order = FORM_CODES[form][section]
    if code not in order:
        return False
    i = order.index(code)
    return any(close(result.get(c), value, 1e-6) for c in order[max(0, i - 1):i + 2] if c != code and result.get(c))


def _mirrors(result: Repaired, code: str, rules: tuple[Identity, ...]) -> list[str]:
    """Bir xil yozilgan ketma-ket yakunlar (masalan, soliq nol bo'lsa 287 = 289) birga o'zgaradi."""
    totals = [rule.result for rule in rules]
    if code not in totals or not result.get(code):
        return [code]
    linked = [rule.result for rule in rules if code in dict(rule.terms) and result.get(rule.result) == result.get(code)]
    return [code, *(c for c in linked if c not in PROTECTED.values())]


# --- 5. Siljigan qatorlar ----------------------------------------------------------------

def _fix_shift(result: Repaired, form: str, section: str, rules: tuple[Identity, ...]) -> None:
    """Raqamlar bir-ikki qatorga siljib yozilgan bo'lsa, butun oraliqni joyiga qaytarish."""
    before = _state(result.values, rules)
    if sum(state is False for state in before) < 3:
        return
    order = FORM_CODES[form][section]
    filled = [i for i, code in enumerate(order) if result.get(code)]
    best = None
    for step in (1, -1, 2, -2):
        for a, first in enumerate(filled):
            for last in filled[a + 2:]:
                candidate = _shifted(result.values, order, first, last, step)
                if candidate is None:
                    continue
                gain = _gain(before, _state(candidate, rules))
                if gain >= 3 and (best is None or (gain, first - last) > best[0]):
                    best = ((gain, first - last), candidate, f"{order[first]}-{order[last]}")
    if best:
        result.fixes.append(Fix("shift", section, note=best[2]))
        result.values = best[1]


def _shifted(values: dict[str, float], order: tuple[str, ...], first: int, last: int, step: int) -> dict[str, float] | None:
    """[first..last] oralig'ini `step` qator yuqoriga ko'chirish; chetdagi joylar bo'sh bo'lishi shart."""
    span = range(first, last + 1)
    targets = [i - step for i in span]
    if targets[0] < 0 or targets[-1] >= len(order) or any(values.get(order[i]) for i in targets if i not in span):
        return None
    moved = dict(values)
    for i in span:
        moved[order[i]] = 0.0
    for i in span:
        moved[order[i - step]] = values.get(order[i]) or 0.0
    return moved
