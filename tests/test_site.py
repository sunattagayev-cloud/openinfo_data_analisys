"""HTML sayt: yig'ish, to'plamlar va bitta faylga joylangan hisobot."""
from __future__ import annotations

import gzip
import json
import re
from base64 import b64decode
from collections import defaultdict
from html.parser import HTMLParser

import pytest

from openinfo.i18n import LANGUAGES
from tools.site_build import build_site
from web.bundle import shell, standalone

from .helpers import REAL, REAL_JSC

VOID = {"meta", "link", "img", "br", "input"}


def write_raw(folder):
    """Haqiqiy hisobotlar namunasini `market-data` shoxidagi ko'rinishda yozish."""
    files = defaultdict(list)
    for record in (*REAL, *REAL_JSC):
        files[record["endpoint"]].append({k: v for k, v in record.items() if k != "endpoint"})
    folder.mkdir(exist_ok=True)
    for endpoint, records in files.items():
        (folder / f"{endpoint}.jsonl.gz").write_bytes(gzip.compress("".join(json.dumps(r) + "\n" for r in records).encode()))
    return folder


@pytest.fixture(scope="module")
def site(tmp_path_factory):
    folder = tmp_path_factory.mktemp("site")
    stats = build_site(write_raw(folder / "raw"), folder / "public")
    return folder / "public", stats


def read(path) -> dict:
    return json.loads(gzip.decompress(path.read_bytes()))


class Balance(HTMLParser):
    """Ochilgan har bir teg yopilganini tekshiradi."""

    def __init__(self):
        super().__init__()
        self.stack: list[str] = []

    def handle_starttag(self, tag, attrs):
        if tag not in VOID and tag != "path":
            self.stack.append(tag)

    def handle_endtag(self, tag):
        assert self.stack and self.stack[-1] == tag, f"</{tag}> kutilmagan joyda: {self.stack[-3:]}"
        self.stack.pop()


def assert_balanced(html: str) -> None:
    parser = Balance()
    parser.feed(re.sub(r"<path [^>]*/>", "", html))
    assert not parser.stack


def test_every_company_has_three_languages(site):
    folder, stats = site
    assert stats["xato"] == 0 and stats["tashkilot"] >= 6
    files = [p for p in (folder / "data").glob("*/*.bin")]
    assert len(files) == stats["tashkilot"] * len(LANGUAGES)


def test_pages_are_complete_and_well_formed(site):
    for path in (site[0] / "data").glob("*/*.bin"):
        bundle = read(path)
        assert bundle["pages"] and bundle["key"] in path.name
        for page in bundle["pages"]:
            assert_balanced(page["html"])
            assert page["html"].count('class="panel"') == 6 and "<!--tabs-->" in page["html"]
            assert not re.search(r"None|\bnan\b|\binf\b|\{[a-z]+\}", re.sub(r"<[^>]+>", " ", page["html"])), (path.name, page["key"])


def test_latest_period_comes_first_and_fourth_quarter_is_annual(site):
    asaka = read(site[0] / "data" / "bank" / "201589828.uz.bin")
    keys = [p["key"] for p in asaka["pages"]]
    assert keys == sorted(keys, reverse=True) and keys[0] == "2026Q3"
    assert all(p["annual"] == p["key"].endswith("Q4") for p in asaka["pages"])


def test_list_has_every_company(site):
    folder, _ = site
    home = read(folder / "data" / "home.ru.bin")
    for sector, count in home["counts"].items():
        listed = set(re.findall(r'data-org="([^"]+)"', home["tables"][sector]))
        assert len(listed) == count == len(list((folder / "data" / sector).glob("*.ru.bin")))
        assert_balanced(home["tables"][sector])


def test_shell_needs_nothing_from_outside(site):
    html = (site[0] / "index.html").read_text(encoding="utf-8")
    assert html == shell()
    assert not re.search(r'<(?:script|link|img|iframe)[^>]+(?:src|href)="(?!data:)', html)
    assert "@import" not in html and "url(http" not in html
    config = json.loads(re.search(r'<script id="config" type="application/json">(.*?)</script>', html, re.S)[1])
    assert all(set(texts) == set(config["texts"]["uz"]) for texts in config["texts"].values())
    used = set(re.findall(r'\bt\("((?:app|set|pick|web|tab|sector)\.[a-z_]+)"\)', html))
    assert len(used) > 15 and used <= set(config["texts"]["uz"])


def test_single_file_keeps_the_report_inside():
    packed = gzip.compress(b'{"name": "</script><b>"}')
    html = standalone({"uz": packed}, "uz")
    data = json.loads(re.search(r'<script id="embed" type="application/json">(.*?)</script>', html, re.S)[1])
    assert data["lang"] == "uz" and b64decode(data["data"]["uz"]) == packed


def test_company_name_cannot_inject_markup(tmp_path):
    record = json.loads(json.dumps(next(r for r in REAL_JSC)))
    record["org"].update(name='<img src=x onerror="alert(1)">', short="<script>alert(1)</script>", inn=1)
    raw = tmp_path / "raw"
    raw.mkdir()
    (raw / f"{record['endpoint']}.jsonl.gz").write_bytes(gzip.compress((json.dumps(record) + "\n").encode()))
    build_site(raw, tmp_path / "public")
    page = read(tmp_path / "public" / "data" / "jsc" / "1.uz.bin")["pages"][0]["html"]
    table = read(tmp_path / "public" / "data" / "home.uz.bin")["tables"]["jsc"]
    assert "<img src=x" not in page and "<script" not in page and "<script" not in table


def test_two_year_view_hides_the_oldest_period(site):
    anor = read(site[0] / "data" / "bank" / "207324986.uz.bin")
    for page in anor["pages"]:
        assert ('class="y3"' in page["html"]) == (page["years"] == 3)
