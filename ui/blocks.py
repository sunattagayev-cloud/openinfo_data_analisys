"""Matn, kartochka va jadval bloklari (HTML)."""
from __future__ import annotations

from html import escape

import pandas as pd

from openinfo.analysis import COST_KEYS, RATIOS, change, label, layout, metric
from openinfo.formatting import is_flat, money, number, ratio_change, ratio_value, signed
from openinfo.parser import RawLine, Statement
from openinfo.service import Series

from .theme import STATUS


def organization_header(statement: Statement, name: str) -> str:
    org = statement.organization
    detail = org.get("detailinfo") or {}
    meta = [f"STIR {org['inn']}" if org.get("inn") else "", org.get("exchange_ticket_name") or "",
            f"Rahbar: {detail['director_name']}" if (detail.get("director_name") or "-").strip() != "-" else "", org.get("location") or ""]
    text = " · ".join(escape(str(m)) for m in meta if m and m != "-")
    return f'<p class="org-title">{escape(org.get("full_name_text") or name)}</p><p class="org-meta">{text}</p>'


def kpi_cards(series: Series) -> str:
    current, previous = series.current, series.previous
    cards = []
    for key in layout(current).kpis:
        ch = change(current, previous, key)
        if ch.current is None:
            continue
        if ch.previous is None:
            delta = "O'tgan yil bilan taqqoslab bo'lmaydi"
        else:
            before = f"bir yil avval {money(ch.previous)}"
            if ch.current < 0 <= ch.previous:
                delta = f'<span class="bad">▼ manfiyga o\'tdi</span><br>{before}'
            elif ch.previous < 0 <= ch.current:
                delta = f'<span class="good">▲ musbatga qaytdi</span><br>{before}'
            elif ch.pct is None:
                delta = before
            else:
                rising = ch.pct >= 0
                css = "good" if rising != (key in COST_KEYS) else "bad"
                move = signed(number(ch.pct * 100)) + "%"
                delta = f'<span class="{css}">{"▲" if rising else "▼"} {move}</span><br>{before}'
        cards.append(f'<div class="kpi"><div class="kpi-name">{escape(label(current, key))}</div>'
                     f'<div class="kpi-value">{money(ch.current)}</div><div class="kpi-delta">{delta}</div></div>')
    return f'<div class="kpis">{"".join(cards)}</div>'


def prose(texts: list[str]) -> str:
    return '<div class="prose">' + "".join(f"<p>{escape(t)}</p>" for t in texts) + "</div>"


def bullet_list(texts: list[str], empty: str) -> str:
    if not texts:
        return f'<p class="org-meta">{escape(empty)}</p>'
    return '<ul class="verdicts">' + "".join(f"<li>{escape(t)}</li>" for t in texts) + "</ul>"


def ratio_table(series: Series) -> str:
    statements = series.statements
    head = "".join(f"<th>{escape(s.period.label)}</th>" for s in statements)
    if len(statements) > 1:
        head += "<th>O'zgarish</th>"
    body, group = [], None
    span = len(statements) + 2 + (len(statements) > 1)
    for ratio in RATIOS[series.current.form.family]:
        values = [ratio.formula(s) for s in statements]
        if values[-1] is None:
            continue
        if ratio.group != group:
            group = ratio.group
            body.append(f'<tr class="group"><td colspan="{span}">{escape(group)}</td></tr>')
        cells = "".join(f"<td>{ratio_value(v, ratio.unit)}</td>" for v in values)
        if len(statements) > 1:
            before = ratio.formula(series.previous) if series.previous else None
            diff = None if before is None else values[-1] - before
            css = ""
            if diff and not is_flat(diff, ratio.unit) and ratio.higher_is_better is not None:
                css = "good" if (diff > 0) == ratio.higher_is_better else "bad"
            cells += f'<td class="{css}">{ratio_change(diff, ratio.unit)}</td>'
        status = ratio.status(values[-1])
        badge = "" if status is None else (
            f'<span style="color:{STATUS[status][2]}">{STATUS[status][0]}</span> {STATUS[status][1]}')
        body.append(f'<tr><td>{escape(ratio.label)}<div class="hint">{escape(ratio.hint)}</div></td>{cells}'
                    f'<td style="text-align:left">{badge}</td></tr>')
    return (f'<div class="table-scroll"><table class="ratios"><thead><tr><th>Koeffitsiyent</th>{head}'
            f'<th style="text-align:left">Baho</th></tr></thead><tbody>{"".join(body)}</tbody></table></div>')


def metrics_frame(series: Series) -> pd.DataFrame:
    """Asosiy satrlar o'zbekcha nomlari bilan, mln so'm."""
    current, previous = series.current, series.previous
    rows = []
    for line in current.form.lines:
        values = [s.get(line.key) for s in series.statements]
        if not any(values):
            continue
        ch = change(current, previous, line.key)
        rows.append({"Bo'lim": "Balans" if line.kind == "stock" else "Moliyaviy natija", "Ko'rsatkich": line.label,
                     **{s.period.label: _millions(metric(s, line.key)) for s in series.statements},
                     "O'zgarish": _millions(ch.diff), "O'zgarish, %": None if ch.pct is None else round(ch.pct * 100, 1)})
    return pd.DataFrame(rows)


def raw_frame(series: Series, attribute: str) -> pd.DataFrame:
    """Hisobotning barcha satrlari saytdagi asl nomlari bilan, mln so'm."""
    columns: dict[str, dict[str, float | None]] = {}
    order: dict[str, str] = {}
    for statement in reversed(series.statements):
        lines: list[RawLine] = getattr(statement, attribute)
        if not lines or statement.form.key != series.current.form.key:
            continue
        columns[statement.period.label] = {line.code: line.value for line in reversed(lines)}
        for line in lines:
            order.setdefault(line.code, line.title)
    data = {"Kod": list(order), "Satr": list(order.values())}
    for name in reversed(columns):
        data[name] = [_millions(columns[name].get(code)) for code in order]
    if series.current.form.id_field == "title_id":  # bank shaklida rasmiy satr kodi yo'q
        del data["Kod"]
    return pd.DataFrame(data)


def _millions(value: float | None) -> float | None:
    return None if value is None else round(value / 1000, 1)
