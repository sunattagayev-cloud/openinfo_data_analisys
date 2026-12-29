"""Haqiqiy openinfo.uz API'ni tekshirish: har bir manzildan eng yangi hisobotni o'qib ko'radi.

    python -m tests.live_check
"""
from __future__ import annotations

import sys

from openinfo.client import OpenInfoClient, OpenInfoError
from openinfo.config import ENDPOINTS, PAGE_SIZE
from openinfo.i18n import Translator
from openinfo.parser import parse_statement
from openinfo.periods import detect_period


def main() -> int:
    client, t, failed = OpenInfoClient(), Translator("uz"), 0
    for endpoint in ENDPOINTS.values():
        try:
            rows = client.list_reports(endpoint)
            if not rows:
                raise ValueError("ro'yxat bo'sh")
            statement = parse_statement(client.get_report(endpoint, rows[0]["id"]), endpoint.form, endpoint.kind,
                                        detect_period(rows[0], endpoint.kind))
            assets = statement.get("total_assets")
            if assets is None or statement.get("net_profit") is None:
                raise ValueError("kerakli satrlar topilmadi, hisobot shakli o'zgargan bo'lishi mumkin")
            print(f"OK    {endpoint.key}: {len(rows)}/{PAGE_SIZE} ta yozuv, {rows[0]['organization_short_name']}, "
                  f"{t.period(statement.period)}, aktivlar {t.money(assets)}, tuzatishlar: {len(statement.fixes)}")
        except (OpenInfoError, ValueError, KeyError) as error:
            failed += 1
            print(f"XATO  {endpoint.key}: {error}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
