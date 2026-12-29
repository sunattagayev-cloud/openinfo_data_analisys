"""Tanlovlarni manzil qatorida saqlash: sahifa yangilanganda yoki havola yuborilganda shu ko'rinish ochiladi."""
from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import Any

import streamlit as st

_STARTED = "_url_read"


def seed(key: str, param: str, options: Sequence, default: Any, encode: Callable[[Any], str] = str) -> Any:
    """Vidjet yaratilishidan oldin uning qiymatini belgilash: sessiyadagi, birinchi ochilishda esa manzildagi qiymat."""
    value = st.session_state.get(key)
    if value is None and _STARTED not in st.session_state and param in st.query_params:
        wanted = st.query_params[param]
        value = next((o for o in options if encode(o) == wanted), None)
    if value not in options:  # kod yangilangach sessiyadagi obyekt eski sinfdan bo'lishi mumkin: matni bo'yicha topamiz
        value = next((o for o in options if value is not None and str(o) == str(value)), default)
    st.session_state[key] = value
    return value


def save(param: str, value: str | None, default: str | None = None) -> None:
    if value is None or value == default:
        if param in st.query_params:
            del st.query_params[param]
    elif st.query_params.get(param) != value:
        st.query_params[param] = value


def is_first_run() -> bool:
    return _STARTED not in st.session_state


def finish() -> None:
    st.session_state[_STARTED] = True
