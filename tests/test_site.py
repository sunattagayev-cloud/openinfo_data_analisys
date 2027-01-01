"""HTML sayt: yig'ish, to'plamlar va bitta faylga joylangan hisobot."""
from __future__ import annotations

import gzip
import json
import re
from base64 import b64decode
from collections import defaultdict
from html.parser import HTMLParser
from pathlib import Path

import pytest

from openinfo.i18n import LANGUAGES, Translator, messages
from openinfo.periods import Period
from tools.site_build import build_site, market_map
from web.bundle import FONT, shell, standalone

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


def test_market_map_matches_the_list(site):
    """Xarita yig'indisi ro'yxatdagi aktivlar yig'indisiga teng, har bir katak ro'yxatda bor."""
    home = read(site[0] / "data" / "home.uz.bin")
    for sector, data in home["maps"].items():
        listed = dict(re.findall(r'data-org="([^"]+)".*?</td><td[^>]*>.*?</td><td data-v="(\d+)"', home["tables"][sector]))
        assert sum(map(int, listed.values())) == pytest.approx(data["total"], abs=len(listed))
        assert sum(cell[2] for cell in data["cells"]) == pytest.approx(data["total"], abs=len(listed))
        assert {cell[0] for cell in data["cells"] if cell[0]} <= set(listed)
        assert {cell[5] for cell in data["cells"]} <= {heat for heat, _ in home["legend"]}


def test_smaller_companies_share_one_tile():
    rows = [{"key": str(i), "name": f"AJ {i}", "assets": 1000.0 * (i + 1), "profit": -1.0 if i % 2 else 1.0, "equity": 1.0, "roe": 0.13,
             "period": Period(2025)} for i in range(50)]
    data = market_map(rows, Translator("uz"))
    assert len(data["cells"]) == 41 and data["cells"][-1][0] == "" and data["cells"][-1][5] == "x"
    assert sum(cell[2] for cell in data["cells"]) == data["total"] == sum(r["assets"] for r in rows)
    assert [cell[5] for cell in data["cells"][:2]] == ["l", "3"]


def test_report_has_a_band_and_profit_line(site):
    lines = 0
    for path in (site[0] / "data").glob("*/*.ru.bin"):
        for page in read(path)["pages"]:
            band, rest = page["html"].split("<!--lead-->")
            assert 'class="org-title"' in band and 'class="kpis"' in rest
            lines += 'class="profile"' in band  # kamida uch chorak ma'lum bo'lsa
    assert lines


def test_font_covers_every_letter_in_use():
    """Shriftda yo'q harf boshqa shriftda chiqib qoladi, shuning uchun barcha matn va nomlar tekshiriladi."""
    fonttools = pytest.importorskip("fontTools.ttLib")
    pytest.importorskip("brotli")
    texts = "".join(text for row in messages().values() for text in row)
    for path in Path("data/market").glob("*.json"):
        texts += "".join((m["name"] or "") + (m["short"] or "") for m in json.loads(path.read_text(encoding="utf-8"))["members"])
    needed = {c for c in texts if c.isalnum() or c in "‘’“”«»ʻʼ"}
    for name in FONT[1].values():
        covered = {chr(c) for c in fonttools.TTFont(Path("web/fonts") / name).getBestCmap()}
        assert not needed - covered, sorted(needed - covered)


def test_ratio_change_equals_the_difference_on_screen(site):
    """Barcha sahifalar: qiymatlar ikki xonali va "O'zgarish" ustuni yonidagi ikki raqam ayirmasiga aynan teng."""
    def number(text):
        return float(re.match(r"[−+]?[\d\u00a0]+(?:,\d+)?", text)[0].replace("\u00a0", "").replace(",", ".").replace("−", "-"))

    checked = 0
    for path in (site[0] / "data").glob("*/*.uz.bin"):
        for page in read(path)["pages"]:
            table = page["html"].split('id="panel-ratios"')[1].split('id="panel-data"')[0]
            for cells in re.findall(r'<tr><td>[^<]+<div class="hint">.*?</div></td>(.*?)</tr>', table):
                before, now, change = ([""] * 3 + re.findall(r"<td[^>]*>([^<]*)</td>", cells.rsplit("<td", 1)[0]))[-3:]  # oxirgi ustun - baho
                if "–" in (before, now, change) or not (before and now and change):
                    continue
                assert re.search(r",\d\d(?!\d)", now) and re.search(r",\d\d(?!\d)", before), (now, before)
                assert round(number(now) - number(before), 2) == pytest.approx(number(change), abs=1e-9), (path.name, page["key"], cells)
                checked += 1
    assert checked > 150


def test_closed_companies_are_left_out(tmp_path):
    """Litsenziyasi yo'q tashkilot sahifasi yaratilmaydi, izlaganda esa sababi aytiladi."""
    bank = next(r for r in REAL if r["org"]["inn"] == 201055108)
    raw = write_raw(tmp_path / "raw")
    closed = {**bank, "org": {**bank["org"], "id": 938, "inn": 310454165, "name": "YANGI BANK", "short": "YANGI BANK"}}
    records = [*(r for r in REAL if r["endpoint"] == bank["endpoint"]), closed]
    lines = "".join(json.dumps({k: v for k, v in r.items() if k != "endpoint"}) + "\n" for r in records)
    (raw / f"{bank['endpoint']}.jsonl.gz").write_bytes(gzip.compress(lines.encode()))
    build_site(raw, tmp_path / "public")
    home = read(tmp_path / "public" / "data" / "home.uz.bin")
    assert "YANGI BANK" not in home["tables"]["bank"] and "201055108" in home["tables"]["bank"]
    assert not (tmp_path / "public" / "data" / "bank" / "310454165.uz.bin").exists()
    assert "15.01.2026" in home["closed"]["310454165"]
