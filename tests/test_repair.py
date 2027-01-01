"""Hisobot xatolarini avtomatik tuzatish: asosan saytdagi haqiqiy xatolar."""
from __future__ import annotations

import pytest

from openinfo.analysis import metric
from openinfo.history import normalize_units, partial_balances, restore_partial
from openinfo.parser import build_statement, read_sheet
from openinfo.periods import Period
from openinfo.repair import repair
from openinfo.schemas import FORMS

from .helpers import REAL, parsed, real, real_of
from .samples import ASAKA_2025_BALANCE, ASAKA_2025_INCOME


def kinds(statement):
    return {(f.kind, f.code) for f in statement.fixes}


def test_anorbank_net_loans_are_restored():
    """Brutto kredit va zaxira bor, sof kredit qatori bo'sh: raqam bo'lim sarlavhasiga yozilgan."""
    s = real(1307)
    assert s.get("net_loans") == pytest.approx(s.get("gross_loans") - s.get("loan_reserve"))
    assert ("alias", "195") in kinds(s) and not s.broken


def test_swapped_interest_lines_are_put_back():
    """Anorbank 2023: zaxiradan oldingi va keyingi foizli daromad almashib qolgan."""
    s = real(339)
    assert s.get("nii") == 117451191 and s.get("nii_after") == 69578633
    assert s.get("nii") == pytest.approx(s.get("interest_income") - s.get("interest_expense"))


def test_neighbour_row_is_cleared():
    """O'zIQMK: oldi-sotdi summasi investitsiyalar qatorida ham takrorlangan."""
    s = real(1266)
    assert s.get("trading") > 9e8 and s.get("investments") < 2e6


@pytest.mark.parametrize("report_id", [1174, 1225])
def test_loans_repeated_in_leasing_line_are_counted_once(report_id):
    """Turonbank: kredit summasi lizing qatoriga ham yozilgan, portfel aktivlardan katta chiqib qolardi."""
    s = real(report_id)
    assert ("extra", "193") in kinds(s)
    assert metric(s, "loans_gross_total") == s.get("gross_loans") < s.get("total_assets")
    assert s.get("net_loans") == pytest.approx(s.get("gross_loans") - s.get("loan_reserve"))


def test_real_leasing_is_kept():
    s = real(983)  # Hayot Bank: kredit va lizing alohida
    assert metric(s, "loans_gross_total") == 45801381 + 95073233


def test_empty_equity_is_calculated_or_unknown_but_never_zero():
    restored = next(s for s in real_of("Rishton") if s.period == Period(2024, 3))
    assert restored.get("equity") == pytest.approx(restored.get("total_assets") - restored.get("total_liabilities"))
    assert real(1304).get("equity") is None  # Turonbank: passiv tomoni to'ldirilmagan


@pytest.mark.parametrize("section, code", [("balance", "195"), ("balance", "221"), ("balance", "208"), ("income", "259"), ("income", "287")])
def test_missing_total_is_calculated(section, code):
    values = dict(ASAKA_2025_BALANCE if section == "balance" else ASAKA_2025_INCOME)
    if section == "balance":
        values["186"] -= 98614  # hisobotning o'zidagi kichik tafovut
    expected = values.pop(code)
    fixed = repair(values, "bank", section)
    assert fixed.get(code) == pytest.approx(expected, rel=2e-3)


def test_filled_numbers_of_a_correct_report_are_not_touched():
    """Namunalar qisqartirilgan, shuning uchun bo'sh satrlar hisoblab qo'yilishi mumkin, lekin yozilgan raqam o'zgarmaydi."""
    for endpoint, report_id in (("microfinance_quarter", 66), ("bank_annual", 460)):
        assert all(f.kind == "missing" and not f.old for f in parsed(endpoint, report_id).fixes)


@pytest.mark.parametrize("report", REAL, ids=lambda r: f"{r['endpoint']}-{r['id']}")
def test_net_profit_is_never_replaced(report):
    line = next(line for line in FORMS["bank"].lines if line.key == "net_profit")
    typed = {code: values[0] for code, *values in report["inc"]}.get(line.code)
    if typed:
        assert real(report["id"]).get("net_profit") == typed


def test_shifted_rows_return_to_place():
    values = {k: v for k, v in ASAKA_2025_INCOME.items()}
    clean = repair(values, "bank", "income").values
    shifted = {**values, "287": values["286"], "288": values["287"], "289": values["288"]}
    fixed = repair(shifted, "bank", "income")
    assert fixed.get("292") == clean["292"]


# --- O'lchov birligi ---

def test_report_filed_in_sums_is_converted_to_thousands():
    """"YANGI BANK" 2025-yil 9 oylik hisobotini so'mda topshirgan."""
    fixed = {s.period: s for s in normalize_units(real_of("YANGI"))}
    s = fixed[Period(2025, 3)]
    assert 5e8 < s.get("total_assets") < 7e8 and s.get("net_profit") == pytest.approx(-95.4e6, rel=0.01)
    assert s.fixes[0].kind == "unit"
    assert all(f.kind != "unit" for p, other in fixed.items() if p != Period(2025, 3) for f in other.fixes)


@pytest.mark.parametrize("endpoint, report_id", [("jsc_quarter", 19077), ("insurance_annual", 311)])
def test_unit_error_in_other_sectors(endpoint, report_id):
    s = parsed(endpoint, report_id)
    big = {code: value * 1000 for code, value in s.sheet.balance.items()}
    inc = {code: value * 1000 for code, value in s.sheet.income.items()}
    from dataclasses import replace
    wrong = build_statement(replace(s.sheet, balance=big, income=inc), s.period.previous_year())
    _, fixed = normalize_units([s, wrong], [replace(s, period=Period(2024, 1))])
    assert fixed.get("total_assets") == pytest.approx(s.get("total_assets")) and fixed.get("revenue") == pytest.approx(s.get("revenue"))


def test_most_reports_in_sums_are_still_recognised():
    """O'zTMK yetti hisobotdan to'rttasini so'mda topshirgan: 1849 trln so'mlik aktiv bo'lishi mumkin emas."""
    statements = normalize_units(real_of("O'zTMK"))
    assert len(statements) == 7
    assert all(3e8 < s.get("total_assets") < 3e9 for s in statements)
    assert all(1e8 < s.get("revenue") < 1e9 for s in statements)


def test_only_income_statement_in_sums():
    """"XTTB" 2024-yil yarim yillikda faqat moliyaviy natijani so'mda topshirgan."""
    s = next(s for s in normalize_units(real_of("XTTB")) if s.period == Period(2024, 2))
    assert s.get("revenue") == pytest.approx(5370775, rel=0.01) and s.get("total_assets") == pytest.approx(6653e3, rel=0.01)
    assert [(f.kind, f.section) for f in s.fixes[:1]] == [("unit", "income")]


def test_unit_is_not_changed_when_profit_becomes_absurd():
    """"Choyxona" 2025-yil: tushum 9 oylikdan kichik, lekin 1000 ga ko'paytirilsa zarar aktivlardan yuzlab barobar oshadi."""
    s = next(s for s in normalize_units(real_of("Choyxona")) if s.period == Period(2025))
    assert all(f.kind != "unit" for f in s.fixes)


def test_real_growth_is_not_mistaken_for_unit_error():
    statements = real_of("Asaka")
    assert normalize_units(statements) == statements


# --- Chala balans ---

def test_partial_balances_are_found_and_restored_when_possible():
    statements = real_of("Asaka")
    assert {Period(2025, 2), Period(2025, 3), Period(2026, 2)} <= partial_balances(statements)
    restored, flags = restore_partial(statements)
    assert flags[Period(2025, 2)] == "restored" and flags[Period(2025, 3)] == "partial"
    s = next(s for s in restored if s.period == Period(2025, 2))
    assert s.get("total_assets") > 6e10 and s.fixes[0].kind == "restored"


def test_read_sheet_accepts_single_and_double_columns():
    assert read_sheet([["208", 5]], [], "bank", "annual").balance == {"208": 5}
    sheet = read_sheet([["208", 4, 5]], [], "bank", "quarter")
    assert sheet.balance == {"208": 5} and sheet.begin == {"208": 4}


def test_debit_credit_columns_are_merged():
    """"Tayanch" 2026: aktivlar birinchi, passivlar va zaxiralar ikkinchi ustunga yozilgan."""
    rows = [["180", 12088548, 0], ["192", 81866922, 0], ["194", 0, 48546], ["200", 22964650, 0], ["208", 143383956, 0],
            ["221", 0, 96535707], ["223", 0, 53900000], ["232", 0, -7051751], ["233", 0, 46848249], ["234", 0, 143383956]]
    sheet = read_sheet(rows, [], "bank", "quarter")
    assert sheet.balance["208"] == sheet.balance["234"] == 143383956 and sheet.balance["194"] == 48546 and not sheet.begin


def test_side_filed_in_the_first_column_only():
    sheet = read_sheet([["208", 100, 0], ["233", 90, 95]], [], "bank", "quarter")
    assert sheet.balance == {"208": 100, "233": 95}
