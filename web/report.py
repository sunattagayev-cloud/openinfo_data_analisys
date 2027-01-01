"""Bitta davr uchun tahlil sahifasining HTML matni. Bo'limlar Streamlit ilovasidagi bilan bir xil."""
from __future__ import annotations

from datetime import date
from html import escape

from openinfo.i18n import Translator
from openinfo.market import Position
from openinfo.view import Analysis, scope_name
from ui import blocks, chart_data

from . import charts

TABS = ("overview", "results", "balance", "market", "ratios", "data")


def page(analysis: Analysis, name: str, inn: str) -> str:
    t = analysis.t
    panels = {"overview": _overview, "results": _results, "balance": _balance, "market": _market, "ratios": _ratios, "data": _data}
    body = "".join(f'<section class="panel" id="panel-{tab}" role="tabpanel" aria-label="{escape(t(f"tab.{tab}"))}">'
                   f'<h2 class="print-only">{escape(t(f"tab.{tab}"))}</h2>{panels[tab](analysis, t)}</section>' for tab in TABS)
    return f"{_top(analysis, name, inn, t)}<!--tabs-->{body}{_sources(analysis, t)}"


def _h(text: str, note: str = "") -> str:
    return f"<h3>{escape(text)}</h3>" + (f'<p class="note">{escape(note)}</p>' if note else "")


def _pair(left: str, right: str, css: str = "") -> str:
    return f'<div class="pair {css}"><div>{left}</div><div>{right}</div></div>'


def _switch(group: str, options: list[tuple[str, str, str]]) -> str:
    """Tugmalar va ular almashtiradigan bloklar: (kalit, yozuv, HTML). Skriptsiz birinchisi ko'rinadi."""
    if len(options) == 1:
        return options[0][2]
    buttons = "".join(f'<button type="button" data-show="{group}-{key}" aria-pressed="{str(not i).lower()}">{escape(label)}</button>'
                      for i, (key, label, _) in enumerate(options))
    bodies = "".join(f'<div data-part="{group}-{key}"{" hidden" if i else ""}>{html}</div>' for i, (key, _, html) in enumerate(options))
    return f'<div class="switcher"><div class="seg wrap">{buttons}</div>{bodies}</div>'


def _top(a: Analysis, name: str, inn: str, t: Translator) -> str:
    """`<!--lead-->` gacha: sarlavha tasmasi. Undan keyin: ogohlantirishlar va asosiy ko'rsatkichlar."""
    html = (blocks.organization_header(a.series.current, name, inn, t) + f'<p class="headline">{escape(a.narrative.headline)}</p>'
            + charts.profile(a.series, t) + "<!--lead-->")
    if a.narrative.warnings:
        html += f'<div class="warning">{"".join(f"<p>{escape(w)}</p>" for w in a.narrative.warnings)}</div>'
    html += blocks.kpi_cards(a.series, a.main, t)
    if a.main and a.market.sector == "jsc":
        html += f'<p class="note">{escape(t("kpi.scope", group=scope_name(a.main.scope, t)))}</p>'
    return html


def _overview(a: Analysis, t: Translator) -> str:
    concerns = _h(t("sec.concerns")) + blocks.signal_list(a.signals_of("bad", "warn"), t("sec.no_concerns"), t)
    strengths = _h(t("sec.strengths")) + blocks.signal_list(a.signals_of("good"), t("sec.no_strengths"), t)
    summary, notes = _h(t("sec.summary")) + blocks.facts(a.narrative.summary), a.signals_of("info")
    return _pair(concerns, strengths) + (_pair(summary, _h(t("sec.notes")) + blocks.signal_list(notes, "", t)) if notes else summary)


def _results(a: Analysis, t: Translator) -> str:
    html = _h(t("sec.results")) + _pair(charts.results(a.series, t), blocks.facts(a.narrative.results), "wide-left")
    bridge = charts.bridge(a.series, t)
    if bridge:
        html += _h(t("sec.bridge"), t("sec.bridge_note")) + bridge
    html += _h(t("sec.mix")) + _mix(a, t, "income", "expenses")
    keys = chart_data.dynamics_keys(a.series)
    if keys:
        html += _h(t("sec.dynamics"), t("sec.dynamics_note")) + _switch(
            "dynamics", [(key, t.metric(key), charts.dynamics(a.series, key, t)) for key in keys])
    return html


def _mix(a: Analysis, t: Translator, *sides: str) -> str:
    empty = f'<p class="note">{escape(t("sec.no_balance"))}</p>'
    return _pair(*(f'<p class="note">{escape(t(f"sec.{side}"))}</p>{charts.composition(a.series, side, t) or empty}' for side in sides))


def _balance(a: Analysis, t: Translator) -> str:
    html = _h(t("sec.structure")) + _mix(a, t, "assets", "funding") + blocks.facts(a.narrative.balance)
    trend = charts.balances(a.series, t)
    return html + (_h(t("sec.trend")) + trend if trend else "")


def _market(a: Analysis, t: Translator) -> str:
    if not a.positions:
        return f'<p class="note">{escape(t("market.none"))}</p>'
    return _switch("scope", [(scope, scope_name(scope, t), _place(a, place, t)) for scope, place in a.positions.items()])


def _place(a: Analysis, place: Position, t: Translator) -> str:
    count = max([s.count for s in place.standings] + [r.count for r in place.ratios])
    updated = date.fromisoformat(a.market.updated).strftime("%d.%m.%Y")
    html = f'<p class="note">{escape(t("market.updated", date=updated, count=count))}</p>'
    if place.standings:
        ranks = _h(t("sec.rank")) + blocks.rank_table(a.series, place, t)
        if place is a.main:
            ranks += blocks.facts(a.narrative.market)
        top = _h(t("sec.top")) + _switch(f"leaders-{place.scope}", [(s.key, t.metric(s.key), charts.leaders(s, t)) for s in place.standings])
        html += _pair(ranks, top, "wide-left")
    if place.ratios:
        html += _h(t("sec.peers"), t("sec.peers_note")) + blocks.peer_table(a.series, place, t)
    return html


def _ratios(a: Analysis, t: Translator) -> str:
    table, facts = blocks.dupont_table(a.series, t), _h(t("tab.ratios")) + blocks.facts(a.narrative.ratios)
    html = _pair(facts, _h(t("sec.dupont"), t("sec.dupont_note")) + table, "wide-left") if table else facts
    return html + blocks.ratio_table(a.series, t) + f'<p class="note">{escape(t("foot.ratios"))}</p>'


def _data(a: Analysis, t: Translator) -> str:
    n = a.narrative
    html = _h(t("sec.quality")) + ("" if n.corrections or n.mismatches else f'<p class="note">{escape(t("sec.clean"))}</p>')
    if n.corrections:
        html += (f'<details open><summary>{escape(t("sec.fixes"))}</summary><p class="note">{escape(t("sec.fixes_note"))}</p>'
                 f'{blocks.corrections(n.corrections, t)}</details>')
    if n.mismatches:
        html += f'<details><summary>{escape(t("sec.mismatches"))}</summary>{blocks.facts(n.mismatches)}</details>'
    return html + _h(t("sec.metrics")) + blocks.metrics_table(a.series, t)


def _sources(a: Analysis, t: Translator) -> str:
    links = ", ".join(f'<a href="{escape(s.source_url)}" target="_blank" rel="noopener">{escape(t.period(s.period))}</a>'
                      for s in a.series.statements if s.source_url)
    return f'<p class="note sources">{t("foot.source", links=links)}</p>'
