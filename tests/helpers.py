"""Testlar uchun umumiy yordamchilar: namunaviy va haqiqiy (xatoli) hisobotlar."""
from __future__ import annotations

import json
from pathlib import Path

from openinfo import catalog
from openinfo.config import ENDPOINTS
from openinfo.market import Market, Member, period_key
from openinfo.parser import Statement, build_statement, parse_statement, read_sheet
from openinfo.periods import Period, detect_period
from openinfo.schemas import FORMS

from . import samples

DB = samples.database()
# openinfo.uz saytidan olingan, xatolari bilan saqlangan haqiqiy hisobotlar.
FIXTURES = Path(__file__).parent / "fixtures"
REAL = json.loads((FIXTURES / "bank_reports.json").read_text(encoding="utf-8"))
REAL_JSC = json.loads((FIXTURES / "jsc_reports.json").read_text(encoding="utf-8"))


def pick(endpoint: str, report_id: int) -> dict:
    return next(r for r in DB[ENDPOINTS[endpoint].path] if r["id"] == report_id)


def parsed(endpoint: str, report_id: int) -> Statement:
    e, payload = ENDPOINTS[endpoint], pick(endpoint, report_id)
    return parse_statement(payload, e.form, e.kind, detect_period(payload, e.kind))


def refs_of(*items) -> list[catalog.ReportRef]:
    return [catalog.ReportRef(e, i, ENDPOINTS[e].kind, detect_period(pick(e, i), ENDPOINTS[e].kind), "") for e, i in items]


def real(report_id: int) -> Statement:
    return _build(next(r for r in REAL if r["id"] == report_id))


def _build(r: dict) -> Statement:
    e = ENDPOINTS[r["endpoint"]]
    return build_statement(read_sheet(r["bal"], r["inc"], e.form, e.kind), Period(*r["period"]), report_id=r["id"], pub_date=r["pub"])


def real_of(name: str) -> list[Statement]:
    return sorted((_build(r) for r in (*REAL, *REAL_JSC) if name in r["org"]["short"]), key=lambda s: s.period)


def real_payload(endpoint: str, report_id: int) -> dict:
    """Saqlangan ixcham yozuvni API javobi ko'rinishiga qaytarish."""
    r = next(r for r in REAL if r["id"] == report_id)
    e = ENDPOINTS[endpoint]
    prefix = "quarter_" if e.kind == "quarter" else ""

    def rows(lines):
        return [{FORMS[e.form].id_field: code, "title": f"Satr {code}",
                 **({"value": v[0]} if len(v) == 1 else {f"value{i}": x for i, x in enumerate(v, 1)})} for code, *v in lines]
    return {"id": r["id"], "pub_date": r["pub"], "organization": {}, f"{prefix}balance_sheet_report": rows(r["bal"]),
            f"{prefix}financial_results_report": rows(r["inc"])}


def make_market(period: Period, count: int = 9) -> Market:
    """To'qima bank bozori: i-tashkilotning barcha raqamlari i ga mutanosib, o'tgan yil 20% kichik."""
    base = parsed("bank_annual", 460).metrics
    members = {}
    for i in range(1, count + 1):
        now = {k: v * i / 5 for k, v in base.items()}
        members[i] = Member(i, f"{i}-bank", f"{i}-bank", "", "", {
            period_key(period): now, period_key(period.previous_year()): {k: v / 1.2 for k, v in now.items()}})
    return Market("bank", "2026-12-30", members)
