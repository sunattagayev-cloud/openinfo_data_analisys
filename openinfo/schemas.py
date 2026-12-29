"""Hisobot shakllari: qaysi satr kodi qaysi ko'rsatkichga to'g'ri keladi.

Bank hisobotida satr `title_id` orqali, qolganlarida `tnum` (satr kodi) orqali
topiladi. Bank va mikromoliya kalitlari ataylab bir xil: mikromoliya tashkiloti
o'tgan yili bank shaklida, bu yil yangi shaklda topshirgan bo'lsa ham solishtirish mumkin.

Satr turi (kind):
  stock  - balans qoldig'i
  income - daromad, cost - xarajat (doim musbat saqlanadi)
  result - foyda yoki zarar (ishorali)
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Line:
    key: str
    code: str
    kind: str
    label: str


@dataclass(frozen=True)
class Form:
    key: str
    family: str  # credit | industrial | insurance
    id_field: str
    lines: tuple[Line, ...]


def _lines(kind: str, *rows: tuple[str, str, str]) -> tuple[Line, ...]:
    return tuple(Line(key, code, kind, label) for key, code, label in rows)


BANK = Form("bank", "credit", "title_id", (
    *_lines(
        "stock",
        ("cash", "179", "Naqd pul"),
        ("central_bank", "180", "Markaziy bankdagi mablag'lar"),
        ("other_banks", "181", "Boshqa banklardagi mablag'lar"),
        ("trading", "186", "Oldi-sotdi hisobvaraqlari, sof"),
        ("investments", "189", "Investitsiyalar, sof"),
        ("repo_assets", "190", "REPO bo'yicha sotib olingan qimmatli qog'ozlar"),
        ("gross_loans", "192", "Kreditlar, brutto"),
        ("gross_leasing", "193", "Lizing, brutto"),
        ("loan_reserve", "194", "Kredit yo'qotishlari zaxirasi"),
        ("net_loans", "195", "Kreditlar va lizing, sof"),
        ("fixed_assets", "200", "Asosiy vositalar, sof"),
        ("interest_receivable", "201", "Olinadigan hisoblangan foizlar"),
        ("other_property", "206", "Bankning boshqa xususiy mulki, sof"),
        ("other_assets", "207", "Boshqa aktivlar"),
        ("total_assets", "208", "Jami aktivlar"),
        ("demand_deposits", "211", "Talab qilib olinguncha depozitlar"),
        ("savings_deposits", "212", "Jamg'arma depozitlari"),
        ("term_deposits", "213", "Muddatli depozitlar"),
        ("due_central_bank", "214", "Markaziy bankka to'lanadigan mablag'lar"),
        ("due_banks", "215", "Boshqa banklarga to'lanadigan mablag'lar"),
        ("repo_liabilities", "216", "REPO majburiyatlari"),
        ("borrowings", "217", "Olingan kreditlar va lizing"),
        ("subordinated", "218", "Subordinar qarzlar"),
        ("interest_payable", "219", "To'lanadigan hisoblangan foizlar"),
        ("other_liabilities", "220", "Boshqa majburiyatlar"),
        ("total_liabilities", "221", "Jami majburiyatlar"),
        ("charter_capital", "223", "Ustav kapitali"),
        ("reserve_capital", "227", "Zaxira kapitali"),
        ("retained_earnings", "232", "Taqsimlanmagan foyda"),
        ("equity", "233", "O'z kapitali"),
    ),
    *_lines("income", ("interest_income", "246", "Foizli daromadlar")),
    *_lines("cost", ("interest_expense", "258", "Foizli xarajatlar")),
    *_lines("result",
            ("nii", "259", "Sof foizli daromad"),
            ("nii_after", "261", "Zaxiradan keyingi sof foizli daromad")),
    *_lines("income",
            ("nonint_income", "268", "Foizsiz daromadlar"),
            ("fee_income", "263", "Komissiya daromadlari"),
            ("fx_income", "264", "Valyuta operatsiyalaridan foyda")),
    *_lines("cost",
            ("nonint_expense", "275", "Foizsiz xarajatlar"),
            ("opex", "285", "Operatsion xarajatlar"),
            ("staff_cost", "278", "Xodimlar xarajatlari"),
            ("other_provisions", "286", "Kreditga bog'liq bo'lmagan yo'qotishlar")),
    *_lines("result", ("pbt", "287", "Soliqqacha foyda")),
    *_lines("cost", ("tax", "288", "Foyda solig'i")),
    *_lines("result", ("net_profit", "292", "Sof foyda")),
))

MICROFINANCE = Form("microfinance", "credit", "tnum", (
    *_lines(
        "stock",
        ("cash", "010", "Naqd pul"),
        ("other_banks", "020", "Banklardagi mablag'lar"),
        ("interest_receivable", "030", "Olinadigan hisoblangan foizlar"),
        ("factoring", "040", "Faktoring"),
        ("gross_loans", "050", "Kreditlar, brutto"),
        ("loan_reserve", "051", "Kredit yo'qotishlari zaxirasi"),
        ("net_loans", "052", "Kreditlar, sof"),
        ("net_leasing", "062", "Lizing, sof"),
        ("investments", "072", "Investitsiyalar, sof"),
        ("fixed_assets", "080", "Asosiy vositalar, sof"),
        ("intangibles", "090", "Nomoddiy aktivlar"),
        ("other_property", "102", "Boshqa xususiy mulk, sof"),
        ("other_assets", "110", "Boshqa aktivlar"),
        ("total_assets", "120", "Jami aktivlar"),
        ("borrowings", "210", "Olingan kreditlar va qarzlar"),
        ("bonds", "230", "Chiqarilgan obligatsiyalar"),
        ("interest_payable", "240", "To'lanadigan foizlar"),
        ("other_liabilities", "270", "Boshqa majburiyatlar"),
        ("total_liabilities", "280", "Jami majburiyatlar"),
        ("charter_capital", "310", "Ustav kapitali"),
        ("reserve_capital", "330", "Zaxira kapitali"),
        ("retained_earnings", "340", "Taqsimlanmagan foyda"),
        ("equity", "360", "O'z kapitali"),
    ),
    *_lines("income", ("interest_income", "180", "Foizli daromadlar")),
    *_lines("cost", ("interest_expense", "270", "Foizli xarajatlar")),
    *_lines("result",
            ("nii", "310", "Sof foizli daromad"),
            ("nii_after", "330", "Zaxiradan keyingi sof foizli daromad")),
    *_lines("income",
            ("nonint_income", "470", "Foizsiz daromadlar"),
            ("fee_income", "430", "Komissiya va vositachilik daromadlari")),
    *_lines("cost",
            ("nonint_expense", "550", "Foizsiz xarajatlar"),
            ("opex", "780", "Operatsion xarajatlar"),
            ("staff_cost", "710", "Xodimlar xarajatlari"),
            ("other_provisions", "800", "Kreditga bog'liq bo'lmagan yo'qotishlar")),
    *_lines("result", ("pbt", "900", "Soliqqacha foyda")),
    *_lines("cost", ("tax", "1000", "Foyda solig'i")),
    *_lines("result", ("net_profit", "1200", "Sof foyda")),
))

JSC = Form("jsc", "industrial", "tnum", (
    *_lines(
        "stock",
        ("fixed_assets", "012", "Asosiy vositalar, qoldiq qiymati"),
        ("intangibles", "022", "Nomoddiy aktivlar"),
        ("long_investments", "030", "Uzoq muddatli investitsiyalar"),
        ("capex", "100", "Kapital qo'yilmalar"),
        ("noncurrent_assets", "130", "Uzoq muddatli aktivlar"),
        ("inventories", "140", "Tovar-moddiy zaxiralar"),
        ("receivables", "210", "Debitorlik qarzi"),
        ("overdue_receivables", "211", "Muddati o'tgan debitorlik"),
        ("trade_receivables", "220", "Xaridorlar qarzi"),
        ("cash", "320", "Pul mablag'lari"),
        ("short_investments", "370", "Qisqa muddatli investitsiyalar"),
        ("current_assets", "390", "Joriy aktivlar"),
        ("total_assets", "400", "Jami aktivlar"),
        ("charter_capital", "410", "Ustav kapitali"),
        ("reserve_capital", "430", "Zaxira kapitali"),
        ("retained_earnings", "450", "Taqsimlanmagan foyda"),
        ("equity", "480", "O'z kapitali"),
        ("long_liabilities", "490", "Uzoq muddatli majburiyatlar"),
        ("long_bank_loans", "570", "Uzoq muddatli bank kreditlari"),
        ("long_loans", "580", "Uzoq muddatli qarzlar"),
        ("current_liabilities", "600", "Joriy majburiyatlar"),
        ("overdue_payables", "602", "Muddati o'tgan kreditorlik"),
        ("trade_payables", "610", "Yetkazib beruvchilarga qarz"),
        ("short_bank_loans", "730", "Qisqa muddatli bank kreditlari"),
        ("short_loans", "740", "Qisqa muddatli qarzlar"),
        ("current_debt_part", "750", "Uzoq muddatli qarzning joriy qismi"),
        ("total_liabilities", "770", "Jami majburiyatlar"),
    ),
    *_lines("income", ("revenue", "010", "Sof tushum")),
    *_lines("cost", ("cogs", "020", "Tannarx")),
    *_lines("result", ("gross_profit", "030", "Yalpi foyda")),
    *_lines("cost",
            ("period_expenses", "040", "Davr xarajatlari"),
            ("selling_expenses", "050", "Sotish xarajatlari"),
            ("admin_expenses", "060", "Ma'muriy xarajatlar"),
            ("other_opex", "070", "Boshqa operatsion xarajatlar")),
    *_lines("income", ("other_income", "090", "Asosiy faoliyatning boshqa daromadlari")),
    *_lines("result", ("operating_profit", "100", "Asosiy faoliyat foydasi")),
    *_lines("income",
            ("financial_income", "110", "Moliyaviy daromadlar"),
            ("fx_gain", "150", "Kurs farqidan daromad")),
    *_lines("cost",
            ("financial_expense", "170", "Moliyaviy xarajatlar"),
            ("interest_cost", "180", "Foiz xarajatlari"),
            ("fx_loss", "200", "Kurs farqidan zarar")),
    *_lines("result",
            ("extraordinary", "230", "Favqulodda foyda va zararlar"),
            ("pbt", "240", "Soliqqacha foyda")),
    *_lines("cost",
            ("tax", "250", "Foyda solig'i"),
            ("other_tax", "260", "Foydadan boshqa soliqlar")),
    *_lines("result", ("net_profit", "270", "Sof foyda")),
))

INSURANCE = Form("insurance", "insurance", "tnum", (
    *_lines(
        "stock",
        ("fixed_assets", "012", "Asosiy vositalar, qoldiq qiymati"),
        ("long_investments", "030", "Uzoq muddatli investitsiyalar"),
        ("noncurrent_assets", "130", "Uzoq muddatli aktivlar"),
        ("inventories", "140", "Tovar-moddiy zaxiralar"),
        ("receivables", "190", "Debitorlik qarzi"),
        ("overdue_receivables", "191", "Muddati o'tgan debitorlik"),
        ("cash", "410", "Pul mablag'lari"),
        ("short_investments", "460", "Qisqa muddatli investitsiyalar"),
        ("current_assets", "480", "Joriy aktivlar"),
        ("total_assets", "490", "Jami aktivlar"),
        ("charter_capital", "500", "Ustav kapitali"),
        ("reserve_capital", "520", "Zaxira kapitali"),
        ("retained_earnings", "540", "Taqsimlanmagan foyda"),
        ("equity", "570", "O'z kapitali"),
        ("gross_reserves", "580", "Sug'urta zaxiralari, jami"),
        ("reinsurers_share", "670", "Qayta sug'urtalovchilar ulushi"),
        ("net_reserves", "720", "Sug'urta zaxiralari, sof"),
        ("long_liabilities", "730", "Uzoq muddatli majburiyatlar"),
        ("current_liabilities", "930", "Joriy majburiyatlar"),
        ("overdue_payables", "932", "Muddati o'tgan kreditorlik"),
        ("total_liabilities", "1190", "Jami majburiyatlar (zaxiralarsiz)"),
    ),
    *_lines("income",
            ("direct_premiums", "011", "To'g'ridan-to'g'ri sug'urta mukofotlari"),
            ("accepted_premiums", "013", "Qayta sug'urtaga qabul qilingan mukofotlar")),
    *_lines("cost", ("ceded_premiums", "012", "Qayta sug'urtaga berilgan mukofotlar")),
    *_lines("income", ("revenue", "060", "Sug'urta xizmatlaridan sof tushum")),
    *_lines("cost", ("cogs", "070", "Sug'urta xizmatlari tannarxi")),
    *_lines("result", ("gross_profit", "080", "Yalpi foyda")),
    *_lines("cost",
            ("period_expenses", "090", "Davr xarajatlari"),
            ("admin_expenses", "110", "Ma'muriy xarajatlar")),
    *_lines("income", ("other_income", "140", "Asosiy faoliyatning boshqa daromadlari")),
    *_lines("result", ("operating_profit", "150", "Asosiy faoliyat foydasi")),
    *_lines("income", ("financial_income", "160", "Moliyaviy daromadlar")),
    *_lines("cost",
            ("financial_expense", "220", "Moliyaviy xarajatlar"),
            ("interest_cost", "230", "Foiz xarajatlari")),
    *_lines("result",
            ("extraordinary", "280", "Favqulodda foyda va zararlar"),
            ("pbt", "290", "Soliqqacha foyda")),
    *_lines("cost",
            ("tax", "300", "Foyda solig'i"),
            ("other_tax", "310", "Foydadan boshqa soliqlar")),
    *_lines("result", ("net_profit", "320", "Sof foyda")),
))

FORMS: dict[str, Form] = {f.key: f for f in (BANK, MICROFINANCE, JSC, INSURANCE)}

# Mikromoliya shaklida ba'zi "brutto / zaxira" satrlari ichki ustunga (value1) yoziladi.
INNER_COLUMN_CODES = {"050", "051", "060", "061", "070", "071", "100", "101", "311", "312", "331", "332"}
