"""Plotly grafiklari. Har bir summa o'ziga qulay birlikda yoziladi (trln, mlrd, mln)."""
from __future__ import annotations

import plotly.graph_objects as go

from openinfo.analysis import metric
from openinfo.i18n import Translator, signed
from openinfo.market import Standing
from openinfo.parser import Statement
from openinfo.service import Series

from . import chart_data
from .palette import Palette


class Charts:
    def __init__(self, t: Translator, palette: Palette, font_size: float = 13):
        self.t, self.p, self.size = t, palette, font_size

    # --- Umumiy ko'rinish ---

    def _base(self, fig: go.Figure, height: int) -> go.Figure:
        p = self.p
        fig.update_layout(
            height=height, margin=dict(l=8, r=16, t=8, b=8), paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
            font=dict(family="Source Sans, Source Sans Pro, sans-serif", size=self.size, color=p.ink), separators=self.t.separators,
            legend=dict(orientation="h", yanchor="bottom", y=1.02, x=0, title=None, traceorder="normal"),
            hoverlabel=dict(bgcolor=p.card, bordercolor=p.line, font=dict(color=p.ink, size=self.size)),
            bargap=0.32, bargroupgap=0.06,
        )
        fig.update_xaxes(gridcolor=p.grid, zerolinecolor=p.line, linecolor=p.grid, automargin=True)
        fig.update_yaxes(gridcolor=p.grid, zerolinecolor=p.line, linecolor=p.grid, automargin=True)
        return fig

    def _money_axis(self, low: float, high: float) -> dict:
        """O'qdagi belgilar ham trln/mlrd/mln ko'rinishida."""
        ticks = chart_data.money_ticks(low, high)
        return dict(tickmode="array", tickvals=ticks, ticktext=[chart_data.tick_label(v, self.t) for v in ticks])

    # --- Natija ---

    def results(self, series: Series) -> go.Figure:
        """Asosiy natijalar davrlar kesimida."""
        t, statements = self.t, series.statements
        keys = chart_data.result_keys(series)
        names = [_wrap(t.metric(k)) for k in keys]
        fig, everything = go.Figure(), [0.0]
        for i, (statement, color) in enumerate(zip(statements, self.p.period_colors(len(statements)))):
            values = [metric(statement, k) for k in keys]
            everything += [v for v in values if v is not None]
            last = i == len(statements) - 1
            fig.add_bar(name=t.period(statement.period), orientation="h", y=names, x=values, marker=dict(color=color, cornerradius=4),
                        customdata=[t.money(v) for v in values],
                        text=[t.money(v, short=True) if last and v is not None else "" for v in values],
                        textposition="outside", cliponaxis=False, constraintext="none",
                        hovertemplate="%{customdata}<extra>" + t.period(statement.period) + "</extra>")
        self._base(fig, round(70 + len(keys) * (20 * len(statements) + 18)))
        low, high = min(everything), max(everything)
        pad = (high - low) * 0.32
        fig.update_layout(barmode="group", bargap=0.28, showlegend=len(statements) > 1)
        fig.update_xaxes(range=[low - (pad if low < 0 else 0), high + pad], **self._money_axis(low, high))
        fig.update_yaxes(autorange="reversed", showgrid=False)
        return fig

    def bridge(self, current: Statement, previous: Statement) -> go.Figure | None:
        """O'tgan yil sof foydasidan joriy sof foydagacha: har bir omilning ta'siri."""
        t, p = self.t, self.p
        rows = chart_data.bridge_rows(current, previous, t)
        if not rows:
            return None
        rows = [(name, value, "relative" if kind == "step" else "total" if i else "absolute") for i, (name, value, kind) in enumerate(rows)]
        fig = go.Figure(go.Waterfall(
            orientation="h", y=[name for name, _, _ in rows], x=[v for _, v, _ in rows], measure=[m for _, _, m in rows],
            text=[t.money(v, short=True) if m != "relative" else signed(t.money(v, short=True)) for _, v, m in rows],
            textposition="outside", cliponaxis=False,
            customdata=[t.money(v) if m != "relative" else signed(t.money(v)) for _, v, m in rows],
            hovertemplate="%{y}: %{customdata}<extra></extra>",
            increasing=dict(marker=dict(color=p.increase)), decreasing=dict(marker=dict(color=p.decrease)),
            totals=dict(marker=dict(color=p.total)), connector=dict(line=dict(color=p.line, width=1)),
        ))
        self._base(fig, 70 + 38 * len(rows))
        fig.update_yaxes(autorange="reversed", showgrid=False)
        # Yorliqlar chetga chiqib ketmasligi uchun ikki tomondan joy qoldiramiz.
        level, low, high, ends = 0.0, 0.0, 0.0, []
        for _, value, measure in rows:
            level = level + value if measure == "relative" else value
            low, high = min(low, level), max(high, level)
            ends += [level] if value < 0 else []  # kamayish yorlig'i ustunning chap tomonida
        pad = (high - low) * 0.22
        left = min([low, *(end - pad * 0.8 for end in ends)])
        fig.update_xaxes(range=[left, high + pad], **self._money_axis(low, high))
        fig.update_layout(showlegend=False)
        return fig

    def dynamics(self, series: Series, key: str) -> go.Figure | None:
        """Alohida choraklar natijasi; tanlangan davr oxirgi choragi ajratib ko'rsatiladi."""
        t = self.t
        points = chart_data.dynamics_points(series, key)
        if not points:
            return None
        values = [v for _, v in points]
        fig = go.Figure(go.Bar(
            x=[t.quarter(p) for p, _ in points], y=values, text=[t.money(v, short=True) for v in values], textposition="outside",
            cliponaxis=False, constraintext="none", textfont=dict(size=self.size - 1), customdata=[t.money(v) for v in values],
            hovertemplate="%{x}: %{customdata}<extra></extra>",
            marker=dict(cornerradius=4, color=[self.p.accent if p == series.current.period else self.p.quiet for p, _ in points])))
        self._base(fig, 300)
        low, high = min(0.0, *values), max(0.0, *values)
        pad = (high - low) * 0.12
        fig.update_yaxes(range=[low - (pad if low < 0 else 0), high + pad], **self._money_axis(low, high))
        fig.update_xaxes(showgrid=False, type="category")
        fig.update_layout(showlegend=False)
        return fig

    # --- Balans ---

    def balances(self, series: Series) -> go.Figure | None:
        """Asosiy qoldiqlarning choraklar bo'yicha o'zgarishi."""
        t = self.t
        history, keys = chart_data.balance_history(series)
        if not history:
            return None
        fig, top = go.Figure(), 0.0
        for i, key in enumerate(keys):
            values = [metric(s, key) for s in history]
            top = max(top, *(v or 0.0 for v in values))
            color = self.p.categories[i][0]
            fig.add_scatter(x=[t.quarter(s.period) for s in history], y=values, name=t.metric(key), mode="lines+markers",
                            line=dict(color=color, width=2), marker=dict(size=8, color=color, line=dict(color=self.p.card, width=2)),
                            customdata=[t.money(v) for v in values], hovertemplate="%{customdata}<extra>" + t.metric(key) + "</extra>")
        self._base(fig, 330)
        fig.update_layout(hovermode="x unified")
        fig.update_yaxes(rangemode="tozero", **self._money_axis(0.0, top))
        fig.update_xaxes(showgrid=False, type="category")
        return fig

    def composition(self, series: Series, side: str) -> go.Figure | None:
        """Tarkib foizda: aktivlar, mablag' manbalari, daromadlar yoki xarajatlar."""
        t = self.t
        statements, parts = chart_data.composition(series, side, t)
        if not parts:
            return None
        fig = go.Figure()
        for part in parts:
            fill, ink = self.p.other if part.slot is None else self.p.categories[part.slot]
            fig.add_bar(name=part.label, orientation="h", y=[t.period(s.period) for s in statements], x=[share * 100 for share in part.shares],
                        marker=dict(color=fill, line=dict(color=self.p.card, width=2)),
                        text=[t.percent(share, 0) if share >= 0.07 else "" for share in part.shares],
                        textposition="inside", insidetextanchor="middle", textangle=0, textfont=dict(color=ink, size=self.size),
                        customdata=[f"{t.money(v)} ({t.percent(share)})" for v, share in zip(part.amounts, part.shares)],
                        hovertemplate=part.label + ": %{customdata}<extra>%{y}</extra>")
        # Afsona uchun joy qat'iy: yonma-yon turgan ikki grafik bir xil balandlikda chiqadi.
        room = round(9.5 * self.size)
        self._base(fig, 14 + room + 46 * len(statements))
        fig.update_layout(barmode="stack", bargap=0.28, margin=dict(b=room), legend=dict(y=0, yanchor="top", maxheight=400))
        fig.update_xaxes(visible=False)
        fig.update_yaxes(showgrid=False, autorange="reversed")
        return fig

    # --- Bozor ---

    def leaders(self, standing: Standing) -> go.Figure:
        """Eng yirik tashkilotlar; tanlangani ajratib ko'rsatiladi (birinchi o'ntalikda bo'lmasa, oxirida turadi)."""
        t = self.t
        rows = chart_data.leader_rows(standing)
        names = [label for label, *_ in rows]
        values = [v for _, _, v, _ in rows]
        fig = go.Figure(go.Bar(
            orientation="h", y=names, x=values, text=[t.money(v, short=True) for v in values], textposition="outside", cliponaxis=False,
            customdata=[f"{name}: {t.money(v)}" for _, name, v, _ in rows], hovertemplate="%{customdata}<extra></extra>",
            marker=dict(cornerradius=4, color=[self.p.accent if own else self.p.quiet for *_, own in rows])))
        self._base(fig, 40 + 34 * len(rows))
        low, high = min(0.0, *values), max(0.0, *values)
        pad = (high - low) * 0.26
        fig.update_xaxes(range=[low - (pad if low < 0 else 0), high + pad], visible=False)
        fig.update_yaxes(autorange="reversed", showgrid=False)
        fig.update_layout(showlegend=False, bargap=0.3)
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
