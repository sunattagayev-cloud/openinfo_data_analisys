"""Xom hisobotlardan bozor jamlanmasini tuzish: xatolarni tuzatish, birlikni tekislash, ixchamlash.

    python -m tools.market_build --raw raw --out data/market
"""
from __future__ import annotations

import argparse
import json
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path

from openinfo.catalog import branch_code, is_microfinance
from openinfo.config import ENDPOINTS
from openinfo.history import normalize_units, restore_partial
from openinfo.market import period_key
from openinfo.parser import Statement, build_statement, read_sheet
from openinfo.periods import Period

from .market_fetch import read_raw

# Davr ikki joyda uchrasa, oldin turgan manba ustun.
SOURCES = {
    "bank": ("bank_annual", "bank_quarter"),
    "insurance": ("insurance_annual", "insurance_quarter"),
    "jsc": ("jsc_annual", "jsc_quarter"),
    "microfinance": ("microfinance_quarter", "bank_annual", "bank_quarter"),
}


def collect(raw: Path, sector: str) -> dict[int, dict]:
    """org_id -> {"org": ..., "statements": {Period: Statement}}"""
    members: dict[int, dict] = defaultdict(lambda: {"org": None, "statements": {}, "pub": {}})
    for key in SOURCES[sector]:
        endpoint = ENDPOINTS[key]
        seen: dict[tuple[int, Period], str] = {}
        for record in read_raw(raw / f"{key}.jsonl.gz"):
            org = record["org"]
            if endpoint.form == "bank" and is_microfinance(org["name"] or "") != (sector == "microfinance"):
                continue
            period, member = Period(*record["period"]), members[org["id"]]
            slot = (org["id"], period)
            if period in member["statements"] and (slot not in seen or seen[slot] >= (record["pub"] or "")):
                continue
            statement = build_statement(read_sheet(record["bal"], record["inc"], endpoint.form, endpoint.kind), period,
                                        report_id=record["id"], pub_date=record["pub"])
            if (statement.get("total_assets") or 0) <= 2:
                continue
            member["statements"][period], seen[slot] = statement, record["pub"] or ""
            if member["org"] is None or (record["pub"] or "") > member["org"]["pub"]:
                member["org"] = {**org, "pub": record["pub"] or ""}
    return members


def build(raw: Path, sector: str) -> tuple[dict, Counter]:
    stats: Counter = Counter()
    rows = []
    for org_id, member in collect(raw, sector).items():
        if not member["org"]:
            continue
        ordered = [member["statements"][p] for p in sorted(member["statements"])]
        periods = {}
        statements, flags = restore_partial(normalize_units(ordered))
        stats["chala balans"] += len(flags)
        stats["chalasi tiklangan"] += sum(f == "restored" for f in flags.values())
        for statement in statements:
            stats["hisobot"] += 1
            stats["tuzatilgan"] += bool(statement.fixes)
            stats["birligi tuzatilgan"] += any(f.kind == "unit" for f in statement.fixes)
            periods[period_key(statement.period)] = _compact(statement)
        org = member["org"]
        rows.append({"id": org_id, "name": _clean(org["name"]), "short": _clean(org["short"]) or _clean(org["name"]),
                     "ticker": _clean(org["ticker"]), "branch": branch_code(org.get("okonh")), "inn": str(org["inn"] or ""),
                     "periods": periods, **({"flags": {period_key(p): f for p, f in flags.items()}} if flags else {})})
    rows.sort(key=lambda r: r["id"])
    return {"updated": date.today().isoformat(), "members": rows}, stats


def _compact(statement: Statement) -> dict[str, int]:
    return {key: round(value) for key, value in statement.metrics.items() if round(value)}


def _clean(value) -> str:
    return " ".join(str(value or "").split())


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--raw", type=Path, default=Path("raw"))
    parser.add_argument("--out", type=Path, default=Path("data/market"))
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    for sector in SOURCES:
        data, stats = build(args.raw, sector)
        if not data["members"]:
            print(f"{sector}: ma'lumot yo'q, eski fayl qoldirildi")
            continue
        path = args.out / f"{sector}.json"
        if path.exists() and json.loads(path.read_text(encoding="utf-8"))["members"] == data["members"]:
            print(f"{sector}: o'zgarish yo'q")
            continue
        # Har tashkilot alohida satrda: git tarixida faqat o'zgargan satrlar saqlanadi.
        lines = ",\n".join(json.dumps(m, ensure_ascii=False, separators=(",", ":")) for m in data["members"])
        path.write_text(f'{{"updated":"{data["updated"]}","members":[\n{lines}\n]}}\n', encoding="utf-8")
        print(f"{sector}: {len(data['members'])} ta tashkilot, {dict(stats)}, {path.stat().st_size // 1024} KB")


if __name__ == "__main__":
    main()
