"""Bozor bazasi uchun hisobotlarni openinfo.uz'dan yig'ish (GitHub Actions ishga tushiradi).

    python -m tools.market_fetch --raw raw [--only bank_quarter,jsc_annual]

Har endpoint uchun bitta `raw/<endpoint>.jsonl.gz` fayl. Qayta ishga tushirilganda faqat
yangi yoki o'zgargan hisobotlar yuklanadi, eskilari fayldan olinadi.
"""
from __future__ import annotations

import argparse
import gzip
import json
import time
from pathlib import Path

from openinfo.client import OpenInfoClient, OpenInfoError
from openinfo.config import ENDPOINTS, Endpoint
from openinfo.parser import to_number
from openinfo.periods import detect_period

# Qaysi yildan boshlab: o'tgan yil bilan solishtirish va dinamika uchun yetarli.
FIRST_YEAR = {"annual": 2022, "quarter": 2024}
ORDER = ("bank_quarter", "bank_annual", "insurance_quarter", "insurance_annual", "microfinance_quarter",
         "jsc_quarter", "jsc_annual")
VALUE_KEYS = ("value", "value1", "value2", "value3", "value4")


class Pace:
    """So'rovlar orasidagi tanaffus: daqiqasiga ko'pi bilan `per_minute` ta."""

    def __init__(self, per_minute: int):
        self._gap, self._last = 60 / per_minute, 0.0

    def wait(self) -> None:
        time.sleep(max(0.0, self._last + self._gap - time.monotonic()))
        self._last = time.monotonic()


def compact_rows(rows: list[dict], id_field: str) -> list[list]:
    """Faqat kod va noldan farqli qiymatlar: [kod, qiymat] yoki [kod, value1, value2, ...]."""
    result = []
    for row in rows or []:
        code = row.get(id_field)
        values = [to_number(row[k]) or 0 for k in VALUE_KEYS if k in row]
        if code is not None and any(values):
            result.append([str(code), *(int(v) if float(v).is_integer() else v for v in values)])
    return result


def compact(row: dict, payload: dict, endpoint: Endpoint) -> dict:
    prefix = "quarter_" if endpoint.kind == "quarter" else ""
    id_field = "title_id" if endpoint.form == "bank" else "tnum"
    period = detect_period(row, endpoint.kind)
    return {
        "id": row["id"], "updated": row.get("updated_at"), "pub": row.get("pub_date"), "period": [period.year, period.quarter],
        "org": {"id": row.get("organization"), "inn": row.get("organization_inn"), "name": row.get("organization_name"),
                "short": row.get("organization_short_name"), "ticker": row.get("organization_ticket_name"),
                "okonh": row.get("organization_okonh"), "soato": row.get("organization_soato")},
        "bal": compact_rows(payload.get(f"{prefix}balance_sheet_report"), id_field),
        "inc": compact_rows(payload.get(f"{prefix}financial_results_report"), id_field),
    }


def read_raw(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with gzip.open(path, "rt", encoding="utf-8") as file:
        return [json.loads(line) for line in file]


def write_raw(path: Path, records: list[dict]) -> None:
    text = "".join(json.dumps(r, ensure_ascii=False, separators=(",", ":")) + "\n" for r in sorted(records, key=lambda r: r["id"]))
    path.write_bytes(gzip.compress(text.encode("utf-8"), mtime=0))


def list_recent(client: OpenInfoClient, endpoint: Endpoint, pace: Pace) -> list[dict]:
    first_year, rows, page = FIRST_YEAR[endpoint.kind], [], 1
    while True:
        pace.wait()
        batch, has_next = client.list_page(endpoint, page)
        rows.extend(batch)
        periods = [detect_period(r, endpoint.kind) for r in batch]
        if not has_next or all(p is None or p.year < first_year for p in periods):
            break
        page += 1
    return [r for r in rows if (p := detect_period(r, endpoint.kind)) and p.year >= first_year]


def update(client: OpenInfoClient, endpoint: Endpoint, folder: Path, pace: Pace) -> None:
    path = folder / f"{endpoint.key}.jsonl.gz"
    known = {(r["id"], r["updated"]): r for r in read_raw(path)}
    rows = {r["id"]: r for r in list_recent(client, endpoint, pace)}
    records, failed, started = [], 0, time.monotonic()
    todo = [r for r in rows.values() if (r["id"], r.get("updated_at")) not in known]
    records.extend(known[(r["id"], r.get("updated_at"))] for r in rows.values() if (r["id"], r.get("updated_at")) in known)
    print(f"{endpoint.key}: {len(rows)} ta hisobot, yangisi {len(todo)} ta", flush=True)
    for number, row in enumerate(todo, 1):
        pace.wait()
        try:
            records.append(compact(row, client.get_report(endpoint, row["id"]), endpoint))
        except OpenInfoError as error:
            failed += 1
            print(f"  {row['id']}: {error}", flush=True)
        if number in (1, 50) or number % 500 == 0:
            limits = {k.lower(): v for k, v in client.last_headers.items() if k.lower().startswith(("x-ratelimit", "retry"))}
            print(f"  {number}/{len(todo)}, {time.monotonic() - started:.0f} s, {limits}", flush=True)
            write_raw(path, records)
    write_raw(path, records)
    print(f"  tayyor: {len(records)} ta, xato {failed} ta", flush=True)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--raw", type=Path, default=Path("raw"))
    parser.add_argument("--only", default="")
    parser.add_argument("--per-minute", type=int, default=90)
    args = parser.parse_args()
    args.raw.mkdir(parents=True, exist_ok=True)
    client, pace = OpenInfoClient(retries=6), Pace(args.per_minute)
    for key in args.only.split(",") if args.only else ORDER:
        update(client, ENDPOINTS[key], args.raw, pace)


if __name__ == "__main__":
    main()
