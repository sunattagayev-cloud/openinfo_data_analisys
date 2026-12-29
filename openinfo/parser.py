"""API javobini (JSON) yagona `Statement` ko'rinishiga keltirish.

Barcha summalar ming so'mda saqlanadi - hisobot shakllarining o'z birligi.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .periods import Period, detect_period
from .schemas import FORMS, INNER_COLUMN_CODES, Form


@dataclass
class RawLine:
    code: str
    title: str
    value: float | None
    is_total: bool


@dataclass
class Statement:
    form: Form
    kind: str
    period: Period
    metrics: dict[str, float]
    balance_lines: list[RawLine] = field(default_factory=list)
    income_lines: list[RawLine] = field(default_factory=list)
    organization: dict = field(default_factory=dict)
    report_id: int | None = None
    pub_date: str | None = None
    source_url: str | None = None
    audit_report_url: str | None = None
    # Hisobotning o'zidagi o'tgan yil ustunlaridan tiklangan bo'lsa True.
    is_comparative: bool = False
    # Shu hisobot ichida keltirilgan o'tgan yil ma'lumotlari.
    comparative: dict[str, float] = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)

    def get(self, key: str) -> float | None:
        return self.metrics.get(key)

    def as_previous(self) -> "Statement | None":
        """Joriy hisobotdagi taqqoslama ustunlardan o'tgan yil hisobotini tiklash."""
        if not self.comparative:
            return None
        return Statement(form=self.form, kind=self.kind, period=self.period.previous_year(),
                         metrics=dict(self.comparative), organization=self.organization,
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


def parse_statement(payload: dict, form_key: str, kind: str, source_url: str | None = None) -> Statement:
    form = FORMS[form_key]
    prefix = "quarter_" if kind == "quarter" else ""
    balance = payload.get(f"{prefix}balance_sheet_report") or []
    income = payload.get(f"{prefix}financial_results_report") or []
    notes: list[str] = []

    period = detect_period(payload, kind)
    if period is None:
        raise ValueError("Hisobot davri aniqlanmadi")

    total_code = next(line.code for line in form.lines if line.key == "total_assets")
    end_column = "value2"
    totals = [row for row in balance if _code(row, form) == total_code]
    if totals and "value2" in totals[0] and not to_number(totals[0]["value2"]) and to_number(totals[0].get("value1")):
        end_column = "value1"
        notes.append("Balansda davr oxiri ustuni bo'sh, shuning uchun to'ldirilgan yagona ustun olindi.")

    metrics: dict[str, float] = {}
    comparative: dict[str, float] = {}
    balance_index, income_index = _index(balance, form), _index(income, form)
    for line in form.lines:
        if line.kind == "stock":
            row = balance_index.get(line.code)
            if row is None:
                continue
            value, start = _balance_value(row, form, end_column), to_number(row.get("value1"))
            # Faqat yillik hisobotda "davr boshi" o'tgan yil yakuniga teng.
            if kind == "annual" and start is not None and end_column == "value2":
                comparative[line.key] = start
        else:
            row = income_index.get(line.code)
            if row is None:
                continue
            value = _income_value(row, line.kind, "value3", "value4")
            if "value3" in row:
                previous = _income_value(row, line.kind, "value1", "value2")
                if previous is not None:
                    comparative[line.key] = previous
        if value is not None:
            metrics[line.key] = value

    # O'tgan yil ustunlari umuman to'ldirilmagan bo'lsa, ularni ishlatmaymiz.
    if not any(comparative.get(k) for k in ("total_assets", "revenue", "net_profit")):
        comparative = {}

    return Statement(
        form=form, kind=kind, period=period, metrics=metrics, comparative=comparative, notes=notes,
        balance_lines=[RawLine(_code(r, form), _title(r), _balance_value(r, form, end_column), _is_total(r))
                       for r in balance if not _is_header(r)],
        income_lines=[RawLine(_code(r, form), _title(r), _raw_income(r), _is_total(r))
                      for r in income if not _is_header(r)],
        organization=payload.get("organization") if isinstance(payload.get("organization"), dict) else {},
        report_id=payload.get("id"), pub_date=payload.get("pub_date"), source_url=source_url,
        audit_report_url=payload.get("int_report"),
    )


def _code(row: dict, form: Form) -> str:
    value = row.get(form.id_field)
    return "" if value is None else str(value).strip()


def _index(rows: list[dict], form: Form) -> dict[str, dict]:
    """Kod bo'yicha indeks. Takrorlangan satrlardan noldan farqlisi olinadi."""
    index: dict[str, dict] = {}
    for row in rows:
        code = _code(row, form)
        if code and code != "000" and (code not in index or not _has_value(index[code])):
            index[code] = row
    return index


def _has_value(row: dict) -> bool:
    return any(to_number(row.get(k)) for k in ("value", "value1", "value2", "value3", "value4"))


def _balance_value(row: dict, form: Form, end_column: str) -> float | None:
    if "value" in row:
        return to_number(row["value"])
    value = to_number(row.get(end_column))
    if not value and form.key == "microfinance" and _code(row, form) in INNER_COLUMN_CODES:
        return to_number(row.get("value1")) or value
    return value


def _income_value(row: dict, kind: str, income_col: str, expense_col: str) -> float | None:
    """2-shaklda har davr uchun "daromad (foyda)" va "xarajat (zarar)" ustunlari bor.

    Zarar ba'zi hisobotlarda musbat, ba'zilarida manfiy yoziladi - natija bir xil bo'lishi kerak.
    """
    if "value" in row:
        value = to_number(row["value"])
        return abs(value) if value is not None and kind == "cost" else value
    income, expense = to_number(row.get(income_col)), to_number(row.get(expense_col))
    if income is None and expense is None:
        return None
    income, expense = income or 0.0, expense or 0.0
    if kind == "result":
        return income - abs(expense)
    if kind == "cost":
        return abs(expense) or abs(income)
    return income or abs(expense)


def _raw_income(row: dict) -> float | None:
    if "value" in row:
        return to_number(row["value"])
    income, expense = to_number(row.get("value3")) or 0.0, to_number(row.get("value4")) or 0.0
    title = _title(row).lower()
    if title.startswith("результат"):
        return income - expense
    if "убыт" in title and not title.startswith("убытки"):
        return income - abs(expense)
    return income or expense


def _title(row: dict) -> str:
    return " ".join(str(row.get("title") or "").split())


def _is_total(row: dict) -> bool:
    return bool(row.get("is_highlight"))


def _is_header(row: dict) -> bool:
    return str(row.get("tnum") or "") == "000" or (bool(row.get("is_title")) and not _has_value(row))
