"""Ranglar va sahifa uslubi. Kunduzgi va tungi palitralar alohida tanlangan va tekshirilgan."""
from __future__ import annotations

from base64 import b64encode
from dataclasses import dataclass
from pathlib import Path

import streamlit as st


@dataclass(frozen=True)
class Palette:
    ink: str
    muted: str
    grid: str
    line: str
    card: str
    # Davrlar: eskisidan yangisiga. Yangi davr fonda eng yaxshi ajralib turadi.
    periods: tuple[str, str, str]
    # Tarkib guruhlari: tartib o'zgarmaydi. (fon, ustidagi matn)
    categories: tuple[tuple[str, str], ...]
    other: tuple[str, str]
    accent: str
    quiet: str  # ajratilmagan ustunlar
    increase: str
    decrease: str
    total: str
    good: str
    warn: str
    bad: str
    info: str

    def period_colors(self, count: int) -> tuple[str, ...]:
        return {1: self.periods[2:], 2: (self.periods[0], self.periods[2])}.get(count, self.periods)


_INK, _WHITE = "#191919", "#ffffff"
LIGHT = Palette(
    ink=_INK, muted="#5f6368", grid="#e6e8eb", line="#b9bec5", card="#ffffff", periods=("#84b9f3", "#338ced", "#0f4a96"),
    categories=(("#257de0", _WHITE), ("#f47230", _INK), ("#00b894", _INK), ("#f2a600", _INK), ("#ee7fac", _INK), ("#008a17", _WHITE)),
    other=("#cfd3d8", _INK), accent="#0f4a96", quiet="#a9c8ec", increase="#257de0", decrease="#ec4647", total="#8b9096",
    good="#006c10", warn="#8a5a00", bad="#b42324", info="#3c5a80")
DARK = Palette(
    ink="#ececec", muted="#a3a7ad", grid="#2c2e33", line="#4a4d54", card="#1c1d20", periods=("#1757ac", "#338ced", "#84b9f3"),
    categories=(("#338ced", _INK), ("#e76624", _INK), ("#00a888", _INK), ("#d28e05", _INK), ("#e24d8b", _INK), ("#0aac23", _INK)),
    other=("#4a4d54", "#ececec"), accent="#84b9f3", quiet="#2f5f99", increase="#338ced", decrease="#eb6263", total="#7d828a",
    good="#4cc764", warn="#e0a52e", bad="#ff8583", info="#9dbfe8")

ASSETS = Path(__file__).parent / "assets"
ICON = str(ASSETS / "icon.png")
FONT_SIZES = {"small": 14.5, "normal": 16, "large": 18.5}


def is_dark() -> bool:
    return st.context.theme.type == "dark"


def palette() -> Palette:
    return DARK if is_dark() else LIGHT


def logo() -> str:
    """Tashkilot logotipi. Tungi rejimda faqat kulrang harflar ochartiriladi: asl rangi qora fonda ko'rinmaydi."""
    svg = (ASSETS / "logo.svg").read_text(encoding="utf-8")
    if is_dark():
        svg = svg.replace("#575756", "#d6d6d5")
    return f'<img class="logo" alt="SNS Ratings" src="data:image/svg+xml;base64,{b64encode(svg.encode()).decode()}">'


def css(p: Palette, size: str) -> str:
    return f"""<style>
:root {{font-size: {FONT_SIZES[size]}px !important; --ink: {p.ink}; --muted: {p.muted}; --card: {p.card}; --grid: {p.grid};
  --line: {p.line}; --good: {p.good}; --warn: {p.warn}; --bad: {p.bad}; --info: {p.info}; --accent: {p.accent}; --quiet: {p.quiet};}}
{_RULES}</style>"""


_RULES = """
.block-container {padding-top: 4rem; max-width: 1280px;}
.stApp h1 {font-size: 2.1rem; padding-bottom: .3rem;} .stApp h2 {font-size: 1.7rem;} .stApp h3 {font-size: 1.35rem;}
.logo {display: block; height: 4.4rem; width: auto; max-width: 100%;}
.basis {margin: 0 0 .6rem; color: var(--muted); font-size: 1rem; line-height: 1.5;}
.basis a, .basis a:visited {color: var(--accent) !important;}
.org-title {font-size: 1.55rem; font-weight: 650; line-height: 1.25; margin: 0; color: var(--ink);}
.org-meta {color: var(--muted); font-size: .9rem; margin: .25rem 0 0;}
.headline {font-size: 1.12rem; line-height: 1.5; margin: 1rem 0 .4rem; color: var(--ink); max-width: 62rem;}
.kpis {display: grid; grid-template-columns: repeat(auto-fit, minmax(max(10rem, 22%), 1fr)); gap: .75rem; margin: .6rem 0 .8rem;}
.kpi {background: var(--card); border: 1px solid var(--grid); border-radius: 8px; padding: .8rem .95rem;}
.kpi-name {color: var(--muted); font-size: .84rem;}
.kpi-value {font-size: 1.4rem; font-weight: 650; color: var(--ink); margin: .15rem 0 .1rem; white-space: nowrap;}
.kpi-delta {font-size: .84rem; color: var(--muted); line-height: 1.45;}
.good {color: var(--good); font-weight: 600;} .bad {color: var(--bad); font-weight: 600;}
.warn {color: var(--warn); font-weight: 600;} .info {color: var(--info); font-weight: 600;}
.facts {margin: 0; padding-left: 1.1rem; color: var(--ink);} .facts li {margin-bottom: .45rem; line-height: 1.5;}
.facts li::marker {color: var(--line);}
ul.signals {list-style: none !important; margin: 0 !important; padding: 0 !important; color: var(--ink);}
.signals li {margin: 0 !important; display: grid; grid-template-columns: 1.2rem 1fr; gap: .15rem .5rem; padding: .55rem 0; border-bottom: 1px solid var(--grid); line-height: 1.45;}
.signals li:last-child {border-bottom: 0;}
.signals small {color: var(--muted); font-size: .8rem;}
.signals small b {font-weight: 600;}
details.more summary {cursor: pointer; color: var(--muted); font-size: .9rem; padding: .4rem 0;}
.grid-table {width: 100%; border-collapse: collapse; font-size: .92rem; color: var(--ink);}
.grid-table th {text-align: right; color: var(--muted); font-weight: 500; padding: .4rem .6rem; border-bottom: 1px solid var(--line);}
.grid-table td {text-align: right; padding: .45rem .6rem; border-bottom: 1px solid var(--grid); font-variant-numeric: tabular-nums; white-space: nowrap;}
.grid-table th:first-child, .grid-table td:first-child {text-align: left; white-space: normal;}
.grid-table .left {text-align: left;}
.grid-table .group td {color: var(--muted); font-size: .84rem; padding-top: .9rem; font-weight: 600;}
.grid-table .hint {color: var(--muted); font-size: .8rem;}
.meter {display: inline-block; width: 6.5rem; height: .5rem; border-radius: 4px; background: var(--grid); vertical-align: middle; margin-right: .5rem; overflow: hidden;}
.meter i {display: block; height: 100%; background: var(--accent); border-radius: 4px;}
.table-scroll {overflow-x: auto;}
@media (max-width: 640px) {.kpi {padding: .6rem .7rem;} .kpi-value {font-size: 1.12rem;}}
.fix-period {margin: .6rem 0 .3rem; font-weight: 600; color: var(--ink);}
"""

# Rejim tugmalari Streamlit'ning o'z sozlamasini (localStorage) o'zgartiradi: menyudagi tanlov bilan bir xil.
_SWITCH_JS = """
export default function({parentElement, data}) {
  const key = `stActiveTheme-${window.location.pathname}-v2`;
  let saved = "System";
  try { saved = JSON.parse(localStorage.getItem(key)) || "System"; } catch (e) {}
  const box = parentElement.querySelector(".switch");
  box.replaceChildren(...Object.entries(data.labels).map(([value, label]) => {
    const button = document.createElement("button");
    button.type = "button";
    button.textContent = label;
    button.setAttribute("aria-pressed", String(value === saved));
    button.onclick = () => {
      try { localStorage.setItem(key, JSON.stringify(value)); } catch (e) { return; }
      window.location.reload();
    };
    return button;
  }));
}
"""
_SWITCH_CSS = """
.switch {display: flex; font-family: var(--st-font);}
.switch button {flex: 1; padding: .45rem .8rem; font: inherit; font-size: .95rem; cursor: pointer; color: var(--st-text-color);
  background: var(--st-secondary-background-color); border: 1px solid var(--st-border-color); margin-left: -1px;}
.switch button:first-child {border-radius: 8px 0 0 8px; margin-left: 0;} .switch button:last-child {border-radius: 0 8px 8px 0;}
.switch button[aria-pressed="true"] {border-color: var(--st-primary-color); color: var(--st-primary-color); z-index: 1; font-weight: 600;}
.switch button:focus-visible {outline: 2px solid var(--st-primary-color); outline-offset: 1px;}
"""


def theme_switch(labels: dict[str, str]) -> None:
    """Tizim / Kun / Tun. `labels`: Streamlit rejimi nomi -> tugma yozuvi."""
    component = st.components.v2.component("theme_switch", html='<div class="switch" role="group"></div>', css=_SWITCH_CSS,
                                           js=_SWITCH_JS)
    component(data={"labels": labels}, key="theme-switch")
