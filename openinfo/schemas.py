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
    """Nomi `locales/metrics.txt` da: metric.<key>."""
    key: str
    code: str  # "120+130" bo'lsa - satrlar yig'indisi
    kind: str


@dataclass(frozen=True)
class Form:
    key: str
    family: str  # credit | industrial | insurance
    id_field: str
    lines: tuple[Line, ...]


def _lines(kind: str, *rows: tuple[str, str]) -> tuple[Line, ...]:
    return tuple(Line(key, code, kind) for key, code in rows)


BANK = Form("bank", "credit", "title_id", (
    *_lines(
        "stock",
        ("cash", "179"),
        ("central_bank", "180"),
        ("other_banks", "181"),
        ("trading", "186"),
        ("investments", "189"),
        ("repo_assets", "190"),
        ("gross_loans", "192"),
        ("gross_leasing", "193"),
        ("loan_reserve", "194"),
        ("net_loans", "195"),
        ("fixed_assets", "200"),
        ("interest_receivable", "201"),
        ("other_property", "206"),
        ("other_assets", "207"),
        ("total_assets", "208"),
        ("demand_deposits", "211"),
        ("savings_deposits", "212"),
        ("term_deposits", "213"),
        ("due_central_bank", "214"),
        ("due_banks", "215"),
        ("repo_liabilities", "216"),
        ("borrowings", "217"),
        ("subordinated", "218"),
        ("interest_payable", "219"),
        ("other_liabilities", "220"),
        ("total_liabilities", "221"),
        ("charter_capital", "223"),
        ("reserve_capital", "227"),
        ("retained_earnings", "232"),
        ("equity", "233"),
    ),
    *_lines("income", ("interest_income", "246"), ("loan_interest", "243")),
    *_lines("cost", ("interest_expense", "258")),
    *_lines("result",
            ("nii", "259"),
            ("nii_after", "261")),
    *_lines("income",
            ("nonint_income", "268"),
            ("fee_income", "263"),
            ("fx_income", "264")),
    *_lines("cost",
            ("nonint_expense", "275"),
            ("opex", "285"),
            ("staff_cost", "278"),
            ("other_provisions", "286")),
    *_lines("result", ("pbt", "287")),
    *_lines("cost", ("tax", "288")),
    *_lines("result", ("net_profit", "292")),
))

MICROFINANCE = Form("microfinance", "credit", "tnum", (
    *_lines(
        "stock",
        ("cash", "010"),
        ("other_banks", "020"),
        ("interest_receivable", "030"),
        ("factoring", "040"),
        ("gross_loans", "050"),
        ("loan_reserve", "051"),
        ("net_loans", "052"),
        ("net_leasing", "062"),
        ("investments", "072"),
        ("fixed_assets", "080"),
        ("intangibles", "090"),
        ("other_property", "102"),
        ("other_assets", "110"),
        ("total_assets", "120"),
        ("borrowings", "210"),
        ("bonds", "230"),
        ("interest_payable", "240"),
        ("other_liabilities", "270"),
        ("total_liabilities", "280"),
        ("charter_capital", "310"),
        ("reserve_capital", "330"),
        ("retained_earnings", "340"),
        ("equity", "360"),
    ),
    *_lines("income", ("interest_income", "180"), ("loan_interest", "120+130+140+150")),  # to'rt turdagi qarz oluvchilar
    *_lines("cost", ("interest_expense", "270")),
    *_lines("result",
            ("nii", "310"),
            ("nii_after", "330")),
    *_lines("income",
            ("nonint_income", "470"),
            ("fee_income", "430"),
            ("fx_income", "440")),
    *_lines("cost",
            ("nonint_expense", "550"),
            ("opex", "780"),
            ("staff_cost", "710"),
            ("other_provisions", "800")),
    *_lines("result", ("pbt", "900")),
    *_lines("cost", ("tax", "1000")),
    *_lines("result", ("net_profit", "1200")),
))

JSC = Form("jsc", "industrial", "tnum", (
    *_lines(
        "stock",
        ("fixed_assets_cost", "010"),
        ("depreciation", "011"),
        ("fixed_assets", "012"),
        ("intangibles", "022"),
        ("long_investments", "030"),
        ("capex", "100"),
        ("noncurrent_assets", "130"),
        ("inventories", "140"),
        ("receivables", "210"),
        ("overdue_receivables", "211"),
        ("trade_receivables", "220"),
        ("cash", "320"),
        ("short_investments", "370"),
        ("current_assets", "390"),
        ("total_assets", "400"),
        ("charter_capital", "410"),
        ("reserve_capital", "430"),
        ("retained_earnings", "450"),
        ("equity", "480"),
        ("long_liabilities", "490"),
        ("long_bank_loans", "570"),
        ("long_loans", "580"),
        ("current_liabilities", "600"),
        ("overdue_payables", "602"),
        ("trade_payables", "610"),
        ("short_bank_loans", "730"),
        ("short_loans", "740"),
        ("current_debt_part", "750"),
        ("total_liabilities", "770"),
    ),
    *_lines("income", ("revenue", "010")),
    *_lines("cost", ("cogs", "020")),
    *_lines("result", ("gross_profit", "030")),
    *_lines("cost",
            ("period_expenses", "040"),
            ("selling_expenses", "050"),
            ("admin_expenses", "060"),
            ("other_opex", "070")),
    *_lines("income", ("other_income", "090")),
    *_lines("result", ("operating_profit", "100")),
    *_lines("income",
            ("financial_income", "110"),
            ("fx_gain", "150")),
    *_lines("cost",
            ("financial_expense", "170"),
            ("interest_cost", "180"),
            ("fx_loss", "200")),
    *_lines("result",
            ("extraordinary", "230"),
            ("pbt", "240")),
    *_lines("cost",
            ("tax", "250"),
            ("other_tax", "260")),
    *_lines("result", ("net_profit", "270")),
))

INSURANCE = Form("insurance", "insurance", "tnum", (
    *_lines(
        "stock",
        ("fixed_assets", "012"),
        ("long_investments", "030"),
        ("noncurrent_assets", "130"),
        ("inventories", "140"),
        ("receivables", "190"),
        ("overdue_receivables", "191"),
        ("cash", "410"),
        ("short_investments", "460"),
        ("current_assets", "480"),
        ("total_assets", "490"),
        ("charter_capital", "500"),
        ("reserve_capital", "520"),
        ("retained_earnings", "540"),
        ("equity", "570"),
        ("gross_reserves", "580"),
        ("reinsurers_share", "670"),
        ("net_reserves", "720"),
        ("long_liabilities", "730"),
        ("current_liabilities", "930"),
        ("overdue_payables", "932"),
        ("total_liabilities", "1190"),
    ),
    *_lines("income",
            ("direct_premiums", "011"),
            ("accepted_premiums", "013")),
    *_lines("cost", ("ceded_premiums", "012")),
    *_lines("income", ("revenue", "060")),
    *_lines("cost", ("cogs", "070")),
    *_lines("result", ("gross_profit", "080")),
    *_lines("cost",
            ("period_expenses", "090"),
            ("admin_expenses", "110")),
    *_lines("income", ("other_income", "140")),
    *_lines("result", ("operating_profit", "150")),
    *_lines("income", ("financial_income", "160")),
    *_lines("cost",
            ("financial_expense", "220"),
            ("interest_cost", "230")),
    *_lines("result",
            ("extraordinary", "280"),
            ("pbt", "290")),
    *_lines("cost",
            ("tax", "300"),
            ("other_tax", "310")),
    *_lines("result", ("net_profit", "320")),
))

FORMS: dict[str, Form] = {f.key: f for f in (BANK, MICROFINANCE, JSC, INSURANCE)}

# Mikromoliya shaklida ba'zi "brutto / zaxira" satrlari ichki ustunga (value1) yoziladi.
INNER_COLUMN_CODES = {"050", "051", "060", "061", "070", "071", "100", "101", "311", "312", "331", "332"}


def _codes(text: str) -> tuple[str, ...]:
    return tuple(text.split())


def _range(first: int, last: int) -> tuple[str, ...]:
    return tuple(str(n) for n in range(first, last + 1))


# Shakldagi satrlar ketma-ketligi: siljigan qatorlarni aniqlash uchun.
FORM_CODES: dict[str, dict[str, tuple[str, ...]]] = {
    "bank": {"balance": tuple(c for c in _range(179, 234) if c not in ("209", "210")),
             "income": tuple(c for c in _range(236, 292) if c not in ("247", "262", "269", "277"))},
    "microfinance": {
        "balance": _codes("010 020 030 040 050 051 052 060 061 062 070 071 072 080 090 100 101 102 110 120 210 220 230 240 "
                          "250 260 270 280 310 311 312 320 330 331 332 340 350 360 370"),
        "income": _codes("110 120 130 140 150 160 170 180 210 220 230 240 250 260 270 310 320 330 410 420 430 440 450 460 "
                         "470 510 520 530 540 550 600 710 720 730 740 750 760 770 780 800 900 1000 1100 1110 1200")},
    "jsc": {
        "balance": _codes("010 011 012 020 021 022 030 040 050 060 070 080 090 100 110 111 120 130 140 150 160 170 180 190 "
                          "200 210 211 220 230 240 250 260 270 280 290 300 310 320 330 340 350 360 370 380 390 400 410 420 "
                          "430 440 450 460 470 480 490 491 492 500 510 520 530 540 550 560 570 580 590 600 601 602 610 620 "
                          "630 640 650 660 670 680 690 700 710 720 730 740 750 760 770 780"),
        "income": _codes("010 020 030 040 050 060 070 080 090 100 110 120 130 140 150 160 170 180 190 200 210 220 230 240 "
                         "250 260 270")},
    "insurance": {
        "balance": _codes("010 011 012 020 021 022 030 040 050 060 070 080 090 100 110 120 130 140 150 160 170 180 190 191 "
                          "200 210 220 230 240 250 260 270 280 290 300 310 320 330 340 350 360 370 380 390 400 410 420 430 "
                          "440 450 460 470 480 490 500 510 520 530 540 550 560 570 580 590 600 610 620 630 640 650 660 670 "
                          "680 690 700 710 720 730 731 740 750 760 770 780 790 800 810 820 830 840 850 860 870 880 890 900 "
                          "910 920 930 931 932 940 950 960 970 980 990 1000 1010 1020 1030 1040 1050 1060 1070 1080 1090 "
                          "1100 1110 1120 1130 1140 1150 1160 1170 1180 1190 1200"),
        "income": _codes("010 011 012 013 014 015 016 017 018 019 020 030 040 050 060 070 080 090 100 110 120 130 140 150 "
                         "160 170 180 190 200 210 220 230 240 250 260 270 280 290 300 310 320")},
}

# Moliyaviy natija satrlari: foyda/zarar bo'lishi mumkin bo'lganlari va xarajatlar.
RESULT_CODES: dict[str, frozenset[str]] = {
    "jsc": frozenset(_codes("030 100 220 230 240 270")),
    "insurance": frozenset(_codes("010 014 015 016 017 018 060 080 150 270 280 290 320")),
}
COST_CODES: dict[str, frozenset[str]] = {
    "bank": frozenset((*_range(247, 258), "260", *_range(269, 275), *_range(277, 286), "288")),
    "microfinance": frozenset(_codes("210 220 230 240 250 260 270 320 510 520 530 540 550 710 720 730 740 750 760 770 780 "
                                     "800 1000")),
    "jsc": frozenset(_codes("020 040 050 060 070 080 170 180 190 200 210 250 260")),
    "insurance": frozenset(_codes("012 070 090 100 110 120 130 220 230 240 250 260 300 310")),
}

_CAN_BE_NEGATIVE = {
    "bank": {"226", "231", "232", "233", "227"}, "microfinance": {"320", "330", "332", "340", "350", "360"},
    "jsc": {"420", "430", "450", "460", "480"}, "insurance": {"510", "520", "540", "550", "570", "720"},
}
NON_NEGATIVE: dict[str, dict[str, frozenset[str]]] = {
    form: {"balance": frozenset(codes["balance"]) - _CAN_BE_NEGATIVE[form], "income": COST_CODES[form]}
    for form, codes in FORM_CODES.items()
}
