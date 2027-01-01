"""Streamlit ilovasining uslubi va kun/tun tugmasi."""
from __future__ import annotations

import streamlit as st

from .palette import ASSETS, BLOCKS_CSS, DARK, FONT_SIZES, ICON, LIGHT, Palette, variables

__all__ = ["ASSETS", "DARK", "FONT_SIZES", "ICON", "LIGHT", "Palette", "css", "is_dark", "palette", "theme_switch"]


def is_dark() -> bool:
    return st.context.theme.type == "dark"


def palette() -> Palette:
    return DARK if is_dark() else LIGHT


def css(p: Palette, size: str) -> str:
    return f"""<style>
:root {{font-size: {FONT_SIZES[size]}px !important; {variables(p)}}}
{_RULES}{BLOCKS_CSS}</style>"""


_RULES = """
.block-container {padding-top: 4rem; max-width: 1280px;}
.stApp h1 {font-size: 2.1rem; padding-bottom: .3rem;} .stApp h2 {font-size: 1.7rem;} .stApp h3 {font-size: 1.35rem;}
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
