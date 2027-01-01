"""Bitta tashkilotning to'liq tahlili: Streamlit ilovasi, HTML sayt va Excel uchun umumiy."""
from __future__ import annotations

from .i18n import Translator, messages
from .market import Market, Position, position
from .narrative import build_narrative
from .service import Series
from .signals import build_signals


def find_positions(series: Series, market: Market | None, org_id: int, name: str, branch: str = "") -> dict[str, Position]:
    """Bozordagi o'rin: avval tarmoq ichida (AJ), keyin butun soha bo'yicha. Kalit: tarmoq kodi yoki "sector"."""
    if not market:
        return {}
    member = market.members.get(org_id)
    branch = (member.branch if member else "") or branch
    scopes = [branch, None] if branch and f"branch.{branch}" in messages() and market.sector == "jsc" else [None]
    found = {scope or "sector": position(market, series.current, series.previous, org_id, name, scope) for scope in scopes}
    return {scope: p for scope, p in found.items() if p and (p.standings or p.ratios)}


def scope_name(scope: str, t: Translator) -> str:
    return t("market.scope_all" if scope == "sector" else f"branch.{scope}")


class Analysis:
    """Hisoblangan raqamlar va tanlangan tildagi matnlar."""

    def __init__(self, series: Series, positions: dict[str, Position], market: Market | None, t: Translator):
        self.series, self.positions, self.market, self.t = series, positions, market, t
        self.main = next(iter(positions.values()), None)
        self.narrative = build_narrative(series, self.main, t)
        self.signals = build_signals(series, self.main, t)

    def signals_of(self, *severities: str) -> list:
        return [s for s in self.signals if s.severity in severities]
