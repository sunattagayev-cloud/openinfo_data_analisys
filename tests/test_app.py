"""Ilovaning o'zini mock API bilan boshidan oxirigacha yurgizish."""
from __future__ import annotations

import sys
import threading
from io import BytesIO
from pathlib import Path

import pytest

from openinfo import config

from .mock_api import serve


@pytest.fixture()
def app(monkeypatch):
    from streamlit.testing.v1 import AppTest
    import streamlit as st

    server = serve()
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setattr(config, "BASE_URL", f"http://127.0.0.1:{server.server_port}/reports")
    st.cache_data.clear()
    yield AppTest.from_file("../app.py", default_timeout=60)
    server.shutdown()


def choose(app, text):
    box = next(b for b in app.selectbox if b.key.startswith("org-"))
    index = next(i for i, option in enumerate(box.options) if text in option)
    return box.select_index(index).run()


def clean(app):
    return not app.exception and not app.error


def subheaders(app):
    return [s.value for s in app.subheader]


def test_start_page_has_no_errors(app):
    app.run()
    assert clean(app) and app.title[0].value == "Tashkilot moliyaviy tahlili"


@pytest.mark.parametrize("language, text", [("uz", "e'lon qilingan hisobotlar asosida"), ("ru", "на основе отчетов"), ("en", "based on reports")])
def test_source_of_the_analysis_is_shown_at_the_top(app, language, text):
    app.query_params["lang"] = language
    app.run()
    assert clean(app) and any(text in block.proto.body and "https://openinfo.uz" in block.proto.body for block in app.get("html"))


@pytest.mark.parametrize("dark, grey", [(False, "#575756"), (True, "#d6d6d5")])
def test_logo_fits_the_theme(dark, grey):
    from base64 import b64decode

    from ui.palette import ICON, logo
    svg = b64decode(logo(dark).split("base64,")[1].split('"')[0]).decode()
    assert grey in svg and "#1d71b8" in svg and Path(ICON).exists()


@pytest.mark.parametrize("sector, name", [("bank", "NAMUNA BANK"), ("jsc", "metkombinat"), ("insurance", "ASIA INSURANCE"), ("microfinance", "AGAT CREDIT")])
@pytest.mark.parametrize("language, title", [("uz", "Signallar"), ("ru", "Сигналы"), ("en", "Signals")])
def test_every_sector_in_every_language(app, sector, name, language, title):
    app.query_params["lang"] = language
    app.query_params["sector"] = sector
    app.run()
    choose(app, name)
    assert clean(app)
    assert {"uz": "Kuchli tomonlar", "ru": "Сильные стороны", "en": "Strengths"}[language] in subheaders(app)


def test_link_restores_the_same_view(app):
    app.query_params.update({"org": "201589828", "period": "2025Q4", "years": "2", "view": "page", "sections": "results,ratios", "lang": "en"})
    app.run()
    assert clean(app)
    assert [h.value for h in app.header] == ["Results", "Ratios"]
    assert app.session_state["years"] == 2 and app.session_state["org-bank"].short_name == "Asakabank"


def test_html_version_opens_the_same_report(app):
    app.run()
    choose(app, "NAMUNA BANK")
    assert clean(app)
    link = next(block.proto.body for block in app.get("html") if "github.io" in block.proto.body)
    assert "org=999999999" in link and "period=" in link
    assert [b.proto.label for b in app.get("download_button")] == ["Excelga yuklash", "HTML yuklab olish"]


def test_choices_are_written_to_the_link(app):
    app.run()
    app.segmented_control(key="lang").set_value("ru").run()
    choose(app, "NAMUNA BANK")
    app.segmented_control(key="kind").set_value("quarter").run()
    app.segmented_control(key="size").set_value("large").run()
    assert clean(app)
    found = {key: value[0] if isinstance(value, list) else value for key, value in dict(app.query_params).items()}
    assert found["lang"] == "ru" and found["org"] == "999999999" and found["period"] == "2026Q3" and found["size"] == "large"


def test_language_change_keeps_the_organization(app):
    app.run()
    choose(app, "NAMUNA BANK")
    app.segmented_control(key="lang").set_value("en").run()
    assert clean(app) and app.session_state["org-bank"].inn == "999999999" and "Strengths" in subheaders(app)


def test_app_survives_a_code_update(app, monkeypatch):
    """Kod yangilanganda Streamlit barcha modullarni qayta yuklaydi, sessiya va keshlar esa eskiligicha qoladi."""
    monkeypatch.setenv("OPENINFO_BASE_URL", config.BASE_URL)
    app.query_params.update({"org": "201589828", "period": "2025Q4"})  # Asakabank: bozor bazasida boshqa davrlari ham bor
    app.run()
    assert clean(app)
    ours = {name: module for name, module in sys.modules.items() if name.split(".")[0] in ("openinfo", "ui")}
    try:
        for name in ours:
            del sys.modules[name]
        app.segmented_control(key="lang").set_value("ru").run()
        assert sys.modules["openinfo.periods"] is not ours["openinfo.periods"]
        assert clean(app) and "Сильные стороны" in subheaders(app)
        box = next(b for b in app.selectbox if b.key == "org-bank")
        assert len([o for o in box.options if "Asakabank" in o]) == 1
    finally:
        for name in [n for n in sys.modules if n.split(".")[0] in ("openinfo", "ui")]:
            del sys.modules[name]
        sys.modules.update(ours)


def test_search_by_inn(app):
    app.run()
    app.text_input[0].set_value("201589828").run()
    box = next(b for b in app.selectbox if b.key == "org-bank")
    assert clean(app) and box.options == ["Asakabank · ASBU · 201589828"]


@pytest.mark.parametrize("language", ["uz", "ru", "en"])
def test_excel_export_has_all_sheets(language):
    from openpyxl import load_workbook

    from openinfo.i18n import Translator
    from openinfo.market import position
    from openinfo.narrative import build_narrative
    from openinfo.periods import Period
    from openinfo.service import build_series
    from openinfo.signals import build_signals
    from ui.export import to_excel

    from .helpers import make_market, pick, refs_of

    t = Translator(language)
    series = build_series(pick, refs_of(("bank_annual", 902), ("bank_annual", 903)), "annual", Period(2025), 2)
    place = position(make_market(Period(2025)), series.current, series.previous, 9001, "Namuna")
    book = load_workbook(BytesIO(to_excel(series, build_narrative(series, place, t), build_signals(series, place, t), place, "Namuna", t)))
    assert len(book.sheetnames) == 6
    assert [c.value for c in book.worksheets[1][1]][2:4] == [t.period(Period(2024)), t.period(Period(2025))]


def test_closed_company_is_explained_not_shown(app):
    app.query_params["org"] = "310454165"  # Yangi bank: litsenziyasi 15.01.2026 da chaqirib olingan
    app.run()
    assert clean(app) and any("15.01.2026" in i.value for i in app.info)
    app.text_input[0].set_value("Yevroosiyo").run()
    assert clean(app) and any("27.08.2025" in c.value for c in app.caption)
