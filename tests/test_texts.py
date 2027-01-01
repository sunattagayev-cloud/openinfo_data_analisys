"""Tarjimalar, raqam formati, matnlar, signallar va bozor o'rni."""
from __future__ import annotations

import ast
import os
import re
from pathlib import Path
from string import Formatter

import pytest

from openinfo import signals
from openinfo.analysis import LAYOUTS, RATIOS, Change
from openinfo.i18n import LANGUAGES, Translator, messages, ratio_diff
from openinfo.market import position, quarterly
from openinfo.narrative import build_narrative, profit_sentence, sentence
from openinfo.periods import Period
from openinfo.schemas import FORMS
from openinfo.service import build_series
from openinfo.signals import build_signals

from .helpers import make_market, parsed, pick, refs_of

UZ, RU, EN = (Translator(code) for code in LANGUAGES)
SPACE = "\u00a0"


# --- Tarjimalar ---

def test_placeholders_match_in_all_languages():
    def names(text):
        return {name for _, name, _, _ in Formatter().parse(text) if name}

    for key, texts in messages().items():
        found = [names(text) for text in texts]
        if key == "say.headline":  # ruscha gap katta harfdan boshlanadi
            found = [{"text" if n == "full" else n for n in f} for f in found]
        assert found[0] == found[1] == found[2], key
        assert all(text.strip() for text in texts), key


def test_edited_locale_file_is_read_again(tmp_path, monkeypatch):
    from openinfo import i18n
    file = tmp_path / "ui.txt"
    file.write_text("app.title | a | b | c\n", encoding="utf-8")
    monkeypatch.setattr(i18n, "LOCALES", tmp_path)
    assert Translator("uz")("app.title") == "a"
    file.write_text("app.title | yangi | b | c\n", encoding="utf-8")
    os.utime(file, ns=(1, 1))
    assert Translator("uz")("app.title") == "yangi"


def test_every_metric_and_ratio_has_a_name():
    needed = {f"metric.{line.key}" for form in FORMS.values() for line in form.lines}
    for plan in LAYOUTS.values():
        needed |= {f"metric.{k}" for k in (*plan.kpis, *plan.results, *plan.market, *(key for key, _ in plan.bridge))}
        needed |= {f"part.{name}" for side in ("assets", "funding", "income", "expenses") for name, _ in getattr(plan, side)}
    for ratios in RATIOS.values():
        for r in ratios:
            needed |= {f"ratio.{r.key}", f"hint.{r.key}", f"group.{r.group}"}
            needed |= {f"{status}.{r.key}" for status in ("good", "watch", "risk") if r.good is not None}
    assert needed <= set(messages())


def test_every_key_used_in_code_exists():
    root = Path(__file__).resolve().parent.parent
    code = "\n".join(p.read_text(encoding="utf-8") for p in [root / "app.py", *root.glob("ui/*.py"), *root.glob("openinfo/*.py")])
    used = set(re.findall(r'\bt\("([a-z_]+\.[a-z_0-9]+)"', code))
    assert len(used) > 80 and used <= set(messages())


def test_signal_texts_and_rules_match():
    tree = ast.parse(Path(signals.__file__).read_text(encoding="utf-8"))
    calls = [n for n in ast.walk(tree) if isinstance(n, ast.Call) and getattr(n.func, "attr", "") == "add" and len(n.args) == 3]
    keys = {c.value for call in calls for c in ast.walk(call.args[2]) if isinstance(c, ast.Constant) and isinstance(c.value, str)}
    assert {f"sig.{key}" for key in keys} == {key for key in messages() if key.startswith("sig.")}


# --- Raqamlar ---

@pytest.mark.parametrize("value, expected", [
    (61845167204, "61,8 trln so'm"), (1e9, "1,0 trln so'm"), (999_960_000, "1,0 trln so'm"), (942389976, "942,4 mlrd so'm"),
    (-28853526.86, "−28,9 mlrd so'm"), (45016.6, "45,0 mln so'm"), (12, "12 ming so'm"), (None, "–"),
])
def test_money_picks_suitable_unit(value, expected):
    assert UZ.money(value).replace(SPACE, " ") == expected


def test_numbers_follow_language():
    assert RU.money(1234567).replace(SPACE, " ") == "1,2 млрд сум" and EN.money(1234567).replace(SPACE, " ") == "1.2 bn UZS"
    assert UZ.number(1234.5).replace(SPACE, " ") == "1 234,5" and EN.number(1234.5) == "1,234.5"
    assert UZ.percent(-0.0004) == "0,0%" and UZ.share(0.0004) == "0,04%"


def test_axis_labels_do_not_round_up_to_the_next_unit():
    assert UZ.money(750_000_000, 0, short=True).replace(SPACE, " ") == "750 mlrd"


# --- Gaplar ---

@pytest.mark.parametrize("now, before, expected", [
    (591932505, 188850389, "Sof foyda 3,1 barobar oshib"),
    (-5e6, 2e6, "Bir yil avvalgi 2,0 mlrd so'm foyda o'rniga 5,0 mlrd so'm zarar ko'rildi."),
    (5e6, -2e6, "Bir yil avvalgi 2,0 mlrd so'm zarardan so'ng 5,0 mlrd so'm sof foyda olindi."),
    (-1e6, -2e6, "Zarar 2,0 mlrd so'mdan 1,0 mlrd so'mga qisqardi."),
])
def test_profit_sentences(now, before, expected):
    assert profit_sentence(UZ, Change(now, before)).replace(SPACE, " ").startswith(expected)


def test_no_percent_when_base_is_negative():
    assert "foizga" not in sentence(UZ, "operating_profit", Change(5e6, -2e6))


@pytest.mark.parametrize("t", [UZ, RU, EN], ids=list(LANGUAGES))
@pytest.mark.parametrize("endpoint, report_id", [("jsc_quarter", 19077), ("bank_annual", 460), ("insurance_annual", 311), ("microfinance_quarter", 66)])
def test_narrative_and_signals_for_every_form(endpoint, report_id, t):
    refs = refs_of((endpoint, report_id))
    series = build_series(pick, refs, refs[0].kind, refs[0].period, 2)
    text = build_narrative(series, None, t)
    found = build_signals(series, None, t)
    assert text.results and text.balance and text.ratios and len(found) >= 3
    everything = [text.headline, *text.summary, *text.results, *text.balance, *text.ratios, *text.warnings, *(s.text for s in found)]
    assert not any(re.search(r"None|\bnan\b|[{}]", line) for line in everything)
    if t is not UZ:
        assert not any("so'm" in line for line in everything)


def test_loss_is_the_first_signal():
    series = build_series(pick, refs_of(("insurance_annual", 311)), "annual", Period(2025), 2)
    first = build_signals(series, None, UZ)[0]
    assert first.severity == "bad" and "zarar" in first.text


# --- Bozor ---

def test_position_in_market():
    market = make_market(Period(2025))
    current, previous = market.members[7].statement(Period(2025), "bank"), market.members[7].statement(Period(2024), "bank")
    place = position(market, current, previous, 7, "Yettinchi")
    assets = next(s for s in place.standings if s.key == "total_assets")
    assert (assets.rank, assets.count, assets.previous_rank) == (3, 9, 3)
    assert assets.share == pytest.approx(7 / 45) and assets.market_growth == pytest.approx(0.2)
    assert [name for name, _, own in assets.top if own] == ["Yettinchi"]
    assert all(r.value == pytest.approx(r.median) for r in place.ratios)


def test_new_company_is_ranked_even_if_absent_from_snapshot():
    market = make_market(Period(2025))
    place = position(market, parsed("bank_annual", 460), None, 999, "Yangi")
    assets = next(s for s in place.standings if s.key == "total_assets")
    assert assets.count == 10 and assets.previous_rank is None


def test_too_few_peers_gives_no_position():
    assert position(make_market(Period(2025), 3), parsed("bank_annual", 460), None, 999, "Yangi") is None


def test_market_signals_mention_rank_change():
    market = make_market(Period(2025))
    current, previous = market.members[7].statement(Period(2025), "bank"), market.members[7].statement(Period(2024), "bank")
    previous.metrics = {k: v / 3 for k, v in previous.metrics.items()}
    from openinfo.service import Series
    series = Series([previous, current])
    texts = [s.text for s in build_signals(series, position(market, current, previous, 7, "Yettinchi"), UZ) if s.topic == "market"]
    assert any("Jami aktivlar bozordan tez o'smoqda" in text and "→ 3" in text for text in texts)


def test_quarterly_values_are_separated_from_cumulative():
    market = make_market(Period(2025))
    base = market.members[5]
    base.periods = {f"2025Q{q}": {"net_profit": value} for q, value in ((1, 10.0), (2, 25.0), (4, 60.0))}
    values = quarterly(market.history(5), "net_profit")
    assert values == [(Period(2025, 1), 10.0), (Period(2025, 2), 15.0)]  # III chorak yo'q, IV chorakni ajratib bo'lmaydi


@pytest.mark.parametrize("now, before, expected", [
    ((0.1, 0.05, 8), (0.2, 0.05, 8), "margin"), ((0.1, 0.05, 8), (0.1, 0.05, 4), "leverage"),
    ((-0.1, 0.05, 8), (0.2, 0.05, 8), "margin"), ((-0.1, -0.05, 8), (-0.2, 0.05, 8), "turnover"), ((0.1, 0.05, -8), (0.1, 0.05, 8), "leverage"),
])
def test_roe_driver_handles_sign_changes(now, before, expected):
    """"Madad Invest Bank" holati: operatsion daromad manfiydan musbatga o'tgan."""
    from openinfo.analysis import DuPont
    from openinfo.narrative import _driver
    assert _driver(DuPont(*now), DuPont(*before)) == expected


@pytest.mark.parametrize("value, unit, shown", [(0.09876, "%", "9,88%"), (1.5, "x", "1,50"), (45.0, "days", "45,00\u00a0kun"), (3.456, "years", "3,46\u00a0yil")])
def test_ratios_have_two_decimals(value, unit, shown):
    assert Translator("uz").ratio_value(value, unit) == shown


def test_ratio_change_matches_the_numbers_on_screen():
    """9,88% va 9,75% yonida farq -0,13 bo'lishi kerak, yaxlitlanmagan -0,138 emas."""
    t = Translator("uz")
    assert (t.ratio_value(0.098846, "%"), t.ratio_value(0.097466, "%")) == ("9,88%", "9,75%")
    assert t.ratio_change(ratio_diff(0.097466, 0.098846, "%"), "%") == "−0,13\u00a0f.p."
    assert t.ratio_change(ratio_diff(0.10001, 0.10002, "%"), "%") == "0"
    assert ratio_diff(None, 0.1, "%") is None
