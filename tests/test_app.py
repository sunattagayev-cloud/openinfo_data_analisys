"""Ilovaning o'zini mock API bilan boshidan oxirigacha yurgizish."""
from __future__ import annotations

import threading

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
    yield AppTest.from_file("../app.py", default_timeout=60).run()
    server.shutdown()


def choose(app, text):
    box = app.selectbox[0]
    index = next(i for i, option in enumerate(box.options) if text in option)
    return box.select_index(index).run()


def test_start_page_has_no_errors(app):
    assert not app.exception and not app.error


def test_bank_annual_three_years(app):
    choose(app, "NAMUNA BANK")
    assert not app.exception and not app.error
    assert "Koeffitsiyentlar" in [s.value for s in app.subheader]


@pytest.mark.parametrize("sector, name", [("jsc", "metkombinat"), ("insurance", "ASIA INSURANCE"), ("microfinance", "AGAT CREDIT")])
def test_other_sectors(app, sector, name):
    app.segmented_control[0].set_value(sector).run()
    choose(app, name)
    assert not app.exception and not app.error
    assert "Xulosa" in [s.value for s in app.subheader]


def test_search_by_inn(app):
    app.text_input[0].set_value("201589828").run()
    assert not app.exception and app.selectbox[0].options == ["Asakabank · ASBU · STIR 201589828"]


def test_excel_export_has_all_sheets():
    from io import BytesIO

    from openpyxl import load_workbook

    from openinfo.narrative import build_narrative
    from openinfo.periods import Period
    from openinfo.service import build_series
    from ui.export import to_excel

    from .test_core import pick, refs_of

    series = build_series(pick, refs_of(("bank_annual", 902), ("bank_annual", 903)), "annual", Period(2025), 2)
    book = load_workbook(BytesIO(to_excel(series, build_narrative(series), ["izoh"], "Namuna")))
    assert len(book.sheetnames) == 5
    assert [c.value for c in book["Ko'rsatkichlar, mln so'm"][1]][2:4] == ["2024-yil", "2025-yil"]
