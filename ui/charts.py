"""Plotly grafiklari."""
from __future__ import annotations

import plotly.graph_objects as go

from openinfo.analysis import label, layout, metric, profit_bridge, structure
from openinfo.formatting import money, number, percent, signed, unit_for
from openinfo.parser import Statement
from openinfo.service import Series

from . import theme


def _base(fig: go.Figure, height: int) -> go.Figure:
    fig.update_layout(
        height=height, margin=dict(l=8, r=16, t=8, b=8), paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family="Source Sans, Source Sans Pro, sans-serif", size=13, color=theme.INK), separators=", ",
        legend=dict(orientation="h", yanchor="bottom", y=1.02, x=0, title=None, traceorder="normal"),
        hoverlabel=dict(bgcolor="#ffffff", bordercolor=theme.GRID, font=dict(color=theme.INK, size=13)),
        bargap=0.32, bargroupgap=0.06,
    )
    fig.update_xaxes(gridcolor=theme.GRID, zerolinecolor="#b9bec5", linecolor=theme.GRID, automargin=True)
    fig.update_yaxes(gridcolor=theme.GRID, zerolinecolor="#b9bec5", linecolor=theme.GRID, automargin=True)
    return fig


def _wrap(text: str, width: int = 18) -> str:
    lines, line = [], ""
    for word in text.split():
        if line and len(line) + len(word) + 1 > width:
            lines.append(line)
            line = word
        else:
            line = f"{line} {word}".strip()
    return "<br>".join([*lines, line])


def results(series: Series) -> tuple[go.Figure, str]:
    """Asosiy natijalar davrlar kesimida. Ikkinchi qiymat - o'lchov birligi."""
    current = series.current
    keys = [k for k in layout(current).results if any(metric(s, k) is not None for s in series.statements)]
    divisor, unit = unit_for([metric(s, k) for s in series.statements for k in keys])
    names = [_wrap(label(current, k)) for k in keys]
    colors = theme.PERIOD_COLORS[len(series.statements)]
    digits = 2 if divisor == 1e9 else 1
    fig = go.Figure()
    for i, (statement, color) in enumerate(zip(series.statements, colors)):
        values = [metric(statement, k) for k in keys]
        last = i == len(series.statements) - 1
        fig.add_bar(
            name=statement.period.label, x=names, y=[None if v is None else v / divisor for v in values],
            marker=dict(color=color, cornerradius=4), customdata=[money(v) for v in values],
            text=[number(v / divisor, digits) if last and v is not None else "" for v in values],
            textposition="outside", cliponaxis=False,
            hovertemplate="%{customdata}<extra>" + statement.period.label + "</extra>",
        )
    _base(fig, 340)
    fig.update_layout(barmode="group", showlegend=len(series.statements) > 1)
    fig.update_yaxes(tickformat=",~r")
    fig.update_xaxes(showgrid=False)
    return fig, unit


def bridge(current: Statement, previous: Statement) -> tuple[go.Figure, str] | None:
    steps = profit_bridge(current, previous)
    if not steps:
        return None
    start, end = previous.get("net_profit"), current.get("net_profit")
    rows = [(f"Sof foyda, {previous.period.label}", start, "absolute"),
            *[(name, value, "relative") for name, value in steps],
            (f"Sof foyda, {current.period.label}", end, "total")]
    divisor, unit = unit_for([v for _, v, _ in rows])
    fig = go.Figure(go.Waterfall(
        orientation="h", y=[name for name, _, _ in rows], x=[v / divisor for _, v, _ in rows],
        measure=[m for _, _, m in rows],
        text=[number(v / divisor) if m != "relative" else signed(number(v / divisor)) for _, v, m in rows],
        textposition="outside", cliponaxis=False,
        customdata=[money(v) if m != "relative" else signed(money(v)) for _, v, m in rows],
        hovertemplate="%{y}: %{customdata}<extra></extra>",
        increasing=dict(marker=dict(color=theme.INCREASE)), decreasing=dict(marker=dict(color=theme.DECREASE)),
        totals=dict(marker=dict(color=theme.TOTAL)), connector=dict(line=dict(color="#b9bec5", width=1)),
    ))
    _base(fig, 70 + 38 * len(rows))
    fig.update_yaxes(autorange="reversed", showgrid=False)
    # Yorliqlar chetga chiqib ketmasligi uchun ikki tomondan joy qoldiramiz.
    level, low, high = 0.0, 0.0, 0.0
    for _, value, measure in rows:
        level = level + value if measure == "relative" else value
        low, high = min(low, level), max(high, level)
    pad = (high - low) * 0.2
    fig.update_xaxes(range=[(low - (pad if low < 0 else 0)) / divisor, (high + pad) / divisor], tickformat=",~r")
    fig.update_layout(showlegend=False)
    return fig, unit


def composition(series: Series, side: str) -> go.Figure | None:
    """Aktivlar yoki mablag' manbalari tarkibi, foizda."""
    rows = [(s, structure(s, side)) for s in series.statements]
    rows = [(s, parts) for s, parts in rows if parts]
    if not rows:
        return None
    fig = go.Figure()
    names = [name for name, _ in rows[-1][1]]
    for i, name in enumerate(names):
        fill, ink = theme.OTHER_COLOR if name == "Boshqa" else theme.CATEGORY_COLORS[i]
        amounts = [dict(parts).get(name, 0.0) for _, parts in rows]
        if not any(amounts):
            continue
        shares = [v / s.get("total_assets") for v, (s, _) in zip(amounts, rows)]
        fig.add_bar(
            name=name, orientation="h", y=[s.period.label for s, _ in rows], x=[share * 100 for share in shares],
            marker=dict(color=fill, line=dict(color=theme.SURFACE, width=2)),
            text=[percent(share, 0) if share >= 0.07 else "" for share in shares],
            textposition="inside", insidetextanchor="middle", textangle=0, textfont=dict(color=ink, size=13),
            customdata=[f"{money(v)} ({percent(share)})" for v, share in zip(amounts, shares)],
            hovertemplate=name + ": %{customdata}<extra>%{y}</extra>",
        )
    _base(fig, 118 + 46 * len(rows))
    # Afsona uchun joy qat'iy: yonma-yon turgan ikki grafik bir xil balandlikda chiqadi.
    fig.update_layout(barmode="stack", bargap=0.28, margin=dict(b=104), legend=dict(y=0, yanchor="top", maxheight=400))
    fig.update_xaxes(visible=False)
    fig.update_yaxes(showgrid=False, autorange="reversed")
    return fig
