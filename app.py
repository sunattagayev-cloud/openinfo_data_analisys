"""openinfo.uz hisobotlari asosida bitta tashkilotning moliyaviy tahlili."""
from __future__ import annotations

import re

import streamlit as st

from openinfo.analysis import quality_issues
from openinfo.catalog import Organization, ReportRef, find_reports, load_directory, search_organizations
from openinfo.client import OpenInfoClient, OpenInfoError
from openinfo.config import ENDPOINTS, SECTORS
from openinfo.narrative import build_narrative
from openinfo.service import Series, build_series
from ui import blocks, charts, theme
from ui.export import to_excel

HOUR = 3600
KINDS = {"annual": "Yillik", "quarter": "Choraklik"}

st.set_page_config(page_title="Moliyaviy tahlil: openinfo.uz", layout="wide")
st.html(theme.CSS)


# --- Keshlangan so'rovlar: openinfo.uz so'rovlar sonini cheklaydi ----------------

@st.cache_resource
def client() -> OpenInfoClient:
    return OpenInfoClient()


@st.cache_data(ttl=6 * HOUR, show_spinner="Tashkilotlar ro'yxati yuklanmoqda...")
def directory(sector: str) -> list[Organization]:
    return load_directory(client(), sector)


@st.cache_data(ttl=HOUR, show_spinner="openinfo.uz saytidan qidirilmoqda...")
def search(sector: str, text: str) -> list[Organization]:
    return search_organizations(client(), sector, text)


@st.cache_data(ttl=HOUR, show_spinner="Hisobotlar ro'yxati olinmoqda...")
def reports(sector: str, organization: Organization) -> list[ReportRef]:
    return find_reports(client(), sector, organization)


@st.cache_data(ttl=24 * HOUR, max_entries=500, show_spinner="Hisobot yuklanmoqda...")
def report(endpoint: str, report_id: int) -> dict:
    return client().get_report(ENDPOINTS[endpoint], report_id)


# --- Tanlov ---------------------------------------------------------------------

def choose_organization() -> tuple[str, Organization | None]:
    sector = st.segmented_control("Soha", list(SECTORS), format_func=lambda k: SECTORS[k].label,
                                  default="bank", required=True)
    left, right = st.columns([4, 1.3], vertical_alignment="bottom")
    with right, st.popover("Ro'yxatda yo'qmi?", width="stretch"):
        query = st.text_input("Nomi, STIR yoki tiker bo'yicha qidirish", key=f"query-{sector}",
                              help="Uzoq vaqtdan beri hisobot topshirmagan tashkilotlar ham topiladi.")
    options = directory(sector)
    if query.strip():
        found = search(sector, query)
        if found:
            options = found
        else:
            right.caption("Hech narsa topilmadi.")
    with left:
        organization = st.selectbox("Tashkilot", options, index=0 if query.strip() and len(options) == 1 else None,
                                    format_func=lambda o: o.label, key=f"org-{sector}-{query}",
                                    placeholder=f"Nomi, tikeri yoki STIR ({len(options)} ta tashkilot)")
    return sector, organization


def choose_period(refs: list[ReportRef]) -> tuple[str, object, int]:
    kinds = [k for k in KINDS if any(r.kind == k for r in refs)]
    first, second, third = st.columns([1.2, 1.6, 1.6], vertical_alignment="bottom")
    kind = first.segmented_control("Hisobot turi", kinds, format_func=KINDS.get, default=kinds[0], required=True)
    periods = [r.period for r in refs if r.kind == kind]
    period = second.selectbox("Davr", periods, format_func=lambda p: p.label, key=f"period-{kind}")
    if kind == "quarter":
        third.caption(f"{period.previous_year().label} bilan solishtiriladi. Raqamlar yil boshidan jamlangan.")
        return kind, period, 2
    count = third.segmented_control("Taqqoslash", [2, 3], format_func=lambda n: f"{n} yil", default=3, required=True)
    return kind, period, count


# --- Natija ---------------------------------------------------------------------

def show(series: Series, organization: Organization) -> None:
    current, previous = series.current, series.previous
    narrative, issues = build_narrative(series), quality_issues(series.current, series.previous)

    title, action = st.columns([5, 1.2], vertical_alignment="center")
    title.html(blocks.organization_header(current, organization.name))
    file_name = re.sub(r"[^\w-]+", "_", f"{organization.short_name}_{current.period.label}").strip("_")
    action.download_button("Excelga yuklash", to_excel(series, narrative, [*issues, *series.remarks], organization.name),
                           file_name=f"{file_name}.xlsx", width="stretch")

    st.html(f'<p class="headline">{narrative.headline}</p>')
    if series.remarks:
        st.info(" ".join(series.remarks))
    if issues:
        with st.expander(f"Hisobotdagi nomuvofiqliklar: {len(issues)} ta", expanded=True):
            st.html(blocks.bullet_list(issues, ""))
    st.html(blocks.kpi_cards(series))

    st.subheader("Daromad va foyda", anchor=False)
    left, right = st.columns([1.35, 1], gap="large")
    with left:
        figure, unit = charts.results(series)
        st.caption(f"Asosiy natijalar, {unit}")
        plot(figure, "results")
    right.html(blocks.prose(narrative.profit))

    bridge = charts.bridge(current, previous) if previous else None
    if bridge:
        figure, unit = bridge
        st.subheader("Sof foyda nima hisobiga o'zgardi", anchor=False)
        st.caption(f"Har bir omilning sof foydaga ta'siri, {unit}. Xarajat kamaygan bo'lsa, ta'siri musbat.")
        plot(figure, "bridge")

    st.subheader("Balans tarkibi", anchor=False)
    left, right = st.columns(2, gap="large")
    for column, side, name in ((left, "assets", "Aktivlar, % da"), (right, "funding", "Mablag' manbalari, % da")):
        with column:
            st.caption(name)
            figure = charts.composition(series, side)
            if figure:
                plot(figure, side)
            else:
                st.info("Hisobotda balans ma'lumotlari yo'q.")
    st.html(blocks.prose(narrative.balance))

    st.subheader("Xulosa", anchor=False)
    left, right = st.columns(2, gap="large")
    with left:
        st.markdown("**Kuchli tomonlar**")
        st.html(blocks.bullet_list(narrative.strengths, "Aniq ajralib turgan kuchli tomon topilmadi."))
    with right:
        st.markdown("**E'tibor talab qiladi**")
        st.html(blocks.bullet_list(narrative.concerns, "Jiddiy xavf belgisi topilmadi."))

    st.subheader("Koeffitsiyentlar", anchor=False)
    st.html(blocks.prose(narrative.ratios))
    st.html(blocks.ratio_table(series))
    st.caption("Baho umumiy amaliyotdagi mo'ljallarga asoslangan, rasmiy me'yor emas. "
               "Sohaga qarab boshqacha talqin qilinishi mumkin. f.p. = foiz punkti.")

    st.subheader("Batafsil raqamlar", anchor=False)
    tabs = st.tabs(["Asosiy ko'rsatkichlar", "Balans satrlari", "Moliyaviy natija satrlari"])
    frames = (blocks.metrics_frame(series), blocks.raw_frame(series, "balance_lines"),
              blocks.raw_frame(series, "income_lines"))
    for tab, frame in zip(tabs, frames):
        numeric = {c: st.column_config.NumberColumn(format="localized") for c in frame.select_dtypes("number")}
        with tab:
            st.caption("mln so'm")
            st.dataframe(frame, hide_index=True, column_config=numeric, width="stretch")

    st.caption("Manba: " + ", ".join(f"[{s.period.label}]({s.source_url})" for s in series.statements if s.source_url)
               + ". Ma'lumotlar openinfo.uz saytida tashkilotning o'zi e'lon qilgan hisobotlardan olindi. "
                 "Tahlil axborot uchun, investitsiya tavsiyasi emas.")


def plot(figure, key: str) -> None:
    st.plotly_chart(figure, width="stretch", theme=None, key=key, config={"displayModeBar": False})


def main() -> None:
    st.title("Tashkilot moliyaviy tahlili", anchor=False)
    try:
        sector, organization = choose_organization()
        if organization is None:
            st.caption("Tahlilni ko'rish uchun tashkilotni tanlang.")
            return
        refs = reports(sector, organization)
        if not refs:
            st.warning("Bu tashkilotning hisobotlari topilmadi.")
            return
        kind, period, count = choose_period(refs)
        st.divider()
        show(build_series(report, refs, kind, period, count), organization)
    except OpenInfoError as error:
        st.error(str(error))
        if st.button("Qayta urinish"):
            st.rerun()


main()
