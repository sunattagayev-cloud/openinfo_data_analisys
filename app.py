"""openinfo.uz hisobotlari asosida bitta tashkilotning moliyaviy tahlili."""
from __future__ import annotations

import re
from datetime import date
from html import escape
from urllib.parse import urlencode

import streamlit as st

from openinfo import status
from openinfo.catalog import Organization, ReportRef, find_reports, load_directory, search_organizations
from openinfo.client import OpenInfoError, shared_client
from openinfo.config import ENDPOINTS, SECTORS
from openinfo.i18n import LANGUAGES, Translator
from openinfo.market import Market, parse_key, period_key, shared_market
from openinfo.periods import Period
from openinfo.service import Series, build_series
from openinfo.view import Analysis, find_positions, scope_name
from ui import blocks, chart_data, frames, state, theme
from ui.charts import Charts
from ui.export import to_excel
from ui.palette import logo
from web.bundle import SITE_URL, single_report

HOUR = 3600
SITE_LINK = '<a href="https://openinfo.uz" target="_blank" rel="noopener">openinfo.uz</a>'
SECTIONS = ("results", "balance", "market", "ratios", "data")

language = state.seed("lang", "lang", list(LANGUAGES), "uz")
t = Translator(language)
st.set_page_config(page_title=f"{t('app.page_title')}: openinfo.uz", page_icon=theme.ICON, layout="wide")
st.html(theme.css(theme.palette(), state.seed("size", "size", list(theme.FONT_SIZES), "normal")))


# --- Keshlangan so'rovlar: openinfo.uz so'rovlar sonini cheklaydi ----------------
# Bu yerda st.cache_resource ishlatilmaydi: kod yangilanganda Streamlit modullarni qayta yuklaydi, u esa eski modul
# obyektlarini saqlab qoladi va ular yangilari bilan mos kelmaydi. Doimiy obyektlar o'z modulida keshlanadi.

@st.cache_data(ttl=6 * HOUR, show_spinner=False)
def directory(sector: str) -> list[Organization]:
    return load_directory(shared_client(), sector)


@st.cache_data(ttl=HOUR, show_spinner=False)
def search(sector: str, text: str) -> list[Organization]:
    found = search_organizations(shared_client(), sector, text)
    if sector in status.LICENSED:  # u yerda faoliyat yuritayotganlarning hammasi ro'yxatda bor
        known = {o.id for o in directory(sector)}
        found = [o for o in found if o.id in known]
    return found


@st.cache_data(ttl=HOUR, show_spinner=False)
def reports(sector: str, organization: Organization) -> list[ReportRef]:
    return find_reports(shared_client(), sector, organization)


@st.cache_data(ttl=24 * HOUR, max_entries=500, show_spinner=False)
def report(endpoint: str, report_id: int) -> dict:
    return shared_client().get_report(ENDPOINTS[endpoint], report_id)


# --- Sozlamalar -------------------------------------------------------------------

def header():
    """Sahifa tepasi. Qaytaradigan joyi tanlov ma'lum bo'lgach to'ldiriladi: HTML variant havolasi shu tashkilotni ochadi."""
    brand, languages, settings = st.columns([4.2, 2.1, 1.3], vertical_alignment="center")
    brand.html(logo(theme.is_dark()))
    languages.segmented_control(t("set.language"), list(LANGUAGES), format_func=LANGUAGES.get, key="lang", required=True,
                                label_visibility="collapsed")
    state.save("lang", st.session_state["lang"], "uz")
    with settings, st.popover(t("set.title"), width="stretch"):
        st.caption(t("set.theme"))
        theme.theme_switch({"System": t("set.theme_system"), "Light": t("set.theme_light"), "Dark": t("set.theme_dark")})
        _choice("size", list(theme.FONT_SIZES), "normal", lambda k: t(f"set.size_{k}"), t("set.size"))
        _choice("view", ["tabs", "page"], "tabs", lambda k: t(f"set.layout_{k}"), t("set.layout"))
        if "sections" not in st.session_state:
            wanted = st.query_params.get("sections", ",".join(SECTIONS)).split(",") if state.is_first_run() else SECTIONS
            st.session_state["sections"] = [s for s in SECTIONS if s in wanted]
        st.session_state["sections"] = list(st.session_state["sections"])
        st.pills(t("set.sections"), SECTIONS, format_func=lambda k: t(f"tab.{k}"), key="sections", selection_mode="multi")
        state.save("sections", ",".join(s for s in SECTIONS if s in st.session_state["sections"]), ",".join(SECTIONS))
        st.caption(t("set.saved"))
    st.title(t("app.title"), anchor=False)
    return st.empty()


def basis(slot, period: Period | None = None) -> None:
    params = st.query_params.to_dict() | ({"period": period_key(period)} if period else {})
    html_site = f"{SITE_URL}?{urlencode(params)}".rstrip("?")
    slot.html(f'<p class="basis">{t("app.basis", site=SITE_LINK)} '
              f'<a href="{escape(html_site)}" target="_blank" rel="noopener">{t("web.other_version")}</a></p>')


def _choice(key: str, options: list, default, label, title: str) -> None:
    state.seed(key, key, options, default)
    st.segmented_control(title, options, format_func=label, key=key, required=True)
    state.save(key, st.session_state[key], default)


# --- Tanlov -----------------------------------------------------------------------

def choose_organization() -> tuple[str, Organization | None]:
    state.seed("sector", "sector", list(SECTORS), "bank")
    sector = st.segmented_control(t("pick.sector"), list(SECTORS), format_func=lambda k: t(f"sector.{k}"), key="sector", required=True)
    state.save("sector", sector, "bank")
    left, right = st.columns([4, 1.3], vertical_alignment="bottom")
    with right, st.popover(t("pick.not_listed"), width="stretch"):
        query = st.text_input(t("pick.search"), key=f"query-{sector}",
                              help=t("pick.search_licensed" if sector in status.LICENSED else "pick.search_help")).strip()
    key = f"org-{sector}"
    with st.spinner(t("load.directory")):
        options = directory(sector)
        chosen = st.session_state.get(key)
        wanted = st.query_params.get("org") if chosen is None and state.is_first_run() else None
        if wanted:
            chosen = next((o for o in options if wanted in (o.inn, str(o.id))), None) or next(
                (o for o in search(sector, wanted) if o.inn == wanted), None)
        found = search(sector, query) if query else []
    if found:
        options = found
        known = chosen and any(o.id == chosen.id for o in found)
        chosen = chosen if known else found[0] if len(found) == 1 else None
    elif query:
        gone = status.find_closed(query)
        right.caption(gone.note(t) if gone else t("pick.nothing"))
    if wanted and not chosen and (gone := status.find_closed(wanted)):
        st.info(gone.note(t))
    if chosen:
        chosen = next((o for o in options if o.id == chosen.id), chosen)
    if chosen and chosen not in options:
        options = [chosen, *options]
    st.session_state[key] = chosen
    with left:
        organization = st.selectbox(t("pick.organization"), options, index=None, format_func=lambda o: o.label, key=key,
                                    placeholder=t("pick.organization_hint", count=len(options)))
    state.save("org", (organization.inn or str(organization.id)) if organization else None)
    return sector, organization


def choose_period(refs: list[ReportRef]) -> tuple[str, Period, int]:
    wanted = _wanted_period()
    kinds = [k for k in ("annual", "quarter") if any(r.kind == k for r in refs)]
    if "kind" not in st.session_state and wanted:
        st.session_state["kind"] = "annual" if wanted.quarter == 4 else "quarter"
    state.seed("kind", "", kinds, kinds[0])
    first, second, third = st.columns([1.2, 1.6, 1.6], vertical_alignment="bottom")
    kind = first.segmented_control(t("pick.kind"), kinds, format_func=lambda k: t(f"pick.{k}"), key="kind", required=True)
    periods = [r.period for r in refs if r.kind == kind]
    key = f"period-{kind}"
    if key not in st.session_state and wanted in periods:
        st.session_state[key] = wanted
    state.seed(key, "", periods, periods[0])
    period = second.selectbox(t("pick.period"), periods, format_func=t.period, key=key)
    state.save("period", period_key(period), period_key(max(r.period for r in refs if r.kind == kinds[0])))
    if kind == "quarter":
        third.caption(t("pick.quarter_note", period=t.period(period.previous_year())))
        return kind, period, 2
    with third:
        state.seed("years", "years", [2, 3], 3)
        count = st.segmented_control(t("pick.compare"), [2, 3], format_func=lambda n: t("pick.years", count=n), key="years", required=True)
    state.save("years", str(count), "3")
    return kind, period, count


def _wanted_period() -> Period | None:
    text = st.query_params.get("period", "") if state.is_first_run() else ""
    return parse_key(text) if re.fullmatch(r"\d{4}Q[1-4]", text) else None


# --- Tahlil bo'limlari --------------------------------------------------------------

class Page:
    def __init__(self, series: Series, sector: str, organization: Organization, market: Market | None):
        self.series, self.sector, self.organization, self.market = series, sector, organization, market
        self.positions = find_positions(series, market, organization.id, organization.short_name, organization.branch)
        self.analysis = Analysis(series, self.positions, market, t)
        self.main, self.narrative, self.signals = self.analysis.main, self.analysis.narrative, self.analysis.signals
        self.charts = Charts(t, theme.palette(), theme.FONT_SIZES[st.session_state["size"]] * 0.82)

    def top(self) -> None:
        series, org, narrative = self.series, self.organization, self.narrative
        title, action = st.columns([5, 1.2], vertical_alignment="center")
        title.html(blocks.organization_header(series.current, org.name, org.inn, t))
        file_name = re.sub(r"[^\w-]+", "_", f"{org.short_name}_{t.period(series.current.period)}").strip("_")
        action.download_button(t("head.excel"), lambda: to_excel(series, narrative, self.signals, self.main, org.name, t),
                               file_name=f"{file_name}.xlsx", width="stretch")
        action.download_button(t("web.get_file"), lambda: single_report(series, self.positions, self.market, self.sector, org.inn, org.name,
                                                                        org.short_name, t.language),
                               file_name=f"{file_name}.html", mime="text/html", width="stretch")
        st.html(f'<p class="headline">{narrative.headline}</p>')
        if narrative.warnings:
            st.warning("  \n".join(narrative.warnings))
        st.html(blocks.kpi_cards(series, self.main, t))
        if self.main and self.market.sector == "jsc":
            st.caption(t("kpi.scope", group=scope_name(self.main.scope, t)))

    def overview(self) -> None:
        left, right = st.columns(2, gap="large")
        with left:
            st.subheader(t("sec.concerns"), anchor=False)
            st.html(blocks.signal_list(self.analysis.signals_of("bad", "warn"), t("sec.no_concerns"), t))
        with right:
            st.subheader(t("sec.strengths"), anchor=False)
            st.html(blocks.signal_list(self.analysis.signals_of("good"), t("sec.no_strengths"), t))
        notes = self.analysis.signals_of("info")
        columns = st.columns(2, gap="large") if notes else [st.container()]
        with columns[0]:
            st.subheader(t("sec.summary"), anchor=False)
            st.html(blocks.facts(self.narrative.summary))
        if notes:
            with columns[1]:
                st.subheader(t("sec.notes"), anchor=False)
                st.html(blocks.signal_list(notes, "", t))

    def results(self) -> None:
        series, charts = self.series, self.charts
        st.subheader(t("sec.results"), anchor=False)
        left, right = st.columns([1.35, 1], gap="large")
        with left:
            plot(charts.results(series), "results")
        right.html(blocks.facts(self.narrative.results))
        bridge = charts.bridge(series.current, series.previous) if series.previous else None
        if bridge:
            st.subheader(t("sec.bridge"), anchor=False)
            st.caption(t("sec.bridge_note"))
            plot(bridge, "bridge")
        st.subheader(t("sec.mix"), anchor=False)
        self._pair(("income", "expenses"))
        self._dynamics()

    def _pair(self, sides: tuple[str, str]) -> None:
        for column, side in zip(st.columns(2, gap="large"), sides):
            with column:
                st.caption(t(f"sec.{side}"))
                figure = self.charts.composition(self.series, side)
                if figure:
                    plot(figure, side)
                else:
                    st.info(t("sec.no_balance"))

    def _dynamics(self) -> None:
        options = chart_data.dynamics_keys(self.series)
        if not options:
            return
        st.subheader(t("sec.dynamics"), anchor=False)
        st.caption(t("sec.dynamics_note"))
        state.seed("dynamics", "", options, options[0])
        key = st.segmented_control(t("market.metric"), options, format_func=t.metric, key="dynamics", required=True,
                                   label_visibility="collapsed")
        plot(self.charts.dynamics(self.series, key), "dynamics-chart")

    def balance(self) -> None:
        st.subheader(t("sec.structure"), anchor=False)
        self._pair(("assets", "funding"))
        st.html(blocks.facts(self.narrative.balance))
        trend = self.charts.balances(self.series)
        if trend:
            st.subheader(t("sec.trend"), anchor=False)
            plot(trend, "trend")

    def market_position(self) -> None:
        if not self.positions:
            st.info(t("market.none"))
            return
        scopes = list(self.positions)
        scope = scopes[0]
        if len(scopes) > 1:
            state.seed("scope", "", scopes, scopes[0])
            scope = st.segmented_control(t("market.scope"), scopes, key="scope", required=True,
                                         format_func=lambda k: scope_name(k, t))
        place = self.positions[scope]
        texts = self.narrative.market if place is self.main else []
        count = max([s.count for s in place.standings] + [r.count for r in place.ratios])
        st.caption(t("market.updated", date=date.fromisoformat(self.market.updated).strftime("%d.%m.%Y"), count=count))
        if place.standings:
            left, right = st.columns([1.25, 1], gap="large")
            with left:
                st.subheader(t("sec.rank"), anchor=False)
                st.html(blocks.rank_table(self.series, place, t))
                st.html(blocks.facts(texts))
            with right:
                st.subheader(t("sec.top"), anchor=False)
                standings = {s.key: s for s in place.standings}
                state.seed("leaders", "", list(standings), next(iter(standings)))
                key = st.selectbox(t("market.metric"), list(standings), format_func=t.metric, key="leaders", label_visibility="collapsed")
                plot(self.charts.leaders(standings[key]), "leaders-chart")
        if place.ratios:
            st.subheader(t("sec.peers"), anchor=False)
            st.caption(t("sec.peers_note"))
            st.html(blocks.peer_table(self.series, place, t))

    def ratios(self) -> None:
        table = blocks.dupont_table(self.series, t)
        left, right = st.columns([1.35, 1], gap="large")
        with left:
            st.subheader(t("tab.ratios"), anchor=False)
            st.html(blocks.facts(self.narrative.ratios))
        if table:
            with right:
                st.subheader(t("sec.dupont"), anchor=False)
                st.caption(t("sec.dupont_note"))
                st.html(table)
        st.html(blocks.ratio_table(self.series, t))
        st.caption(t("foot.ratios"))

    def data(self) -> None:
        narrative = self.narrative
        st.subheader(t("sec.quality"), anchor=False)
        if not narrative.corrections and not narrative.mismatches:
            st.caption(t("sec.clean"))
        if narrative.corrections:
            with st.expander(t("sec.fixes"), expanded=True):
                st.caption(t("sec.fixes_note"))
                st.html(blocks.corrections(narrative.corrections, t))
        if narrative.mismatches:
            with st.expander(t("sec.mismatches")):
                st.html(blocks.facts(narrative.mismatches))
        tables = {t("sec.metrics"): frames.metrics_frame(self.series, t), t("sec.balance_lines"): frames.lines_frame(self.series, "balance", t),
                  t("sec.income_lines"): frames.lines_frame(self.series, "income", t)}
        for i, (tab, frame) in enumerate(zip(st.tabs(list(tables)), tables.values())):
            with tab:
                if i:
                    st.caption(t("sec.lines_note"))
                st.dataframe(frames.styled(frame, t), hide_index=True, width="stretch")

    def show(self) -> None:
        self.top()
        parts = {"overview": self.overview, "results": self.results, "balance": self.balance, "market": self.market_position,
                 "ratios": self.ratios, "data": self.data}
        names = ["overview", *(s for s in SECTIONS if s in st.session_state["sections"])]
        if st.session_state["view"] == "page":
            for name in names:
                if name != "overview":
                    st.divider()
                    st.header(t(f"tab.{name}"), anchor=name)
                parts[name]()
        else:
            for name, tab in zip(names, st.tabs([t(f"tab.{n}") for n in names])):
                with tab:
                    parts[name]()
        links = ", ".join(f"[{t.period(s.period)}]({s.source_url})" for s in self.series.statements if s.source_url)
        st.caption(t("foot.source", links=links))


def plot(figure, key: str) -> None:
    st.plotly_chart(figure, width="stretch", theme=None, key=key, config={"displayModeBar": False})


def main() -> None:
    slot = header()
    basis(slot)
    try:
        sector, organization = choose_organization()
        basis(slot)
        if organization is None:
            st.caption(f"{t('app.choose')} {t('app.intro')}")
            state.finish()
            return
        with st.spinner(t("load.reports")):
            refs = reports(sector, organization)
        if not refs:
            st.warning(t("app.no_reports"))
            return
        kind, period, count = choose_period(refs)
        basis(slot, period)
        state.finish()
        st.divider()
        market = shared_market(sector)
        with st.spinner(t("load.reports")):
            series = build_series(report, refs, kind, period, count, market, organization.id)
        if series.current.is_empty:
            st.warning(t("app.empty_report"))
            return
        Page(series, sector, organization, market).show()
    except OpenInfoError as error:
        st.error(t(f"error.{error.code}", **error.values))
        if st.button(t("app.retry")):
            st.rerun()


main()
