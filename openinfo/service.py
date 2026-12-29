"""Tanlangan davrlar uchun hisobotlar qatorini yig'ish."""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field

from .catalog import ReportRef
from .config import ENDPOINTS
from .parser import Statement, parse_statement
from .periods import Period


@dataclass
class Series:
    """Eskisidan yangisiga tartiblangan hisobotlar."""
    statements: list[Statement]
    missing: list[Period] = field(default_factory=list)

    @property
    def current(self) -> Statement:
        return self.statements[-1]

    @property
    def previous(self) -> Statement | None:
        """Roppa-rosa bir yil oldingi davr. Orada bo'shliq bo'lsa - None."""
        wanted = self.current.period.previous_year()
        return next((s for s in self.statements if s.period == wanted), None)

    @property
    def remarks(self) -> list[str]:
        """Saytda yo'q hisobotlar haqida izoh."""
        restored = [f"{s.period.label} hisoboti saytda topilmadi, raqamlar {s.period.previous_year(-1).label} "
                    "hisobotidagi taqqoslama ustunlardan olindi." for s in self.statements if s.is_comparative]
        return [*restored, *(f"{p.label} hisoboti saytda topilmadi." for p in self.missing)]


Fetch = Callable[[str, int], dict]


def load_statement(fetch: Fetch, ref: ReportRef) -> Statement:
    endpoint = ENDPOINTS[ref.endpoint]
    statement = parse_statement(fetch(ref.endpoint, ref.report_id), endpoint.form, endpoint.kind,
                                source_url=f"{endpoint.url}{ref.report_id}/")
    statement.period = ref.period
    return statement


def build_series(fetch: Fetch, refs: list[ReportRef], kind: str, period: Period, count: int) -> Series:
    """`period` va undan oldingi yillarning xuddi shu davrlari (jami `count` ta).

    O'tgan yil hisoboti saytda bo'lmasa, uning raqamlari keyingi yil hisobotidagi
    taqqoslama ustunlardan olinadi (AJ va sug'urta shakllarida bunday ustunlar bor).
    """
    by_period = {r.period: r for r in refs if r.kind == kind}
    if period not in by_period:
        raise KeyError(period)

    collected: list[Statement] = []
    missing: list[Period] = []
    for step in range(count):
        wanted = period.previous_year(step)
        ref = by_period.get(wanted)
        if ref is not None:
            collected.append(load_statement(fetch, ref))
            continue
        later = collected[-1] if collected and collected[-1].period == wanted.previous_year(-1) else None
        restored = later.as_previous() if later and not later.is_comparative else None
        if restored is not None:
            collected.append(restored)
        else:
            missing.append(wanted)
    return Series(sorted(collected, key=lambda s: s.period), sorted(missing))
