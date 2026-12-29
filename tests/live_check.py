"""Haqiqiy openinfo.uz API'ni tekshirish: har bir manzildan eng yangi hisobotni o'qiydi va ilovani to'rt sohada ochib ko'radi.

    python -m tests.live_check
"""
from __future__ import annotations

import sys

from openinfo.client import OpenInfoClient, OpenInfoError
from openinfo.config import ENDPOINTS, PAGE_SIZE
from openinfo.i18n import Translator
from openinfo.parser import parse_statement
from openinfo.periods import detect_period


# Soha -> (STIR, davr, til): Anorbank, Asia Insurance, O'zmetkombinat, Agat Credit.
PAGES = {"bank": ("207324986", "2026Q3", "uz"), "insurance": ("205613819", "2025Q4", "ru"),
         "jsc": ("200460222", "2026Q3", "en"), "microfinance": ("304463924", "2026Q3", "uz")}


def open_pages() -> int:
    """Ilovani haqiqiy ma'lumot bilan ishga tushirish."""
    from streamlit.testing.v1 import AppTest
    failed = 0
    for sector, (inn, period, language) in PAGES.items():
        app = AppTest.from_file("../app.py", default_timeout=180)
        app.query_params.update({"sector": sector, "org": inn, "period": period, "lang": language})
        app.run()
        problems = [e.message for e in app.exception] + [e.value for e in app.error]
        titles = [s.value for s in app.subheader]
        failed += bool(problems) or len(titles) < 8
        print(f"{'XATO' if problems or len(titles) < 8 else 'OK  '}  ilova, {sector}: {len(titles)} ta blok {problems or ''}")
    return failed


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
    failed += open_pages()
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
