"""Tashkilotlar ro'yxati va tanlangan tashkilotning hisobotlarini topish."""
from __future__ import annotations

import re
from dataclasses import dataclass

from . import status
from .client import OpenInfoClient
from .config import ENDPOINTS, SECTORS
from .periods import Period, detect_period

_MICROFINANCE_NAME = re.compile(r"mikromoliya|микромолия|микрофинанс|mikrokredit tashkilot|микрокредит ташкилот|\bMMT\b|\bММТ\b", re.I)

# Bank maqomini olgan mikromoliya tashkiloti (masalan, "TAYANCH MIKROMOLIYA BANKI") - bank.
_MICROFINANCE_BANK = re.compile(r"(mikromoliya|микромолия)\s+(bank|банк)|микрофинансов\w*\s+банк", re.I)


@dataclass(frozen=True)
class Organization:
    id: int
    inn: str
    name: str
    short_name: str
    ticker: str = ""
    branch: str = ""  # OKONX bo'yicha ikki xonali tarmoq kodi

    @property
    def label(self) -> str:
        parts = [self.short_name or self.name]
        if self.ticker:
            parts.append(self.ticker)
        if self.inn:
            parts.append(self.inn)
        return " · ".join(parts)


@dataclass(frozen=True)
class ReportRef:
    endpoint: str
    report_id: int
    kind: str
    period: Period
    pub_date: str


def branch_code(okonh) -> str:
    text = str(okonh or "").strip()
    return text.zfill(5)[:2] if text.isdigit() and len(text) >= 4 else ""


def is_microfinance(name: str) -> bool:
    return bool(_MICROFINANCE_NAME.search(name or "")) and not _MICROFINANCE_BANK.search(name or "")


def in_sector(sector_key: str, form: str, name: str) -> bool:
    """Hisobot shu sohaga tegishlimi. Bank bo'limida mikromoliya tashkilotlari ham bor, bankka aylanganining
    eski hisobotlari esa mikromoliya bo'limida qolishi mumkin: ikkalasini nomi ajratadi."""
    if form == "bank":
        return is_microfinance(name) == (sector_key == "microfinance")
    return form != "microfinance" or not _MICROFINANCE_BANK.search(name or "")


def load_directory(client: OpenInfoClient, sector_key: str) -> list[Organization]:
    """Soha bo'yicha yaqinda hisobot topshirgan tashkilotlar. Faoliyati tugatilganlar kirmaydi (status.py)."""
    rows: list[dict] = []
    latest: dict[int, Period] = {}
    for endpoint_key, pages in SECTORS[sector_key].directory:
        found = _only_sector(client.list_reports(ENDPOINTS[endpoint_key], max_pages=pages), sector_key, endpoint_key)
        rows.extend(found)
        for row in found:
            period, org_id = detect_period(row, ENDPOINTS[endpoint_key].kind), row.get("organization")
            if period and not status.is_closed(row.get("organization_inn")):
                latest[org_id] = max(period, latest.get(org_id, period))
    silent = status.silent(sector_key, latest)
    return [org for org in _organizations(rows) if org.id not in silent]


def search_organizations(client: OpenInfoClient, sector_key: str, text: str) -> list[Organization]:
    """Nom, STIR yoki birja tikeri bo'yicha to'g'ridan-to'g'ri openinfo.uz'dan qidirish."""
    text = text.strip()
    if len(text) < 2:
        return []
    rows: list[dict] = []
    for endpoint_key in SECTORS[sector_key].sources:
        found = client.list_reports(ENDPOINTS[endpoint_key], search=text)
        rows.extend(_only_sector(found, sector_key, endpoint_key))
    return _organizations(rows)


def find_reports(client: OpenInfoClient, sector_key: str, org: Organization) -> list[ReportRef]:
    """Tashkilotning barcha hisobotlari: har davr uchun bittadan, eng yangisi birinchi."""
    found = []
    for endpoint_key in SECTORS[sector_key].sources:
        endpoint = ENDPOINTS[endpoint_key]
        for row in client.list_reports(endpoint, search=org.inn or org.short_name or org.name):
            period = detect_period(row, endpoint.kind) if row.get("organization") == org.id else None
            if period is not None:
                found.append(report_ref(endpoint_key, int(row["id"]), period, row.get("pub_date") or ""))
    return one_per_period(found, SECTORS[sector_key].sources)


def report_ref(endpoint_key: str, report_id: int, period: Period, pub_date: str) -> ReportRef:
    """IV chorak hisoboti yillikning o'rnini bosadi (yillik hisobot bo'lsa, u ustun)."""
    kind = "annual" if period.quarter == 4 else ENDPOINTS[endpoint_key].kind
    return ReportRef(endpoint_key, report_id, kind, period, pub_date)


def one_per_period(refs: list[ReportRef], sources: tuple[str, ...]) -> list[ReportRef]:
    """Manbalar ro'yxatida oldin turgani, bir manbada esa eng oxirgi e'lon qilingani olinadi."""
    best: dict[tuple[str, Period], ReportRef] = {}
    for ref in sorted(refs, key=lambda r: r.pub_date, reverse=True):
        known = best.get((ref.kind, ref.period))
        if known is None or sources.index(ref.endpoint) < sources.index(known.endpoint):
            best[ref.kind, ref.period] = ref
    return sorted(best.values(), key=lambda r: (r.period, r.pub_date), reverse=True)


def _only_sector(rows: list[dict], sector_key: str, endpoint_key: str) -> list[dict]:
    form = ENDPOINTS[endpoint_key].form
    return [r for r in rows if in_sector(sector_key, form, r.get("organization_name") or "")]


def _organizations(rows: list[dict]) -> list[Organization]:
    found: dict[int, Organization] = {}
    for row in rows:
        org_id = row.get("organization")
        if not isinstance(org_id, int) or org_id in found or status.is_closed(row.get("organization_inn")):
            continue
        name = _clean(row.get("organization_name"))
        found[org_id] = Organization(
            id=org_id, inn=str(row.get("organization_inn") or ""), name=name,
            short_name=_clean(row.get("organization_short_name")) or name,
            ticker=ticker_name(row.get("organization_ticket_name")),
            branch=branch_code(row.get("organization_okonh")),
        )
    return sorted(found.values(), key=lambda o: re.sub(r"[^\w ]", "", o.short_name).strip().lower())


def ticker_name(value) -> str:
    """Tiker o'rnida "-" yoki "мавжуд эмас" kabi yozuvlar ham uchraydi: ular ko'rsatilmaydi."""
    text = _clean(value)
    return text if re.fullmatch(r"[A-Z0-9,; ]{3,}", text) else ""


def _clean(value) -> str:
    return " ".join(str(value or "").split())
