"""Matn, kartochka va jadval bloklari (HTML)."""
from __future__ import annotations

from html import escape

import pandas as pd

from openinfo.analysis import COST_KEYS, NEUTRAL_KEYS, RATIOS, change, dupont, layout, metric, ratio_of
from openinfo.i18n import Translator, is_flat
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
    meta = [t("head.inn", inn=inn) if inn else "", org.get("exchange_ticket_name") or "",
            t("head.director", name=director) if director != "-" else "", org.get("location") or ""]
    text = " · ".join(escape(str(m)) for m in meta if m and m != "-")
    return f'<p class="org-title">{escape(org.get("full_name_text") or name)}</p><p class="org-meta">{text}</p>'


def kpi_cards(series: Series, position: Position | None, t: Translator) -> str:
    current, previous = series.current, series.previous
    ranks = {s.key: s for s in position.standings} if position else {}
    cards = []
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
        cards.append(f'<div class="kpi"><div class="kpi-name">{escape(t.metric(key))}</div>'
                     f'<div class="kpi-value">{t.money(ch.current)}</div><div class="kpi-delta">{"<br>".join(lines)}</div></div>')
    roe = ratio_of(current, "roe")
    now, before = roe.formula(current), roe.formula(previous) if previous else None
    if now is not None:
        diff = None if before is None else now - before
        css = "" if diff is None else "good" if diff >= 0 else "bad"
        delta = t("kpi.no_base") if diff is None else (f'<span class="{css}">{"▲" if diff >= 0 else "▼"} {t.ratio_change(diff, "%")}</span><br>'
                                                      f'{t("kpi.before", before=t.percent(before))}')
        cards.append(f'<div class="kpi"><div class="kpi-name">{escape(t.ratio("roe"))}</div><div class="kpi-value">{t.percent(now)}</div>'
                     f'<div class="kpi-delta">{delta}</div></div>')
    return f'<div class="kpis">{"".join(cards)}</div>'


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


def _verdict(status: str | None, t: Translator) -> str:
    if status is None:
        return ""
    icon, css = VERDICTS[status]
    return f'<span class="{css}">{icon}</span> {t(f"verdict.{status}")}'


def ratio_table(series: Series, t: Translator) -> str:
    statements = series.statements
    compare = len(statements) > 1
    head = [(t("table.ratio"), ""), *((t.period(s.period), "") for s in statements), *([(t("table.change"), "")] if compare else []),
            (t("table.verdict"), "left")]
    body, group = [], None
    for ratio in RATIOS[series.current.form.family]:
        values = [ratio.formula(s) for s in statements]
        if values[-1] is None:
            continue
        if ratio.group != group:
            group = ratio.group
            body.append(f'<tr class="group"><td colspan="{len(head)}">{escape(t(f"group.{group}"))}</td></tr>')
        cells = "".join(f"<td>{t.ratio_value(v, ratio.unit)}</td>" for v in values)
        if compare:
            before = ratio.formula(series.previous) if series.previous else None
            diff = None if before is None else values[-1] - before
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
    found = [(s, dupont(s)) for s in series.statements]
    found = [(s, d) for s, d in found if d]
    if not found or found[-1][0] is not series.current:
        return None
    head = [(t("table.metric"), ""), *((t.period(s.period), "") for s, _ in found)]
    lines = [(t("dupont.margin"), lambda d: t.percent(d.margin)), (t("dupont.turnover"), lambda d: t.number(d.turnover, 2)),
             (t("dupont.leverage"), lambda d: t.number(d.leverage, 2)), (t.ratio("roe"), lambda d: t.percent(d.roe))]
    rows = [f'<tr><td>{escape(name[:1].upper() + name[1:])}</td>{"".join(f"<td>{show(d)}</td>" for _, d in found)}</tr>' for name, show in lines]
    return _table(head, rows)


# --- Batafsil jadvallar (Excel uchun ham): summalar ming so'mda ---------------------------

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
