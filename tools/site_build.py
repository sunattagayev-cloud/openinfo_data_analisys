"""HTML saytni yig'ish: barcha tashkilotlar tahlili uch tilda oldindan hisoblanadi.

    python -m tools.site_build --raw raw --out public [--only 200460222]

Xom hisobotlar `market-data` shoxidan, bozor jamlanmasi `data/market/` dan olinadi, openinfo.uz ga so'rov yuborilmaydi.
Natija: `index.html` va `data/` dagi siqilgan to'plamlar. Serverda hech narsa ishlamaydi, fayllarni istalgan joyga qo'yish mumkin.
"""
from __future__ import annotations

import argparse
import multiprocessing
import os
import shutil
import time
import traceback
from collections import defaultdict
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import date
from html import escape
from pathlib import Path

from openinfo import status
from openinfo.analysis import metric, ratio_of
from openinfo.catalog import ReportRef, branch_code, is_microfinance, one_per_period, report_ref, ticker_name
from openinfo.config import ENDPOINTS, SECTORS
from openinfo.i18n import LANGUAGES, Translator
from openinfo.market import Market, load_market
from openinfo.periods import Period
from openinfo.schemas import FORMS
from openinfo.service import Series, build_series
from openinfo.view import find_positions
from ui.chart_data import shorten
from web.bundle import organization_bundle, pack, period_page, shell

from .market_fetch import read_raw

KEEP = {"annual": 5, "quarter": 8}  # har tashkilot uchun oxirgi nechta davr
MAP_SIZE = 40  # bozor xaritasidagi alohida kataklar, qolganlari bitta katakda
ROE_STEPS = (0.06, 0.12, 0.20)  # xarita rangi: kapital rentabelligi pog'onalari


@dataclass
class Org:
    sector: str
    info: dict
    key: str = ""
    records: dict[tuple[str, int], dict] = field(default_factory=dict)

    @property
    def name(self) -> str:
        return " ".join((self.info["name"] or self.info["short"] or "").split())

    @property
    def short(self) -> str:
        return " ".join((self.info["short"] or "").split()) or self.name

    def refs(self) -> list[ReportRef]:
        found = [report_ref(endpoint, report_id, Period(*r["period"]), r["pub"] or "") for (endpoint, report_id), r in self.records.items()]
        return one_per_period(found, SECTORS[self.sector].sources)

    def payload(self, endpoint_key: str, report_id: int) -> dict:
        """Ixcham yozuvni API javobi ko'rinishiga qaytarish."""
        record, endpoint = self.records[endpoint_key, report_id], ENDPOINTS[endpoint_key]
        prefix, code = "quarter_" if endpoint.kind == "quarter" else "", FORMS[endpoint.form].id_field

        def rows(lines: list) -> list[dict]:
            return [{code: line, "title": "", **({"value": v[0]} if len(v) == 1 else {f"value{i}": x for i, x in enumerate(v, 1)})}
                    for line, *v in lines]
        return {"id": report_id, "pub_date": record["pub"], "organization": {"inn": self.info["inn"], "full_name_text": self.name,
                                                                             "exchange_ticket_name": self.info["ticker"]},
                f"{prefix}balance_sheet_report": rows(record["bal"]), f"{prefix}financial_results_report": rows(record["inc"])}


def collect(raw: Path, sector: str) -> list[Org]:
    found: dict[int, Org] = {}
    newest: dict[int, str] = defaultdict(str)
    for endpoint in SECTORS[sector].sources:
        for record in read_raw(raw / f"{endpoint}.jsonl.gz"):
            info = record["org"]
            if ENDPOINTS[endpoint].form == "bank" and is_microfinance(info["name"] or "") != (sector == "microfinance"):
                continue
            org = found.setdefault(info["id"], Org(sector, info))
            org.records[endpoint, record["id"]] = record
            if (record["pub"] or "") > newest[info["id"]]:
                org.info, newest[info["id"]] = info, record["pub"]
    taken: set[str] = set()
    for org_id, org in sorted(found.items()):
        inn = str(org.info["inn"] or "")
        org.key = inn if inn and inn not in taken else f"id{org_id}"
        taken.add(org.key)
    return list(found.values())


def operating(raw: Path, sector: str) -> list[Org]:
    """Saytga chiqadigan tashkilotlar: litsenziyasi chaqirib olingan va hisobot berishni to'xtatganlarsiz."""
    found = [org for org in collect(raw, sector) if not status.is_closed(org.info["inn"])]
    silent = status.silent(sector, {org.info["id"]: refs[0].period for org in found if (refs := org.refs())})
    return [org for org in found if org.info["id"] not in silent]


def all_series(org: Org, market: Market | None) -> Iterator[Series]:
    """Eng yangi davrdan boshlab tahlil qilinadigan barcha davrlar."""
    refs = org.refs()
    for kind, limit in KEEP.items():
        for ref in [r for r in refs if r.kind == kind][:limit]:
            series = build_series(org.payload, refs, kind, ref.period, 3 if kind == "annual" else 2, market, org.info["id"])
            if not series.current.is_empty:
                yield series


def build_org(org: Org, market: Market | None, out: Path) -> dict | None:
    """Tashkilot to'plamlarini yozadi va ro'yxat uchun qisqa ma'lumot qaytaradi."""
    found = sorted(all_series(org, market), key=lambda s: s.current.period, reverse=True)
    if not found:
        return None
    pages = {code: [] for code in LANGUAGES}
    for series in found:
        positions = find_positions(series, market, org.info["id"], org.short, branch_code(org.info["okonh"]))
        for code in LANGUAGES:
            pages[code].append(period_page(series, positions, market, org.name, str(org.info["inn"] or ""), Translator(code)))
    for code, items in pages.items():
        (out / f"{org.key}.{code}.bin").write_bytes(pack(organization_bundle(org.sector, org.key, org.name, org.short, items)))
    latest = found[0].current
    return {"key": org.key, "name": org.short, "ticker": ticker_name(org.info["ticker"]), "inn": str(org.info["inn"] or ""), "period": latest.period,
            "assets": metric(latest, "total_assets"), "profit": latest.get("net_profit"), "equity": latest.get("equity"), "pages": len(found),
            "roe": ratio_of(latest, "roe").formula(latest)}


def list_table(rows: list[dict], t: Translator) -> str:
    """Tashkilotlar ro'yxati: ustun sarlavhasi bosilsa, saralanadi (web/app.js)."""
    heads = [(t("web.name"), ""), (t("web.last"), ""), *((t.metric(key), "") for key in ("total_assets", "equity", "net_profit"))]
    head = "".join(f'<th{" aria-sort=" + chr(34) + "descending" + chr(34) if i == 2 else ""}><button type="button">{escape(text)}</button></th>'
                   for i, (text, _) in enumerate(heads))
    body = []
    for r in sorted(rows, key=lambda r: -(r["assets"] or 0)):
        about = " · ".join(x for x in (r["ticker"], r["inn"]) if x)
        cells = "".join(f'<td data-v="{value or 0:.0f}">{t.money(value)}</td>' for value in (r["assets"], r["equity"], r["profit"]))
        body.append(f'<tr><td><a href="#" data-org="{escape(r["key"])}">{escape(r["name"])}</a> <small>{escape(about)}</small></td>'
                    f'<td data-v="{r["period"].year * 10 + r["period"].quarter}">{t.period(r["period"])}</td>{cells}</tr>')
    return f'<div class="table-scroll"><table class="grid-table"><thead><tr>{head}</tr></thead><tbody>{"".join(body)}</tbody></table></div>'


def market_map(rows: list[dict], t: Translator) -> dict:
    """Bosh sahifadagi xarita: [kalit, nom, aktivlar, izoh, rang]. Katak maydoni - aktivlar, rangi - ROE."""
    ranked = sorted((r for r in rows if (r["assets"] or 0) > 0), key=lambda r: -r["assets"])
    cells = []
    for r in ranked[:MAP_SIZE]:
        roe = t.ratio_value(r["roe"], "%")
        cells.append([r["key"], shorten(r["name"], 40), round(r["assets"]), t.money(r["assets"], short=True),
                      f'{r["name"]}\n{t.period(r["period"])}\n{t.metric("total_assets")}: {t.money(r["assets"])}\n'
                      f'{t.metric("net_profit")}: {t.money(r["profit"])}\n{t.ratio("roe")}: {roe}', _heat(r)])
    rest = ranked[MAP_SIZE:]
    if rest:
        amount, name = sum(r["assets"] for r in rest), t("web.map_rest", count=len(rest))
        cells.append(["", name, round(amount), t.money(amount, short=True), f'{name}\n{t.metric("total_assets")}: {t.money(amount)}', "x"])
    total = sum(r["assets"] for r in ranked)
    return {"cells": cells, "total": round(total), "line": [t("web.sector_line", count=len(ranked)), t.money(total)]}


def map_legend(t: Translator) -> list[list[str]]:
    edges = [0, *(round(step * 100) for step in ROE_STEPS)]
    steps = [[str(i), f"{low}–{high}%"] for i, (low, high) in enumerate(zip(edges, edges[1:]), 1)]
    return [["l", t("web.map_loss")], *steps, [str(len(edges)), t("web.map_above", value=edges[-1])], ["x", t("web.map_none")]]


def _heat(row: dict) -> str:
    """Rang pog'onasi: "l" - zarar, 1-4 - ROE oshgani sari, "x" - hisoblanmagan."""
    if (row["profit"] or 0) < 0:
        return "l"
    return "x" if row["roe"] is None else str(1 + sum(row["roe"] >= step for step in ROE_STEPS))


_jobs: list[tuple[Org, Market | None, Path]] = []  # bola jarayonlar fork orqali meros oladi


def _run(index: int) -> tuple[dict | None, str]:
    org, market, out = _jobs[index]
    try:
        return build_org(org, market, out), ""
    except Exception:  # bitta tashkilot butun saytni to'xtatmasin; oxirida sanaladi
        return None, f"{org.sector} {org.key} {org.short}\n{traceback.format_exc()}"


def build_site(raw: Path, out: Path, only: set[str] | None = None, workers: int = 1) -> dict[str, int]:
    shutil.rmtree(out, ignore_errors=True)
    updated, listed, errors = "", {}, []
    _jobs.clear()
    for sector in SECTORS:
        market, folder = load_market(sector), out / "data" / sector
        folder.mkdir(parents=True)
        updated = max(updated, market.updated if market else "")
        _jobs.extend((org, market, folder) for org in operating(raw, sector) if not only or org.key in only)
    if workers > 1:
        with multiprocessing.get_context("fork").Pool(workers) as pool:
            results = pool.map(_run, range(len(_jobs)), chunksize=4)
    else:
        results = [_run(i) for i in range(len(_jobs))]
    for sector in SECTORS:
        listed[sector] = [row for (org, *_), (row, _) in zip(_jobs, results) if row and org.sector == sector]
    errors = [text for _, text in results if text]
    for text in errors[:5]:
        print(text)
    if len(errors) > max(1, len(_jobs) * 0.01):
        raise SystemExit(f"{len(errors)} ta tashkilot sahifasi yaratilmadi")
    day = date.fromisoformat(updated).strftime("%d.%m.%Y") if updated else "–"
    for code in LANGUAGES:
        t = Translator(code)
        home = {"counts": {s: len(rows) for s, rows in listed.items()}, "updated": t("web.updated", date=day),
                "tables": {s: list_table(rows, t) for s, rows in listed.items()}, "maps": {s: market_map(rows, t) for s, rows in listed.items()},
                "legend": map_legend(t), "closed": {inn: c.note(t) for inn, c in status.closed().items()}}
        (out / "data" / f"home.{code}.bin").write_bytes(pack(home))
    (out / "index.html").write_text(shell(), encoding="utf-8")
    (out / ".nojekyll").touch()
    return {"tashkilot": sum(map(len, listed.values())), "sahifa": sum(r["pages"] for rows in listed.values() for r in rows), "xato": len(errors)}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--raw", type=Path, required=True)
    parser.add_argument("--out", type=Path, default=Path("public"))
    parser.add_argument("--only", help="faqat shu STIRlar, vergul bilan")
    args = parser.parse_args()
    started = time.monotonic()
    stats = build_site(args.raw, args.out, set(args.only.split(",")) if args.only else None, os.cpu_count() or 1)
    size = sum(f.stat().st_size for f in args.out.rglob("*") if f.is_file()) / 1e6
    print(", ".join(f"{k}: {v}" for k, v in stats.items()), f"| {size:.0f} MB, {time.monotonic() - started:.0f} soniya")


if __name__ == "__main__":
    main()
