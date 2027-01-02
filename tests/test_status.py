"""Faoliyati tugatilgan tashkilotlar hech qayerda ko'rinmasligi kerak."""
import json
import re
from pathlib import Path

import pytest

from openinfo import catalog, status
from openinfo.config import SECTORS
from openinfo.i18n import LANGUAGES, Translator
from openinfo.market import DATA, load_market
from openinfo.periods import Period
from tests import samples
from tests.helpers import pick

YANGI = "310454165"


def test_closed_list_is_valid():
    rows = status.closed()
    assert len(rows) >= 11
    for inn, c in rows.items():
        assert re.fullmatch(r"\d{9}", inn) and c.name and c.sector in status.LICENSED and c.source.startswith("https://"), c
    assert not status.is_closed("207246047")  # Madad Invest Bank: Markaziy bank ro'yxatida bor


def test_company_of_another_kind_is_left_out_of_banks():
    umrc = status.find_closed("UMRC SPV")
    assert umrc.inn == "312024342" and umrc.date is None
    assert "Banklar" in umrc.note(Translator("uz")) and "litsenziya" not in umrc.note(Translator("uz"))
    assert status.find_closed("O'zIQMK").inn == "306834286"
    assert not {"312024342", "306834286"} & {m.inn for m in load_market("bank").members.values()}


def test_tayanch_is_among_banks():
    """2025-yil 24-oktabrda bank litsenziyasini olgan, sobiq "Tayyab Finance" mikromoliya tashkiloti."""
    assert "309942744" in {m.inn for m in load_market("bank").members.values()}
    assert "309942744" not in {m.inn for m in load_market("microfinance").members.values()}


def test_every_closed_company_was_in_the_data():
    """STIR xato yozilsa, tashkilot chiqib ketmaydi: har bir satr jamlanmadagi tashkilotga mos kelishi kerak."""
    known = {m["inn"] for sector in SECTORS for m in json.loads((DATA / f"{sector}.json").read_text(encoding="utf-8"))["members"]}
    assert set(status.closed()) <= known


@pytest.mark.parametrize("sector", list(SECTORS))
def test_market_has_no_closed_companies(sector):
    members = load_market(sector).members.values()
    assert members and not [m.short for m in members if status.is_closed(m.inn)]


def _directory(rows, sector="bank"):
    class Client:
        def list_reports(self, endpoint, search=None, max_pages=1):
            return rows if endpoint.key == f"{sector}_quarter" else []
    return Client()


def _row(org_id, inn, name, year, quarter="7"):
    return {**samples.list_row(pick("bank_quarter", samples.database()["bank/quarter"][0]["id"])), "organization": org_id, "organization_inn": inn,
            "organization_name": name, "organization_short_name": name, "reporting_year": f"{year}-09-30", "quarter_no": quarter,
            "pub_date": f"{year}-10-25T10:00:00"}


def test_directory_and_search_skip_closed_and_silent_companies():
    rows = [_row(i, str(200000000 + i), f"Bank {i}", 2026) for i in range(1, 5)]
    rows += [_row(8, YANGI, "YANGI BANK", 2025), _row(9, "200000009", "Eski bank", 2022)]
    assert [o.id for o in catalog.load_directory(_directory(rows), "bank")] == [1, 2, 3, 4]
    assert 8 not in [o.id for o in catalog.search_organizations(_directory(rows), "bank", "bank")]


def test_companies_without_license_requirement_may_be_silent():
    latest = {1: Period(2026, 3), 2: Period(2026, 3), 3: Period(2026, 3), 4: Period(2023, 4), 5: Period(2025, 1), 6: Period(2030, 4)}
    assert status.silent("bank", latest) == {4}  # bitta xato sana (2030) me'yorni o'zgartirmaydi
    assert status.silent("jsc", latest) == set()


@pytest.mark.parametrize("text, found", [("Yangi bank", YANGI), (YANGI, YANGI), ("farovon sug‘urta", "305472880"), ("universal", "200811765"),
                                         ("ban", None), ("Hamkorbank", None)])
def test_closed_company_is_explained_in_search(text, found):
    gone = status.find_closed(text)
    assert (gone and gone.inn) == found
    if gone:
        for code in LANGUAGES:
            assert re.search(r"\d\d\.\d\d\.20\d\d", gone.note(Translator(code)))


def test_file_edited_in_excel_is_read(tmp_path, monkeypatch):
    path = tmp_path / "closed.csv"
    path.write_bytes(b"\xef\xbb\xbf" + Path(status.FILE).read_bytes().replace(b"\n", b"\r\n") + b",,,,\r\n")
    monkeypatch.setattr(status, "FILE", path)
    status._read.cache_clear()
    assert status.is_closed(YANGI) and len(status.closed()) >= 11
    status._read.cache_clear()
