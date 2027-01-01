"""API javobini (JSON) yagona ko'rinishga keltirish.

Avval `Sheet`: satr kodi -> qiymat (balans va moliyaviy natija alohida). Bozor bazasi ham
shu ko'rinishda saqlanadi, shuning uchun ilova va baza bitta yo'ldan o'tadi.
Keyin `Statement`: xatolari tuzatilgan, ko'rsatkichlarga ajratilgan hisobot. Summalar ming so'mda.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .periods import Period
from .repair import Fix, close, repair
from .schemas import COST_CODES, FORM_CODES, FORMS, INNER_COLUMN_CODES, RESULT_CODES, Form

# Jami aktivlar va jami passivlar satri.
TOTALS = {"bank": ("208", "234"), "microfinance": ("120", "370"), "jsc": ("400", "780"), "insurance": ("490", "1200")}
VALUE_KEYS = ("value", "value1", "value2", "value3", "value4")


@dataclass
class Sheet:
    form: str
    kind: str
    balance: dict[str, float] = field(default_factory=dict)
    begin: dict[str, float] = field(default_factory=dict)  # davr boshi qoldig'i
    income: dict[str, float] = field(default_factory=dict)
    income_previous: dict[str, float] = field(default_factory=dict)  # o'tgan yilning shu davri
    used_begin_column: bool = False


@dataclass(frozen=True)
class Mismatch:
    """Tuzatib bo'lmagan nomuvofiqlik: yakun satri qo'shiluvchilariga teng emas."""
    section: str  # balance | income
    code: str
    value: float
    expected: float


@dataclass
class Statement:
    form: Form
    kind: str
    period: Period
    metrics: dict[str, float]
    sheet: Sheet
    organization: dict = field(default_factory=dict)
    titles: dict[str, dict[str, str]] = field(default_factory=dict)
    report_id: int | None = None
    pub_date: str | None = None
    source_url: str | None = None
    audit_report_url: str | None = None
    # Hisobotning o'zidagi o'tgan yil ustunlaridan tiklangan bo'lsa True.
    is_comparative: bool = False
    fixes: list[Fix] = field(default_factory=list)
    broken: list[Mismatch] = field(default_factory=list)

    def get(self, key: str) -> float | None:
        return self.metrics.get(key)

    @property
    def is_empty(self) -> bool:
        return (self.metrics.get("total_assets") or 0) <= 2 and abs(self.metrics.get("net_profit") or 0) <= 2

    def as_previous(self) -> "Statement | None":
        """Hisobotdagi taqqoslama ustunlardan o'tgan yil hisobotini tiklash.

        "Davr boshi" qoldig'i faqat yillik hisobotda o'tgan yil yakuniga teng.
        """
        sheet = Sheet(self.sheet.form, self.kind, income=dict(self.sheet.income_previous),
                      balance=dict(self.sheet.begin) if self.kind == "annual" else {})
        if not any(sheet.balance.values()) and not any(sheet.income.values()):
            return None
        return build_statement(sheet, self.period.previous_year(), organization=self.organization,
                               report_id=self.report_id, pub_date=self.pub_date, source_url=self.source_url,
                               is_comparative=True)


def to_number(value) -> float | None:
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    try:
        return float(str(value).replace("\u00a0", "").replace(" ", "").replace(",", "."))
    except ValueError:
        return None


# --- JSON -> ixcham satrlar -> Sheet ---------------------------------------------

def compact_rows(rows: list[dict] | None, form_key: str) -> list[list]:
    """Faqat kod va noldan farqli qiymatlar: [kod, qiymat] yoki [kod, value1, value2, ...]."""
    id_field = FORMS[form_key].id_field
    result = []
    for row in rows or []:
        code = row.get(id_field)
        values = [to_number(row[k]) or 0 for k in VALUE_KEYS if k in row]
        if code is not None and str(code).strip() and any(values):
            result.append([str(code).strip(), *(int(v) if float(v).is_integer() else v for v in values)])
    return result


def payload_rows(payload: dict, kind: str) -> tuple[list[dict], list[dict]]:
    prefix = "quarter_" if kind == "quarter" else ""
    return payload.get(f"{prefix}balance_sheet_report") or [], payload.get(f"{prefix}financial_results_report") or []


def read_sheet(balance: list[list], income: list[list], form_key: str, kind: str) -> Sheet:
    sheet = Sheet(form_key, kind)
    for code, *values in balance:
        if code == "000" or sheet.balance.get(code):
            continue
        if len(values) == 1:
            sheet.balance[code] = values[0]
            continue
        start, end = values[0], values[1]
        if form_key == "microfinance" and code in INNER_COLUMN_CODES:
            end = end or start
        sheet.balance[code], sheet.begin[code] = end, start

    _merge_debit_credit(sheet, *TOTALS[form_key])
    # Ustun almashgan: butun balans yoki uning bir tomoni (aktiv, passiv) faqat birinchi ustunga yozilgan.
    order = FORM_CODES[form_key]["balance"]
    split = order.index(TOTALS[form_key][0]) + 1
    for side in (order[:split], order[split:]):
        if any(sheet.begin.get(c) for c in side) and not any(sheet.balance.get(c) for c in side):
            sheet.used_begin_column = True
            for code in side:
                if code in sheet.begin:
                    sheet.balance[code], sheet.begin[code] = sheet.begin[code], 0.0

    for code, *values in income:
        if code == "000" or sheet.income.get(code):
            continue
        if len(values) == 1:
            sheet.income[code] = values[0]
        elif len(values) >= 4:
            sheet.income[code] = _signed(form_key, code, values[2], values[3])
            sheet.income_previous[code] = _signed(form_key, code, values[0], values[1])
    return sheet


def _merge_debit_credit(sheet: Sheet, assets: str, passive: str) -> None:
    """Ustunlar "davr boshi / oxiri" emas, "debet / kredit" deb tushunilgan: aktivlar birinchisida, passivlar ikkinchisida."""
    total = sheet.begin.get(assets)
    if not total or sheet.balance.get(assets) or not close(total, sheet.balance.get(passive) or 0.0):
        return
    for code, value in sheet.begin.items():
        sheet.balance[code] = sheet.balance.get(code) or value
    sheet.begin, sheet.used_begin_column = {}, True


def _signed(form_key: str, code: str, income: float, expense: float) -> float:
    """2-shaklda har davr uchun "daromad (foyda)" va "xarajat (zarar)" ustunlari bor.

    Zarar ba'zi hisobotlarda musbat, ba'zilarida manfiy yoziladi - natija bir xil bo'lishi kerak.
    """
    if code in RESULT_CODES[form_key]:
        return income - (expense if code in ("014", "015", "016", "017", "018") else abs(expense))
    if code in COST_CODES[form_key]:
        return abs(expense) or abs(income)
    return income or abs(expense)


# --- Sheet -> Statement ------------------------------------------------------------

def build_statement(sheet: Sheet, period: Period, *, organization: dict | None = None, **details) -> Statement:
    """Xatolarni tuzatib, satr kodlarini ko'rsatkichlarga aylantirish."""
    form = FORMS[sheet.form]
    balance = repair(sheet.balance, sheet.form, "balance")
    income = repair(sheet.income, sheet.form, "income")
    metrics: dict[str, float] = {}
    for line in form.lines:
        source = balance.values if line.kind == "stock" else income.values
        if any(source.values()):
            metrics[line.key] = sum(source.get(code) or 0.0 for code in line.code.split("+"))
    if not metrics.get("equity"):  # aynan nol kapital bo'lmaydi: qator to'ldirilmagan
        metrics.pop("equity", None)
    return Statement(
        form=form, kind=sheet.kind, period=period, metrics=metrics, sheet=sheet, organization=organization or {},
        fixes=[*balance.fixes, *income.fixes],
        broken=[Mismatch(section, rule.result, part.get(rule.result), rule.expected(part.values))
                for section, part in (("balance", balance), ("income", income)) for rule in part.broken],
        **details)


def parse_statement(payload: dict, form_key: str, kind: str, period: Period, source_url: str | None = None) -> Statement:
    balance, income = payload_rows(payload, kind)
    id_field = FORMS[form_key].id_field
    titles = {name: {str(r.get(id_field)): " ".join(str(r.get("title") or "").split()) for r in rows
                     if str(r.get(id_field)) not in ("000", "None")}
              for name, rows in (("balance", balance), ("income", income))}
    sheet = read_sheet(compact_rows(balance, form_key), compact_rows(income, form_key), form_key, kind)
    organization = payload.get("organization")
    return build_statement(sheet, period, organization=organization if isinstance(organization, dict) else {},
                           titles=titles, report_id=payload.get("id"), pub_date=payload.get("pub_date"),
                           source_url=source_url, audit_report_url=payload.get("int_report"))
