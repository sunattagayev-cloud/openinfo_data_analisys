"""Yadro testlari: davrlar, parser, koeffitsiyentlar, matnlar va mijoz."""
from __future__ import annotations

import pytest
import requests

from openinfo import catalog
from openinfo.analysis import RATIOS, change, metric, profit_bridge, quality_issues, structure
from openinfo.client import OpenInfoClient, OpenInfoError
from openinfo.config import ENDPOINTS
from openinfo.formatting import money, percent
from openinfo.narrative import build_narrative, movement, profit_sentence
from openinfo.analysis import Change
from openinfo.parser import parse_statement
from openinfo.periods import Period, detect_period
from openinfo.service import build_series

from . import samples

DB = samples.database()


def pick(endpoint: str, report_id: int) -> dict:
    path = ENDPOINTS[endpoint].path
    return next(r for r in DB[path] if r["id"] == report_id)


def refs_of(*items):
    return [catalog.ReportRef(e, i, ENDPOINTS[e].kind, detect_period(pick(e, i), ENDPOINTS[e].kind), "") for e, i in items]


def ratio(statement, key):
    return next(r for r in RATIOS[statement.form.family] if r.key == key).formula(statement)


# --- Davrlar (saytdagi haqiqiy holatlar) ---

@pytest.mark.parametrize("kind, row, expected", [
    ("quarter", {"quarter_no": "7", "reporting_year": "2026-09-30", "pub_date": "2026-10-22T18:13:21"}, Period(2026, 3)),
    ("quarter", {"quarter_no": "5", "reporting_year": "2026-07-01", "pub_date": "2026-07-28T17:28:18"}, Period(2026, 2)),
    ("quarter", {"quarter_no": "2", "reporting_year": "2025-04-29", "pub_date": "2025-04-29T17:55:28"}, Period(2025, 1)),
    ("quarter", {"quarter_no": "7", "reporting_year": "2026-11-02", "pub_date": "2026-11-02T11:34:40"}, Period(2026, 3)),
    ("quarter", {"quarter_no": "5", "reporting_year": None, "pub_date": "2019-07-30T11:39:40"}, Period(2019, 2)),
    ("quarter", {"quarter_no": "7", "reporting_year": "2026-01-20", "pub_date": "2026-01-20T10:00:00"}, Period(2025, 3)),
    ("annual", {"reporting_year": "2025-12-31", "pub_date": "2026-07-16T14:30:38"}, Period(2025)),
    ("annual", {"reporting_year": "2026-05-10", "pub_date": "2026-05-10T10:00:00"}, Period(2025)),
    ("annual", {"reporting_year": None, "pub_date": "2016-05-13T12:53:05"}, Period(2015)),
])
def test_period_detection(kind, row, expected):
    assert detect_period(row, kind) == expected


# --- Parser va koeffitsiyentlar ---

def test_jsc_quarter_uses_period_end_and_current_columns():
    s = parse_statement(pick("jsc_quarter", 19077), "jsc", "quarter")
    assert s.period == Period(2026, 3)
    assert s.get("total_assets") == 13940895968
    assert s.get("revenue") == 5430335106
    assert s.comparative["net_profit"] == 188850389
    assert "total_assets" not in s.comparative  # yil boshi qoldig'i o'tgan yilning shu davri emas
    assert ratio(s, "current_ratio") == pytest.approx(3615884008 / 2044811235)
    assert ratio(s, "roe") == pytest.approx(591932505 * 12 / 9 / 6631086040.37)


def test_wrong_cost_of_sales_is_reported_and_not_used():
    s = parse_statement(pick("jsc_quarter", 19077), "jsc", "quarter")
    issues = quality_issues(s, s.as_previous())
    assert any("Tannarx" in i and "takrorlangan" in i for i in issues)
    assert metric(s, "effective_cogs") == 5430335106 - 942389976


def test_bank_annual():
    s = parse_statement(pick("bank_annual", 460), "bank", "annual")
    assert s.period == Period(2025)
    assert metric(s, "deposits") == 3473449687 + 18352521053
    assert ratio(s, "cir") == pytest.approx(1282829178 / (697436437 + 3107495111 - 572083530))
    assert quality_issues(s, None) == []


def test_insurance_loss_has_negative_sign_and_annual_comparative_is_full():
    s = parse_statement(pick("insurance_annual", 311), "insurance", "annual")
    assert s.get("net_profit") == -28853526.86
    before = s.as_previous()
    assert before.period == Period(2024) and before.is_comparative
    assert before.get("net_profit") == 8080155.92 and before.get("total_assets") == 171083326.57
    assert quality_issues(s, None) == []


@pytest.mark.parametrize("expense", ["-153929.00", "153929.00"])
def test_loss_sign_does_not_depend_on_how_it_was_typed(expense):
    raw = pick("jsc_quarter", 19077)
    row = {"tnum": "270", "title": "Чистая прибыль (убыток)", "value1": "0.00", "value2": "0.00", "value3": "0.00", "value4": expense}
    s = parse_statement({**raw, "quarter_financial_results_report": [row]}, "jsc", "quarter")
    assert s.get("net_profit") == -153929


def test_microfinance_inner_column():
    s = parse_statement(pick("microfinance_quarter", 66), "microfinance", "quarter")
    assert s.get("gross_loans") == 366187713 and s.get("net_loans") == 354604294
    assert quality_issues(s, None) == []


@pytest.mark.parametrize("endpoint, report_id", [("jsc_quarter", 19077), ("bank_annual", 460), ("insurance_annual", 311), ("microfinance_quarter", 66)])
@pytest.mark.parametrize("side", ["assets", "funding"])
def test_structure_adds_up_to_total(endpoint, report_id, side):
    e = ENDPOINTS[endpoint]
    s = parse_statement(pick(endpoint, report_id), e.form, e.kind)
    assert sum(v for _, v in structure(s, side)) == pytest.approx(s.get("total_assets"), rel=1e-3)


def test_profit_bridge_reaches_current_profit():
    s = parse_statement(pick("insurance_annual", 311), "insurance", "annual")
    before = s.as_previous()
    steps = profit_bridge(s, before)
    assert before.get("net_profit") + sum(v for _, v in steps) == pytest.approx(s.get("net_profit"), rel=0.01)


# --- Hisobotlar qatori ---

def test_annual_series_of_three_years():
    refs = refs_of(("bank_annual", 901), ("bank_annual", 902), ("bank_annual", 903))
    series = build_series(pick, refs, "annual", Period(2025), 3)
    assert [s.period.year for s in series.statements] == [2023, 2024, 2025] and not series.missing


def test_missing_previous_year_is_restored_from_comparative_columns():
    series = build_series(pick, refs_of(("insurance_annual", 311)), "annual", Period(2025), 3)
    assert [s.period.year for s in series.statements] == [2024, 2025]
    assert series.missing == [Period(2023)]


def test_gap_year_is_not_treated_as_previous_year():
    series = build_series(pick, refs_of(("bank_annual", 901), ("bank_annual", 903)), "annual", Period(2025), 3)
    assert series.previous is None and series.missing == [Period(2024)]


# --- Matnlar ---

def test_formatting():
    assert money(61845167204) == "61,8 trln so'm"
    assert money(-28853526.86) == "−28,9 mlrd so'm"
    assert percent(0.1234) == "12,3%"
    assert money(None) == "–"


@pytest.mark.parametrize("now, before, expected", [
    (591932505, 188850389, "Sof foyda 3,1 barobar oshib"),
    (-5e6, 2e6, "Bir yil avvalgi 2,0 mlrd so'm foyda o'rniga 5,0 mlrd so'm zarar ko'rildi."),
    (5e6, -2e6, "Bir yil avvalgi 2,0 mlrd so'm zarardan so'ng 5,0 mlrd so'm sof foyda olindi."),
    (-1e6, -2e6, "Zarar 2,0 mlrd so'mdan 1,0 mlrd so'mga qisqardi."),
])
def test_profit_sentences(now, before, expected):
    assert profit_sentence(Change(now, before)).startswith(expected)


def test_percent_change_from_negative_or_zero_base_is_not_shown():
    assert Change(5, -2).pct is None and Change(5, 0).pct is None
    assert "foizga" not in movement("Operatsion foyda", Change(5e6, -2e6))


@pytest.mark.parametrize("endpoint, report_id", [("jsc_quarter", 19077), ("bank_annual", 460), ("insurance_annual", 311), ("microfinance_quarter", 66)])
def test_narrative_for_every_form(endpoint, report_id):
    refs = refs_of((endpoint, report_id))
    text = build_narrative(build_series(pick, refs, refs[0].kind, refs[0].period, 2))
    everything = [text.headline, *text.profit, *text.balance, *text.ratios, *text.strengths, *text.concerns]
    assert text.profit and text.balance and text.ratios
    assert not any("None" in t or "nan" in t for t in everything)


# --- Katalog va mijoz ---

class FakeClient:
    def list_reports(self, endpoint, search=None, max_pages=1):
        return [samples.list_row(r) for r in DB[endpoint.path] if not search or search in str(samples.list_row(r)).lower()]


def test_microfinance_is_separated_from_banks():
    assert catalog.is_microfinance('"ROHAT MIKROMOLIYA TASHKILOTI" aksiyadorlik jamiyati')
    assert not catalog.is_microfinance('"Mikrokreditbank" aksiyadorlik-tijorat banki')
    banks = {o.short_name for o in catalog.load_directory(FakeClient(), "bank")}
    assert "Asakabank" in banks and '"AGAT CREDIT" AJ MMT' not in banks


def test_find_reports_keeps_latest_version_of_a_period():
    first = samples.list_row(pick("bank_annual", 460))
    corrected = {**first, "id": 999, "pub_date": "2026-09-01T10:00:00"}

    class Client:
        def list_reports(self, endpoint, search=None, max_pages=1):
            return [first, corrected] if endpoint.key == "bank_annual" else []

    org = catalog.Organization(12, "201589828", "Asakabank", "Asakabank")
    assert [r.report_id for r in catalog.find_reports(Client(), "bank", org)] == [999]


class Reply:
    def __init__(self, status, body=None, headers=None):
        self.status_code, self._body, self.headers = status, body, headers or {}
        self.ok = status < 400

    def json(self):
        return self._body


def client_with(replies):
    waits: list[float] = []
    client = OpenInfoClient(sleep=waits.append)
    queue = iter(replies)

    def get(url, params=None, timeout=None):
        reply = next(queue)
        if isinstance(reply, Exception):
            raise reply
        return reply

    client._session.get = get
    return client, waits


def test_client_waits_when_rate_limited():
    client, waits = client_with([Reply(429, headers={"Retry-After": "4"}), Reply(200, {"id": 1})])
    assert client.get_report(ENDPOINTS["bank_annual"], 1) == {"id": 1} and waits == [4.0]


def test_client_follows_pages():
    client, _ = client_with([Reply(200, {"next": "x", "results": [1]}), Reply(200, {"next": None, "results": [2]})])
    assert client.list_reports(ENDPOINTS["jsc_quarter"], max_pages=5) == [1, 2]


def test_client_reports_connection_problem_in_plain_words():
    client, _ = client_with([requests.ConnectionError()] * 4)
    with pytest.raises(OpenInfoError, match="ulanib bo'lmadi"):
        client.get_report(ENDPOINTS["bank_annual"], 1)


def test_change_from_profit_to_loss_has_no_percent():
    assert Change(-5, 2).pct is None
