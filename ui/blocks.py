"""Matn, kartochka va jadval bloklari (HTML)."""
from __future__ import annotations

from html import escape

from openinfo.analysis import COST_KEYS, NEUTRAL_KEYS, RATIOS, change, dupont, layout, metric, ratio_of
from openinfo.catalog import ticker_name
from openinfo.i18n import DASH, Translator, is_flat, ratio_diff, signed
from openinfo.market import Position
from openinfo.parser import Statement
from openinfo.service import Series
from openinfo.signals import Signal

ICONS = {"good": "●", "warn": "▲", "bad": "■", "info": "○"}
VERDICTS = {"good": ("●", "good"), "watch": ("▲", "warn"), "risk": ("■", "bad")}


def organization_header(statement: Statement, name: str, inn: str, t: Translator) -> str:
    org = statement.organization
    detail = org.get("detailinfo") or {}
    director = (detail.get("director_name") or "-").strip()
    inn = str(org.get("inn") or inn or "")
    meta = [t("head.inn", inn=inn) if inn else "", ticker_name(org.get("exchange_ticket_name")),
            t("head.director", name=director) if director != "-" else "", org.get("location") or ""]
    text = " · ".join(escape(str(m)) for m in meta if m and m != "-")
    return f'<p class="org-title">{escape(org.get("full_name_text") or name)}</p><p class="org-meta">{text}</p>'


def _versus(now: float, before: float | None) -> tuple[str, str]:
    """Joriy va o'tgan qiymat uzunliklari (CSS) hamda ularning nisbati: HTML sayt shulardan chiziqcha va sanoqni chizadi."""
    top = max(abs(now), abs(before or 0.0)) or 1.0
    lengths = f"--now:{abs(now) / top * 100:.0f}%;--was:{abs(before or 0.0) / top * 100:.0f}%"
    return lengths, f"{before / now:.3f}" if before and now else "0"


def kpi_cards(series: Series, position: Position | None, t: Translator) -> str:
    current, previous = series.current, series.previous
    ranks = {s.key: s for s in position.standings} if position else {}
    cards = []

    def versus(before: str, now: str) -> str:
        return "\n".join(f"{t.period(s.period)}: {text}" for s, text in ((previous, before), (current, now)) if s)

    for key in layout(current).kpis:
        ch = change(current, previous, key)
        if ch.current is None or not ch.current and not ch.previous:
            continue
        before = t("kpi.before", before=t.money(ch.previous))
        if ch.previous is None:
            lines = [t("kpi.no_base")]
        elif ch.current < 0 <= ch.previous:
            lines = [f'<span class="bad">▼ {t("kpi.turned_negative")}</span>', before]
        elif ch.previous < 0 <= ch.current:
            lines = [f'<span class="good">▲ {t("kpi.turned_positive")}</span>', before]
        elif ch.pct is None:
            lines = [before]
        else:
            rising = ch.pct >= 0
            css = "" if key in NEUTRAL_KEYS else "good" if rising != (key in COST_KEYS) else "bad"
            lines = [f'<span class="{css}">{"▲" if rising else "▼"} {t.change(ch.pct)}</span>', before]
        if key in ranks:
            lines.append(t("kpi.rank", rank=ranks[key].rank, count=ranks[key].count))
        cards.append(_kpi(t.metric(key), t.money(ch.current), ch.current, ch.previous, "<br>".join(lines), versus(t.money(ch.previous), t.money(ch.current))))
    roe = ratio_of(current, "roe")
    now, before = roe.formula(current), roe.formula(previous) if previous else None
    if now is not None:
        diff = ratio_diff(now, before, "%")
        css = "" if not diff else "good" if diff > 0 else "bad"
        delta = t("kpi.no_base") if diff is None else (f'<span class="{css}">{"▲" if diff >= 0 else "▼"} {t.ratio_change(diff, "%")}</span><br>'
                                                      f'{t("kpi.before", before=t.ratio_value(before, "%"))}')
        cards.append(_kpi(t.ratio("roe"), t.ratio_value(now, "%"), now, before, delta, versus(t.ratio_value(before, "%"), t.ratio_value(now, "%"))))
    return f'<div class="kpis">{"".join(cards)}</div>'


def _kpi(name: str, text: str, now: float, before: float | None, delta: str, tip: str) -> str:
    lengths, was = _versus(now, before)
    return (f'<div class="kpi" style="{lengths}" data-tip="{escape(tip)}"><div class="kpi-name">{escape(name)}</div>'
            f'<div class="kpi-value" data-was="{was}">{text}</div><div class="kpi-delta">{delta}</div></div>')


def facts(texts: list[str]) -> str:
    return '<ul class="facts">' + "".join(f"<li>{escape(text)}</li>" for text in texts) + "</ul>"


def signal_list(signals: list[Signal], empty: str, t: Translator, visible: int = 6) -> str:
    if not signals:
        return f'<p class="org-meta">{escape(empty)}</p>'

    def item(s: Signal) -> str:
        topic = t(f"topic.{s.topic}") if t.has(f"topic.{s.topic}") else t(f"group.{s.topic}")
        return (f'<li><span class="{s.severity}" aria-hidden="true">{ICONS[s.severity]}</span><span>{escape(s.text)}<br>'
                f'<small><b class="{s.severity}">{t(f"severity.{s.severity}")}</b> · {escape(topic)}</small></span></li>')

    html = f'<ul class="signals">{"".join(map(item, signals[:visible]))}</ul>'
    if len(signals) > visible:
        html += (f'<details class="more"><summary>{t("sec.more", count=len(signals) - visible)}</summary>'
                 f'<ul class="signals">{"".join(map(item, signals[visible:]))}</ul></details>')
    return html


def corrections(by_period: dict, t: Translator) -> str:
    return "".join(f'<p class="fix-period">{escape(t.period(period))}</p>{facts(texts)}' for period, texts in by_period.items())


def _table(head: list[tuple[str, str]], rows: list[str]) -> str:
    cells = "".join(f'<th class="{css}">{escape(text)}</th>' for text, css in head)
    return f'<div class="table-scroll"><table class="grid-table"><thead><tr>{cells}</tr></thead><tbody>{"".join(rows)}</tbody></table></div>'


def oldest(series: Series, i: int) -> str:
    """Uch davrdan eng eskisining klassi: HTML variantda "2 yil" tanlansa, shu ustun va chiziqlar yashiriladi."""
    return " y3" if len(series.statements) == 3 and i == 0 else ""


def _period_heads(series: Series, t: Translator) -> list[tuple[str, str]]:
    return [(t.period(s.period), oldest(series, i).strip()) for i, s in enumerate(series.statements)]


def _period_cells(series: Series, texts: list[str]) -> str:
    return "".join(f'<td class="{oldest(series, i).strip()}">{text}</td>' if oldest(series, i) else f"<td>{text}</td>" for i, text in enumerate(texts))


def _verdict(status: str | None, t: Translator) -> str:
    if status is None:
        return ""
    icon, css = VERDICTS[status]
    return f'<span class="{css}">{icon}</span> {t(f"verdict.{status}")}'


def ratio_table(series: Series, t: Translator) -> str:
    statements = series.statements
    compare = len(statements) > 1
    head = [(t("table.ratio"), ""), *_period_heads(series, t), *([(t("table.change"), "")] if compare else []),
            (t("table.verdict"), "left")]
    body, group = [], None
    for ratio in RATIOS[series.current.form.family]:
        values = [ratio.formula(s) for s in statements]
        if values[-1] is None:
            continue
        if ratio.group != group:
            group = ratio.group
            body.append(f'<tr class="group"><td colspan="{len(head)}">{escape(t(f"group.{group}"))}</td></tr>')
        cells = _period_cells(series, [t.ratio_value(v, ratio.unit) for v in values])
        if compare:
            before = ratio.formula(series.previous) if series.previous else None
            diff = ratio_diff(values[-1], before, ratio.unit)
            css = ""
            if diff and not is_flat(diff, ratio.unit) and ratio.higher_is_better is not None:
                css = "good" if (diff > 0) == ratio.higher_is_better else "bad"
            cells += f'<td class="{css}">{t.ratio_change(diff, ratio.unit)}</td>'
        body.append(f'<tr><td>{escape(t.ratio(ratio.key))}<div class="hint">{escape(t(f"hint.{ratio.key}"))}</div></td>{cells}'
                    f'<td class="left">{_verdict(ratio.status(values[-1]), t)}</td></tr>')
    return _table(head, body)


def rank_table(series: Series, position: Position, t: Translator) -> str:
    head = [(t("market.metric"), "")] + [(t(f"market.{k}"), "") for k in ("value", "rank", "share", "growth", "market_growth")]
    rows = []
    for s in position.standings:
        own = change(series.current, series.previous, s.key).pct
        moved = (s.previous_rank or s.rank) - s.rank
        arrow = "" if not moved else f' <span class="{"good" if moved > 0 else "bad"}">{"▲" if moved > 0 else "▼"}{abs(moved)}</span>'
        rows.append(f'<tr><td>{escape(t.metric(s.key))}</td><td>{t.money(s.value)}</td>'
                    f'<td>{t("market.of", rank=s.rank, count=s.count)}{arrow}</td><td>{t.share(s.share)}</td>'
                    f'<td>{t.change(own)}</td><td>{t.change(s.market_growth)}</td></tr>')
    return _table(head, rows)


def peer_table(series: Series, position: Position, t: Translator) -> str:
    head = [(t("market.metric"), ""), *((t(f"market.{k}"), "") for k in ("value", "median", "rank")), (t("market.better"), "left")]
    rows = []
    for r in position.ratios:
        unit = ratio_of(series.current, r.key).unit
        meter = "" if r.better_than is None else (
            f'<span class="meter"><i style="width:{r.better_than * 100:.0f}%"></i></span>{t.percent(r.better_than, 0)}')
        rows.append(f'<tr><td>{escape(t.ratio(r.key))}</td><td>{t.ratio_value(r.value, unit)}</td><td>{t.ratio_value(r.median, unit)}</td>'
                    f'<td>{t("market.of", rank=r.rank, count=r.count)}</td><td class="left">{meter}</td></tr>')
    return _table(head, rows)


def dupont_table(series: Series, t: Translator) -> str | None:
    found = [dupont(s) for s in series.statements]
    if not found[-1]:
        return None
    head = [(t("table.metric"), ""), *_period_heads(series, t)]
    lines = [(t("dupont.margin"), lambda d: t.ratio_value(d.margin, "%")), (t("dupont.turnover"), lambda d: t.ratio_value(d.turnover, "x")),
             (t("dupont.leverage"), lambda d: t.ratio_value(d.leverage, "x")), (t.ratio("roe"), lambda d: t.ratio_value(d.roe, "%"))]
    rows = [f'<tr><td>{escape(name[:1].upper() + name[1:])}</td>{_period_cells(series, [show(d) if d else DASH for d in found])}</tr>'
            for name, show in lines]
    return _table(head, rows)


def metrics_table(series: Series, t: Translator) -> str:
    """Barcha asosiy ko'rsatkichlar davrlar kesimida."""
    head = [(t("table.metric"), ""), *_period_heads(series, t), (t("table.change"), ""), ("%", "")]
    rows, section = [], None
    for line in series.current.form.lines:
        values = [metric(s, line.key) for s in series.statements]
        if not any(values):
            continue
        name = "table.balance" if line.kind == "stock" else "table.income"
        if name != section:
            section = name
            rows.append(f'<tr class="group"><td colspan="{len(head)}">{escape(t(name))}</td></tr>')
        ch = change(series.current, series.previous, line.key)
        rows.append(f'<tr><td>{escape(t.metric(line.key))}</td>{_period_cells(series, [t.money(v) if v else DASH for v in values])}'
                    f'<td>{signed(t.money(ch.diff)) if ch.diff else DASH}</td><td>{t.change(ch.pct)}</td></tr>')
    return _table(head, rows)
