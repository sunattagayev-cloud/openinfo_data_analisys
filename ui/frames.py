"""Batafsil jadvallar (ekran va Excel uchun): summalar ming so'mda."""
from __future__ import annotations

import pandas as pd

from openinfo.analysis import change, metric
from openinfo.i18n import Translator
from openinfo.service import Series


def metrics_frame(series: Series, t: Translator) -> pd.DataFrame:
    current, previous = series.current, series.previous
    rows = []
    for line in current.form.lines:
        values = [metric(s, line.key) for s in series.statements]
        if not any(values):
            continue
        ch = change(current, previous, line.key)
        rows.append({t("table.section"): t("table.balance" if line.kind == "stock" else "table.income"), t("table.metric"): t.metric(line.key),
                     **{t.period(s.period): v for s, v in zip(series.statements, values)},
                     t("table.change"): ch.diff, t("table.change_pct"): ch.pct})
    return pd.DataFrame(rows)


def lines_frame(series: Series, section: str, t: Translator) -> pd.DataFrame:
    """Hisobotning barcha satrlari: saytdagi nomlari va tuzatishlardan oldingi raqamlari bilan."""
    same_form = [s for s in series.statements if s.form.key == series.current.form.key and any(getattr(s.sheet, section).values())]
    titles: dict[str, str] = {}
    for s in reversed(same_form):
        for code, title in s.titles.get(section, {}).items():
            titles.setdefault(code, title)
    values = {s.period: getattr(s.sheet, section) for s in same_form}
    codes = [c for c in titles if any(v.get(c) for v in values.values())]
    data = {t("table.code"): codes, t("table.line"): [titles[c] for c in codes],
            **{t.period(p): [v.get(c) or 0.0 for c in codes] for p, v in values.items()}}
    if series.current.form.id_field == "title_id":  # bank shaklida rasmiy satr kodi yo'q
        del data[t("table.code")]
    return pd.DataFrame(data)


def styled(frame: pd.DataFrame, t: Translator):
    """Ekranda summalar qulay birlikda, saralash esa haqiqiy qiymat bo'yicha."""
    numeric = list(frame.select_dtypes("number"))
    percent = t("table.change_pct")
    return frame.style.format({c: t.change if c == percent else _money_or_dash(t) for c in numeric}, na_rep="–")


def _money_or_dash(t: Translator):
    return lambda v: "–" if pd.isna(v) or not v else t.money(v)
