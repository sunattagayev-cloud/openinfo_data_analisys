"""Tanlangan davrlar uchun hisobotlar qatorini yig'ish va tekshirish."""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field, replace
from statistics import median

from .catalog import ReportRef
from .config import ENDPOINTS
from .history import normalize_units, partial_balances
from .market import Market, member_flag
from .parser import Statement, parse_statement
from .periods import Period
from .repair import Fix

Fetch = Callable[[str, int], dict]
# Chala balansda ham kapital to'liq bo'ladi, qolgan qoldiqlar ishonchsiz.
CAPITAL_KEYS = {"charter_capital", "reserve_capital", "retained_earnings", "equity"}


@dataclass(frozen=True)
class Notice:
    """Foydalanuvchiga ogohlantirish: tarjima kaliti va unga qo'yiladigan qiymatlar (Period yoki summa)."""
    key: str
    values: dict


@dataclass
class Series:
    """Eskisidan yangisiga tartiblangan hisobotlar."""
    statements: list[Statement]
    notices: list[Notice] = field(default_factory=list)
    # Bozor bazasidagi barcha davrlar, tanlanganlari yangisi bilan almashtirilgan: choraklik dinamika uchun.
    history: list[Statement] = field(default_factory=list)

    @property
    def current(self) -> Statement:
        return self.statements[-1]

    @property
    def previous(self) -> Statement | None:
        """Roppa-rosa bir yil oldingi davr. Orada bo'shliq bo'lsa - None."""
        wanted = self.current.period.previous_year()
        return next((s for s in self.statements if s.period == wanted), None)


def load_statement(fetch: Fetch, ref: ReportRef) -> Statement:
    endpoint = ENDPOINTS[ref.endpoint]
    return parse_statement(fetch(ref.endpoint, ref.report_id), endpoint.form, endpoint.kind, ref.period,
                           source_url=f"{endpoint.url}{ref.report_id}/")


def build_series(fetch: Fetch, refs: list[ReportRef], kind: str, period: Period, count: int,
                 market: Market | None = None, org_id: int = 0) -> Series:
    """`period` va undan oldingi yillarning xuddi shu davrlari (jami `count` ta).

    O'tgan yil hisoboti saytda bo'lmasa, uning raqamlari keyingi yil hisobotidagi
    taqqoslama ustunlardan olinadi (AJ va sug'urta shakllarida bunday ustunlar bor).
    """
    by_period = {r.period: r for r in refs if r.kind == kind}
    if period not in by_period:
        raise KeyError(period)
    wanted = [period.previous_year(step) for step in range(count)]
    loaded = [load_statement(fetch, by_period[p]) for p in wanted if p in by_period]
    loaded = [s for s in loaded if not s.is_empty or s.period == period]
    known = {s.period for s in loaded}
    history = {s.period: s for s in (market.history(org_id) if market else [])}
    statements = {s.period: s for s in normalize_units(loaded, [s for p, s in history.items() if p not in known])}

    notices = _restated(statements)
    for missing in wanted:
        if missing in statements:
            continue
        later = missing.previous_year(-1)
        restored = statements[later].as_previous() if later in statements and not statements[later].is_comparative else None
        if restored:
            statements[missing] = restored
            notices.append(Notice("warn.restored_year", {"period": missing, "later": later}))
        else:
            notices.append(Notice("warn.missing_year", {"period": missing}))

    history.update((p, s) for p, s in statements.items() if not s.is_comparative or p not in history)
    for broken in partial_balances(list(history.values())) & set(statements):
        fixed, notice = _handle_partial(statements[broken], history, market, org_id)
        statements[broken] = history[broken] = fixed
        notices += [notice] if notice else []
    return Series([statements[p] for p in sorted(statements)], notices, [history[p] for p in sorted(history)])


def _restated(statements: dict[Period, Statement]) -> list[Notice]:
    """Sof foyda keyingi yil hisobotida boshqacha ko'rsatilgan bo'lsa."""
    found = []
    for period, statement in statements.items():
        later = statements.get(period.previous_year(-1))
        echo = later.as_previous() if later else None
        a, b = statement.get("net_profit"), echo.get("net_profit") if echo else None
        if a and b and abs(a - b) > 0.05 * max(abs(a), abs(b)):
            found.append(Notice("warn.restated", {"period": period, "a": a, "b": b}))
    return found


def _handle_partial(statement: Statement, history: dict[Period, Statement], market: Market | None,
                    org_id: int) -> tuple[Statement, Notice | None]:
    """Chala balans: bozor bazasida tiklangani bo'lsa o'sha, bo'lmasa qoldiqlar olib tashlanadi."""
    stock = {line.key for line in statement.form.lines if line.kind == "stock"}
    assets = statement.get("total_assets")
    # Chala balansdagi tuzatish va nomuvofiqliklar endi ahamiyatsiz.
    kept_fixes = [f for f in statement.fixes if f.section != "balance"]
    broken = [m for m in statement.broken if m.section != "balance"]
    member = market.members.get(org_id) if market else None
    if member and member_flag(market, org_id, statement.period) == "restored":
        source = member.statement(statement.period, market.form)
        metrics = {**statement.metrics, **{k: source.get(k) for k in stock if source.get(k) is not None}}
        fix = Fix("restored", "balance", old=assets, new=source.get("total_assets"))
        return replace(statement, metrics=metrics, fixes=[fix, *kept_fixes], broken=broken), None
    near = [s.get("total_assets") for p, s in history.items()
            if p != statement.period and abs((p.end - statement.period.end).days) < 200 and (s.get("total_assets") or 0) > assets]
    metrics = {k: v for k, v in statement.metrics.items() if k not in stock or k in CAPITAL_KEYS and v}
    return replace(statement, metrics=metrics, fixes=kept_fixes, broken=broken), Notice(
        "warn.partial", {"period": statement.period, "now": assets, "near": median(near) if near else assets})
