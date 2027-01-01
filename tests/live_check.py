"""Haqiqiy openinfo.uz API'ni tekshirish: har bir manzildan eng yangi hisobotni o'qiydi va ilovani to'rt sohada ochib ko'radi.

    python -m tests.live_check
"""
from __future__ import annotations

import re
import sys

import requests

from openinfo import status
from openinfo.catalog import load_directory
from openinfo.client import OpenInfoClient, OpenInfoError
from openinfo.config import ENDPOINTS, PAGE_SIZE
from openinfo.i18n import Translator
from openinfo.market import load_market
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


def check_directory(client: OpenInfoClient) -> int:
    """Streamlit ro'yxatida litsenziyasizlar yo'qligi. Jamlanmada yo'q tashkilotlar ko'zdan kechirish uchun chiqariladi."""
    failed = 0
    for sector in status.LICENSED:
        found, known = load_directory(client, sector), load_market(sector).members
        closed, extra = [o.short_name for o in found if status.is_closed(o.inn)], [o.label for o in found if o.id not in known]
        failed += bool(closed) or len(found) < len(known) * 0.8
        print(f"{'XATO' if closed else 'OK  '}  ro'yxat, {sector}: {len(found)} ta (jamlanmada {len(known)}) {closed or ''} yangi: {extra}")
    return failed


def check_registry() -> None:
    """Mikromoliya tashkilotlarini Markaziy bank reyestri bilan solishtirish. Sayt ochilmasa, tekshiruv to'xtamaydi."""
    try:
        listed: set[str] = set()
        for page in range(1, 21):
            reply = requests.get("https://cbu.uz/uz/credit-organizations/microcredit/", params={"PAGEN_1": page}, timeout=30)
            reply.raise_for_status()
            new = set(re.findall(r"\b[23]\d{8}\b", re.sub(r"<[^>]+>", " ", reply.text))) - listed
            if not new:
                break
            listed |= new
        missing = [f"{m.short} {m.inn}" for m in load_market("microfinance").members.values() if m.inn not in listed
                   and "BANKI" not in m.short.upper()]  # mikromoliya banklari banklar ro'yxatida turadi
        print(f"{'OGOH' if missing else 'OK  '}  Markaziy bank reyestri: {len(listed)} ta STIR, unda yo'qlari: {missing}")
    except requests.RequestException as error:
        print(f"OGOH  Markaziy bank reyestri ochilmadi: {type(error).__name__}")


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
    failed += check_directory(client) + open_pages()
    check_registry()
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
