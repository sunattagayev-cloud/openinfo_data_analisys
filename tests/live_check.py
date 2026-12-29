"""Haqiqiy openinfo.uz API'ni tekshirish: har bir manzildan eng yangi hisobotni o'qib ko'radi.

    python -m tests.live_check
"""
from __future__ import annotations

import sys

from openinfo.client import OpenInfoClient, OpenInfoError
from openinfo.config import ENDPOINTS, PAGE_SIZE
from openinfo.formatting import money
from openinfo.parser import parse_statement


def main() -> int:
    client, failed = OpenInfoClient(), 0
    for endpoint in ENDPOINTS.values():
        try:
            rows = client.list_reports(endpoint)
            if not rows:
                raise ValueError("ro'yxat bo'sh")
            statement = parse_statement(client.get_report(endpoint, rows[0]["id"]), endpoint.form, endpoint.kind)
            assets = statement.get("total_assets")
            if assets is None or statement.get("net_profit") is None:
                raise ValueError("kerakli satrlar topilmadi, hisobot shakli o'zgargan bo'lishi mumkin")
            print(f"OK    {endpoint.name}: {len(rows)}/{PAGE_SIZE} ta yozuv, {rows[0]['organization_short_name']}, "
                  f"{statement.period.label}, aktivlar {money(assets)}")
        except (OpenInfoError, ValueError, KeyError) as error:
            failed += 1
            print(f"XATO  {endpoint.name}: {error}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
