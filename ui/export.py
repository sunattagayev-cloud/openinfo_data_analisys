"""Tahlil natijasini Excel fayliga chiqarish."""
from __future__ import annotations

from io import BytesIO

import pandas as pd

from openinfo.analysis import RATIOS, change, ratio_of
from openinfo.i18n import Translator
from openinfo.market import Position
from openinfo.narrative import Narrative
from openinfo.service import Series
from openinfo.signals import Signal

from .frames import lines_frame, metrics_frame


def to_excel(series: Series, narrative: Narrative, signals: list[Signal], position: Position | None, organization: str,
             t: Translator) -> bytes:
    quality = [*narrative.warnings, *(f"{t.period(p)}. {text}" for p, texts in narrative.corrections.items() for text in texts),
               *narrative.mismatches]
    sections = [(t("sec.summary"), [narrative.headline]), (t("sec.signals"), [f"{t(f'severity.{s.severity}')}: {s.text}" for s in signals]),
                (t("tab.results"), narrative.results), (t("tab.balance"), narrative.balance), (t("tab.market"), narrative.market),
                (t("tab.ratios"), narrative.ratios), (t("sec.quality"), quality)]
    summary = pd.DataFrame([(name, text) for name, texts in sections for text in texts], columns=[t("table.section"), organization])
    unit = t("table.mln")
    sheets = {t("sec.summary"): summary, f"{t('sec.metrics')}, {unit}": _millions(metrics_frame(series, t), t),
              t("tab.ratios"): _ratios(series, t)}
    if position and position.standings:
        sheets[t("tab.market")] = _market(series, position, t)
    for section in ("balance", "income"):
        frame = lines_frame(series, section, t)
        if len(frame):
            sheets[f"{t(f'table.{section}')}, {unit}"] = _millions(frame, t)
    buffer = BytesIO()
    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        for name, frame in sheets.items():
            frame.to_excel(writer, sheet_name=name[:31], index=False)
            _format(writer.sheets[name[:31]], 2 if name in (t("tab.ratios"), t("tab.market")) else 1)
    return buffer.getvalue()


def _format(sheet, digits: int) -> None:
    sheet.freeze_panes = "A2"
    for column in sheet.columns:
        width = max(len(str(c.value)) if c.value is not None else 0 for c in column)
        sheet.column_dimensions[column[0].column_letter].width = min(max(width + 2, 10), 90)
        for cell in column[1:]:
            if isinstance(cell.value, (int, float)):
                cell.number_format = "#,##0." + "0" * digits


def _millions(frame: pd.DataFrame, t: Translator) -> pd.DataFrame:
    frame = frame.copy()
    for column in frame.select_dtypes("number"):
        frame[column] = (frame[column] * 100).round(1) if column == t("table.change_pct") else (frame[column] / 1000).round(1)
    return frame


def _ratios(series: Series, t: Translator) -> pd.DataFrame:
    return pd.DataFrame([
        {t("table.group"): t(f"group.{r.group}"), t("table.ratio"): t.ratio(r.key), t("table.unit"): _unit(r.unit, t),
         **{t.period(s.period): _scaled(r.formula(s), r.unit) for s in series.statements}, t("table.formula"): t(f"hint.{r.key}")}
        for r in RATIOS[series.current.form.family]])


def _market(series: Series, position: Position, t: Translator) -> pd.DataFrame:
    rows = []
    for s in position.standings:
        own = change(series.current, series.previous, s.key).pct
        rows.append({t("market.metric"): t.metric(s.key), t("table.unit"): t("table.mln"), t("market.value"): round(s.value / 1000, 1),
                     t("market.rank"): t("market.of", rank=s.rank, count=s.count), f"{t('market.share')}, %": _scaled(s.share, "%"),
                     f"{t('market.growth')}, %": _scaled(own, "%"), f"{t('market.market_growth')}, %": _scaled(s.market_growth, "%")})
    for r in position.ratios:
        unit = ratio_of(series.current, r.key).unit
        rows.append({t("market.metric"): t.ratio(r.key), t("table.unit"): _unit(unit, t), t("market.value"): _scaled(r.value, unit),
                     t("market.median"): _scaled(r.median, unit), t("market.rank"): t("market.of", rank=r.rank, count=r.count)})
    return pd.DataFrame(rows)


def _unit(unit: str, t: Translator) -> str:
    return unit if unit == "%" else t(f"unit.{unit}")


def _scaled(value: float | None, unit: str) -> float | None:
    return None if value is None else round(value * 100 if unit == "%" else value, 2)
