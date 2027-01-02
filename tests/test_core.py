"""Davrlar, parser, koeffitsiyentlar, hisobotlar qatori, katalog va mijoz."""
from __future__ import annotations

import pytest
import requests

from openinfo import catalog
from openinfo.analysis import Change, dupont, metric, profit_bridge, ratio_of, structure, structure_total
from openinfo.client import OpenInfoClient, OpenInfoError
from openinfo.config import ENDPOINTS
from openinfo.parser import parse_statement
from openinfo.periods import Period, detect_period
from openinfo.service import build_series

from . import samples
from .helpers import DB, make_market, parsed, pick, real_payload, refs_of

EVERY_FORM = [("jsc_quarter", 19077), ("bank_annual", 460), ("insurance_annual", 311), ("microfinance_quarter", 66)]


def ratio(statement, key):
    return ratio_of(statement, key).formula(statement)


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
    s = parsed("jsc_quarter", 19077)
    assert s.get("total_assets") == 13940895968 and s.get("revenue") == 5430335106
    before = s.as_previous()
    assert before.get("net_profit") == 188850389 and before.period == Period(2025, 3)
    assert before.get("total_assets") is None  # yil boshi qoldig'i o'tgan yilning shu davri emas
    assert ratio(s, "current_ratio") == pytest.approx(3615884008 / 2044811235)
    assert ratio(s, "roe") == pytest.approx(591932505 * 12 / 9 / 6631086040.37)


def test_wrong_cost_of_sales_is_not_used():
    """O'zmetkombinat tannarx qatoriga o'tgan yil raqamini yozgan: tushum - yalpi foyda ishlatiladi."""
    s = parsed("jsc_quarter", 19077)
    assert metric(s, "effective_cogs") == 5430335106 - 942389976


def test_bank_annual():
    s = parsed("bank_annual", 460)
    assert metric(s, "deposits") == 3473449687 + 18352521053
    assert ratio(s, "cir") == pytest.approx(1282829178 / (697436437 + 3107495111 - 572083530))


def test_insurance_loss_has_negative_sign_and_annual_comparative_is_full():
    s = parsed("insurance_annual", 311)
    assert s.get("net_profit") == -28853526.86
    before = s.as_previous()
    assert before.period == Period(2024) and before.is_comparative
    assert before.get("net_profit") == 8080155.92 and before.get("total_assets") == 171083326.57


@pytest.mark.parametrize("expense", ["-153929.00", "153929.00"])
def test_loss_sign_does_not_depend_on_how_it_was_typed(expense):
    row = {"tnum": "270", "title": "Чистая прибыль (убыток)", "value1": "0.00", "value2": "0.00", "value3": "0.00", "value4": expense}
    payload = {**pick("jsc_quarter", 19077), "quarter_financial_results_report": [row]}
    assert parse_statement(payload, "jsc", "quarter", Period(2026, 3)).get("net_profit") == -153929


def test_microfinance_inner_column():
    s = parsed("microfinance_quarter", 66)
    assert s.get("gross_loans") == 366187713 and s.get("net_loans") == 354604294


@pytest.mark.parametrize("endpoint, report_id", EVERY_FORM)
@pytest.mark.parametrize("side", ["assets", "funding", "income", "expenses"])
def test_structure_adds_up_to_total(endpoint, report_id, side):
    s = parsed(endpoint, report_id)
    assert sum(v for _, v in structure(s, side)) == pytest.approx(structure_total(s, side), rel=1e-3)


def test_profit_bridge_reaches_current_profit():
    s = parsed("insurance_annual", 311)
    before = s.as_previous()
    assert before.get("net_profit") + sum(v for _, v in profit_bridge(s, before)) == pytest.approx(s.get("net_profit"), rel=0.01)


@pytest.mark.parametrize("endpoint, report_id", EVERY_FORM)
def test_dupont_factors_multiply_to_roe(endpoint, report_id):
    s = parsed(endpoint, report_id)
    assert dupont(s).roe == pytest.approx(ratio(s, "roe"))


def test_percent_change_from_negative_or_zero_base_is_not_shown():
    assert Change(5, -2).pct is None and Change(5, 0).pct is None and Change(-5, 2).pct is None


# --- Hisobotlar qatori ---

def test_annual_series_of_three_years():
    refs = refs_of(("bank_annual", 901), ("bank_annual", 902), ("bank_annual", 903))
    series = build_series(pick, refs, "annual", Period(2025), 3)
    assert [s.period.year for s in series.statements] == [2023, 2024, 2025] and not series.notices


def test_missing_previous_year_is_restored_from_comparative_columns():
    series = build_series(pick, refs_of(("insurance_annual", 311)), "annual", Period(2025), 3)
    assert [s.period.year for s in series.statements] == [2024, 2025]
    assert [(n.key, n.values["period"]) for n in series.notices] == [
        ("warn.restored_year", Period(2024)), ("warn.missing_year", Period(2023))]


def test_gap_year_is_not_treated_as_previous_year():
    series = build_series(pick, refs_of(("bank_annual", 901), ("bank_annual", 903)), "annual", Period(2025), 3)
    assert series.previous is None and [n.key for n in series.notices] == ["warn.missing_year"]


def test_partial_balance_is_restored_or_hidden():
    """Asakabank 2026-yil yarim yillikda balansning faqat bir qismini topshirgan."""
    market = make_market(Period(2025))
    from .helpers import real_of
    from openinfo.history import restore_partial
    from openinfo.market import Member, period_key
    statements, flags = restore_partial(real_of("Asaka"))
    market.members[12] = Member(12, "Asakabank", "Asakabank", "", "", {period_key(s.period): s.metrics for s in statements},
                                {period_key(p): f for p, f in flags.items()})
    refs = [catalog.ReportRef("bank_quarter", i, "quarter", p, "") for i, p in ((1152, Period(2025, 2)), (1293, Period(2026, 2)))]
    series = build_series(real_payload, refs, "quarter", Period(2026, 2), 2, market, 12)
    assert [n.key for n in series.notices] == ["warn.partial"]
    assert series.current.get("total_assets") is None and series.current.get("equity") > 9e9
    assert series.previous.get("total_assets") > 6e10 and series.previous.fixes[0].kind == "restored"


# --- Katalog va mijoz ---

@pytest.mark.parametrize("raw, shown", [("UZMK, UZMKP", "UZMK, UZMKP"), ("-", ""), ("мавжуд эмас", ""), (None, "")])
def test_ticker_placeholders_are_hidden(raw, shown):
    assert catalog.ticker_name(raw) == shown


class FakeClient:
    def list_reports(self, endpoint, search=None, max_pages=1):
        return [samples.list_row(r) for r in DB[endpoint.path] if not search or search in str(samples.list_row(r)).lower()]


def test_microfinance_is_separated_from_banks():
    assert catalog.is_microfinance('"ROHAT MIKROMOLIYA TASHKILOTI" aksiyadorlik jamiyati')
    assert not catalog.is_microfinance('"Mikrokreditbank" aksiyadorlik-tijorat banki')


@pytest.mark.parametrize("name, bank", [('"TAYANCH MIKROMOLIYA BANKI" aksiyadorlik jamiyati', True), ("“Алиф” микромолия банки АЖ", True),
                                        ("АО «Микрофинансовый банк Алиф»", True), ('"ROHAT MIKROMOLIYA TASHKILOTI" AJ', False)])
def test_microfinance_company_that_became_a_bank_is_a_bank(name, bank):
    assert catalog.in_sector("bank", "bank", name) is bank
    assert catalog.in_sector("microfinance", "bank", name) is not bank
    assert catalog.in_sector("microfinance", "microfinance", name) is not bank  # eski MMT shaklidagi hisobotlari ham
    banks = {o.short_name for o in catalog.load_directory(FakeClient(), "bank")}
    assert "Asakabank" in banks and '"AGAT CREDIT" AJ MMT' not in banks


def _listing(rows):
    class Client:
        def list_reports(self, endpoint, search=None, max_pages=1):
            return rows.get(endpoint.key, [])
    return catalog.find_reports(Client(), "bank", catalog.Organization(12, "201589828", "Asakabank", "Asakabank"))


def test_find_reports_keeps_latest_version_of_a_period():
    first = samples.list_row(pick("bank_annual", 460))
    corrected = {**first, "id": 999, "pub_date": "2026-09-01T10:00:00"}
    assert [r.report_id for r in _listing({"bank_annual": [first, corrected]})] == [999]


def test_fourth_quarter_report_replaces_missing_annual_only():
    annual = samples.list_row(pick("bank_annual", 460))
    fourth = {**annual, "id": 700, "quarter_no": "9", "pub_date": "2026-01-28T10:00:00"}
    assert [(r.report_id, r.kind) for r in _listing({"bank_quarter": [fourth]})] == [(700, "annual")]
    assert [r.report_id for r in _listing({"bank_quarter": [fourth], "bank_annual": [annual]})] == [460]


def test_branch_code():
    assert catalog.branch_code(12110) == "12" and catalog.branch_code("") == "" and catalog.branch_code("abc") == ""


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


@pytest.mark.parametrize("replies, code", [([requests.ConnectionError()] * 4, "connection"), ([Reply(404)], "not_found"),
                                           ([Reply(403)], "http"), ([Reply(429)] * 4, "limit")])
def test_client_error_codes(replies, code):
    client, _ = client_with(replies)
    with pytest.raises(OpenInfoError) as caught:
        client.get_report(ENDPOINTS["bank_annual"], 1)
    assert caught.value.code == code
