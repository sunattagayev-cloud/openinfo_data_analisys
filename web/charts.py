"""HTML/SVG grafiklar. Ranglar CSS o'zgaruvchilarida, shuning uchun kun/tun almashganda qayta chizish kerak emas.

`data-tip` - sichqoncha yoki barmoq bilan ustiga borilganda chiqadigan izoh (web/app.js).
"""
from __future__ import annotations

from collections.abc import Sequence
from html import escape

from openinfo.analysis import metric
from openinfo.i18n import Translator, signed
from openinfo.market import Standing
from openinfo.service import Series
from ui import chart_data
from ui.blocks import oldest


def _n(value: float) -> str:
    return f"{value:.2f}".rstrip("0").rstrip(".")


def _period_class(series: Series, i: int) -> str:
    count = len(series.statements)
    return f"p{3 if i == count - 1 else 1 if count == 2 else i + 1}{oldest(series, i)}"


class _Scale:
    """Nol chizig'ini o'z ichiga olgan gorizontal shkala, foizda."""

    def __init__(self, values: Sequence[float]):
        self.low, high = min([0.0, *values]), max([0.0, *values])
        self.span = high - self.low or 1.0

    def at(self, value: float) -> float:
        return (value - self.low) / self.span * 100


def _bar(scale: _Scale, start: float, end: float, css: str, label: str, tip: str, extra: str = "") -> str:
    left, right = scale.at(min(start, end)), scale.at(max(start, end))
    css += " neg" if end < start else ""  # o'sish yo'nalishi: noldan yoki oldingi qadamdan chapga
    return (f'<div class="bar {css}" data-tip="{escape(tip)}"><i style="left:{_n(left)}%;width:{_n(right - left)}%"></i>'
            f'<b style="left:{_n(right)}%">{label}</b>{extra}</div>')


def _rows(rows: list[tuple[str, str]], css: str = "") -> str:
    """`--i` - qatorning navbati: grafik ochilganda qatorlar ketma-ket chiziladi."""
    return f'<div class="hb {css}">' + "".join(
        f'<div class="hb-row" style="--i:{i}"><div class="hb-name">{escape(name)}</div><div>{bars}</div></div>'
        for i, (name, bars) in enumerate(rows)) + "</div>"


def _legend(items: list[tuple[str, str]]) -> str:
    """(rang klassi, matn) juftliklari."""
    return '<ul class="legend">' + "".join(f'<li class="{css}"><i></i>{escape(text)}</li>' for css, text in items) + "</ul>"


def results(series: Series, t: Translator) -> str:
    """Asosiy natijalar davrlar kesimida."""
    keys, statements = chart_data.result_keys(series), series.statements
    scale = _Scale([metric(s, k) or 0.0 for k in keys for s in statements] or [0.0])
    rows = []
    for key in keys:
        bars = [_bar(scale, 0, v, _period_class(series, i), t.money(v, short=True), f"{t.period(s.period)}\n{t.metric(key)}: {t.money(v)}")
                for i, s in enumerate(statements) if (v := metric(s, key)) is not None]
        rows.append((t.metric(key), "".join(bars)))
    legend = _legend([(_period_class(series, i), t.period(s.period)) for i, s in enumerate(statements)]) if len(statements) > 1 else ""
    return legend + _rows(rows)


def bridge(series: Series, t: Translator) -> str | None:
    """O'tgan yil sof foydasidan joriy sof foydagacha: har bir omilning ta'siri."""
    rows = chart_data.bridge_rows(series.current, series.previous, t)
    if not rows:
        return None
    spans, level = [], 0.0
    for _, value, kind in rows:
        start = level if kind == "step" else 0.0
        level = start + value
        spans.append((start, level))
    scale, drawn = _Scale([x for span in spans for x in span]), []
    for i, ((name, value, kind), (start, end)) in enumerate(zip(rows, spans)):
        css = "total" if kind == "total" else "up" if value >= 0 else "down"
        label, tip = t.money(value, short=True), t.money(value)
        if kind == "step":
            label, tip = signed(label), signed(tip)
        link = f'<s style="left:{_n(scale.at(end))}%"></s>' if i < len(rows) - 1 else ""
        drawn.append((name, _bar(scale, start, end, css, label, f"{name}: {tip}", link)))
    return _rows(drawn, "bridge")


def composition(series: Series, side: str, t: Translator) -> str | None:
    statements, parts = chart_data.composition(series, side, t)
    if not parts:
        return None
    rows = []
    for i, s in enumerate(statements):
        cells = []
        for part in parts:
            share = part.shares[i]
            if share > 0:
                text = f"<em>{t.percent(share, 0)}</em>" if share >= 0.07 else ""
                tip = f"{part.label}\n{t.period(s.period)}: {t.money(part.amounts[i])} ({t.percent(share)})"
                cells.append(f'<span class="{_slot(part.slot)}" style="flex-grow:{_n(share * 100)}" data-tip="{escape(tip)}">{text}</span>')
        old = oldest(series, series.statements.index(s))
        rows.append(f'<div class="st-row{old}"><div class="st-name">{t.period(s.period)}</div><div class="st-bar">{"".join(cells)}</div></div>')
    return f'<div class="stack">{"".join(rows)}</div>' + _legend([(_slot(p.slot), f"{p.label} {t.percent(p.shares[-1])}") for p in parts])


def _slot(slot: int | None) -> str:
    return "cx" if slot is None else f"c{slot}"


def dynamics(series: Series, key: str, t: Translator) -> str:
    """Alohida choraklar natijasi; tanlangan davrning oxirgi choragi ajratib ko'rsatiladi."""
    points = chart_data.dynamics_points(series, key)
    scale, columns = _Scale([v for _, v in points]), []
    for i, (period, value) in enumerate(points):
        css = (" on" if period == series.current.period else "") + (" neg" if value < 0 else "")
        top, bottom = 100 - scale.at(max(value, 0)), 100 - scale.at(min(value, 0))
        label = f'<b style="top:{_n(top)}%">' if value >= 0 else f'<b class="under" style="top:{_n(bottom)}%">'
        columns.append(f'<div class="col{css}" style="--i:{i}" data-tip="{escape(t.quarter(period))}: {escape(t.money(value))}">'
                       f'<div><i style="top:{_n(top)}%;height:{_n(bottom - top)}%"></i>{label}{t.money(value, short=True)}</b></div>'
                       f'<span>{escape(t.quarter(period))}</span></div>')
    return f'<div class="scroll"><div class="cols">{"".join(columns)}</div></div>'


def balances(series: Series, t: Translator) -> str | None:
    """Asosiy qoldiqlarning choraklar bo'yicha o'zgarishi."""
    history, keys = chart_data.balance_history(series)
    if not history:
        return None
    ticks = chart_data.money_ticks(0.0, max(metric(s, k) or 0.0 for s in history for k in keys))
    top = max(ticks[-1], max(metric(s, k) or 0.0 for s in history for k in keys)) * 1.04 or 1.0
    step = 100 / (len(history) - 1)
    grid = "".join(f'<u style="bottom:{_n(v / top * 100)}%"><span>{chart_data.tick_label(v, t)}</span></u>' for v in ticks)
    lines = "".join(f'<path class="c{i}" d="{_path([metric(s, k) for s in history], step, top)}"/>' for i, k in enumerate(keys))
    dots = "".join(f'<i class="c{i}" style="--i:{j};left:{_n(j * step)}%;bottom:{_n(v / top * 100)}%"></i>'
                   for i, k in enumerate(keys) for j, s in enumerate(history) if (v := metric(s, k)) is not None and v >= 0)
    hits = []
    for j, s in enumerate(history):
        tip = "\n".join([t.quarter(s.period), *(f"{t.metric(k)}: {t.money(metric(s, k))}" for k in keys)])
        hits.append(f'<span class="hit" style="left:{_n((j - .5) * step)}%;width:{_n(step)}%" data-tip="{escape(tip)}"></span>')
    names = "".join(f'<span style="left:{_n(j * step)}%">{escape(t.quarter(s.period))}</span>' for j, s in enumerate(history))
    return (_legend([(f"c{i}", t.metric(k)) for i, k in enumerate(keys)])
            + f'<div class="scroll"><div class="lines"><div class="plot">{grid}<svg viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">'
              f'{lines}</svg>{dots}{"".join(hits)}</div><div class="axis">{names}</div></div></div>')


def profile(series: Series, t: Translator) -> str:
    """Sarlavha tasmasidagi chiziq: tashkilotning choraklar bo'yicha sof foydasi."""
    points = chart_data.dynamics_points(series, "net_profit")
    if not points:
        return ""
    scale, step, last = _Scale([v for _, v in points]), 100 / (len(points) - 1), len(points) - 1
    line, zero = "".join(f'{"L" if j else "M"}{_n(j * step)} {_n(100 - scale.at(v))}' for j, (_, v) in enumerate(points)), 100 - scale.at(0)
    dots = "".join(f'<i class="{"end" if j == last else ""}" style="--i:{j};left:{_n(j * step)}%;top:{_n(100 - scale.at(v))}%"></i>'
                   for j, (_, v) in enumerate(points))
    hits = "".join(f'<span class="hit" style="left:{_n((j - .5) * step)}%;width:{_n(step)}%" data-tip="{escape(t.quarter(p))}: {escape(t.money(v))}"></span>'
                   for j, (p, v) in enumerate(points))
    names = "".join(f'<span style="left:{_n(j * step)}%">{escape(t.quarter(p))}</span>' for j, (p, _) in enumerate(points))
    return (f'<div class="profile"><p>{escape(t("web.profile"))}</p><div class="plot"><u style="top:{_n(zero)}%"></u>'
            f'<svg viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true"><path class="area" d="{line}L100 {_n(zero)}L0 {_n(zero)}Z"/>'
            f'<path d="{line}"/></svg>{dots}<b style="top:{_n(100 - scale.at(points[-1][1]))}%">{t.money(points[-1][1], short=True)}</b>{hits}</div>'
            f'<div class="axis">{names}</div></div>')


def _path(values: list[float | None], step: float, top: float) -> str:
    commands, drawing = [], False
    for j, value in enumerate(values):
        if value is None:
            drawing = False
            continue
        commands.append(f'{"L" if drawing else "M"}{_n(j * step)} {_n(100 - value / top * 100)}')
        drawing = True
    return "".join(commands)


def leaders(standing: Standing, t: Translator) -> str:
    """Eng yirik tashkilotlar; tanlangani ajratib ko'rsatiladi."""
    rows = chart_data.leader_rows(standing)
    scale = _Scale([value for _, _, value, _ in rows])
    return _rows([(label, _bar(scale, 0, value, "own" if own else "peer", t.money(value, short=True), f"{name}: {t.money(value)}"))
                  for label, name, value, own in rows], "leaders")

