"""Tahlil natijasini Excel fayliga chiqarish."""
from __future__ import annotations

from io import BytesIO

import pandas as pd

from openinfo.analysis import RATIOS
from openinfo.narrative import Narrative
from openinfo.service import Series

from .blocks import metrics_frame, raw_frame


def to_excel(series: Series, narrative: Narrative, issues: list[str], organization: str) -> bytes:
    sections = [("Xulosa", [narrative.headline]), ("Daromad va foyda", narrative.profit),
                ("Balans", narrative.balance), ("Koeffitsiyentlar", narrative.ratios),
                ("Kuchli tomonlar", narrative.strengths), ("E'tibor talab qiladi", narrative.concerns),
                ("Ma'lumot sifati", issues)]
    summary = pd.DataFrame([(name, text) for name, texts in sections for text in texts], columns=["Bo'lim", organization])
    ratios = pd.DataFrame([
        {"Guruh": r.group, "Koeffitsiyent": r.label, "Birlik": {"x": "marta", "%": "%", "kun": "kun"}[r.unit],
         **{s.period.label: _scaled(r.formula(s), r.unit) for s in series.statements}, "Formula": r.hint}
        for r in RATIOS[series.current.form.family]])
    sheets = {"Xulosa": summary, "Ko'rsatkichlar, mln so'm": metrics_frame(series), "Koeffitsiyentlar": ratios,
              "Balans, mln so'm": raw_frame(series, "balance_lines"),
              "Moliyaviy natija, mln so'm": raw_frame(series, "income_lines")}
    buffer = BytesIO()
    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        for name, frame in sheets.items():
            frame.to_excel(writer, sheet_name=name, index=False)
            sheet = writer.sheets[name]
            sheet.freeze_panes = "A2"
            for column in sheet.columns:
                width = max(len(str(c.value)) if c.value is not None else 0 for c in column)
                sheet.column_dimensions[column[0].column_letter].width = min(max(width + 2, 10), 80)
                for cell in column[1:]:
                    if isinstance(cell.value, (int, float)):
                        cell.number_format = "#,##0.0"
    return buffer.getvalue()


def _scaled(value: float | None, unit: str) -> float | None:
    return None if value is None else round(value * 100 if unit == "%" else value, 2)
