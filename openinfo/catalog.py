"""Tashkilotlar ro'yxati va tanlangan tashkilotning hisobotlarini topish."""
from __future__ import annotations

import re
from dataclasses import dataclass

from .client import OpenInfoClient
from .config import ENDPOINTS, SECTORS
from .periods import Period, detect_period

_MICROFINANCE_NAME = re.compile(r"mikromoliya|микромолия|микрофинанс|mikrokredit tashkilot|микрокредит ташкилот|\bMMT\b|\bММТ\b", re.I)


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
    return bool(_MICROFINANCE_NAME.search(name or ""))


def load_directory(client: OpenInfoClient, sector_key: str) -> list[Organization]:
    """Soha bo'yicha yaqinda hisobot topshirgan tashkilotlar."""
    rows: list[dict] = []
    for endpoint_key, pages in SECTORS[sector_key].directory:
        found = client.list_reports(ENDPOINTS[endpoint_key], max_pages=pages)
        rows.extend(_only_sector(found, sector_key, endpoint_key))
    return _organizations(rows)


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
    best: dict[tuple[str, Period], ReportRef] = {}
    for endpoint_key in SECTORS[sector_key].sources:
        endpoint = ENDPOINTS[endpoint_key]
        chosen: dict[tuple[str, Period], ReportRef] = {}
        for row in client.list_reports(endpoint, search=org.inn or org.short_name or org.name):
            if row.get("organization") != org.id:
                continue
            period = detect_period(row, endpoint.kind)
            if period is None:
                continue
            # IV chorak hisoboti yillikning o'rnini bosadi (yillik hisobot bo'lsa, u ustun).
            kind = "annual" if period.quarter == 4 else endpoint.kind
            ref = ReportRef(endpoint_key, int(row["id"]), kind, period, row.get("pub_date") or "")
            slot = (kind, period)
            # Bir davr uchun qayta topshirilgan bo'lsa, eng oxirgi e'lon qilingani olinadi.
            if slot not in chosen or ref.pub_date > chosen[slot].pub_date:
                chosen[slot] = ref
        for slot, ref in chosen.items():
            best.setdefault(slot, ref)
    return sorted(best.values(), key=lambda r: (r.period, r.pub_date), reverse=True)


def _only_sector(rows: list[dict], sector_key: str, endpoint_key: str) -> list[dict]:
    """Bank bo'limida mikromoliya tashkilotlari ham bor - ularni ajratamiz."""
    if ENDPOINTS[endpoint_key].form != "bank":
        return rows
    wanted = sector_key == "microfinance"
    return [r for r in rows if is_microfinance(r.get("organization_name") or "") == wanted]


def _organizations(rows: list[dict]) -> list[Organization]:
    found: dict[int, Organization] = {}
    for row in rows:
        org_id = row.get("organization")
        if not isinstance(org_id, int) or org_id in found:
            continue
        name = _clean(row.get("organization_name"))
        ticker = _clean(row.get("organization_ticket_name"))
        found[org_id] = Organization(
            id=org_id, inn=str(row.get("organization_inn") or ""), name=name,
            short_name=_clean(row.get("organization_short_name")) or name,
            ticker=ticker if re.fullmatch(r"[A-Z0-9,; ]{3,}", ticker) else "",
            branch=branch_code(row.get("organization_okonh")),
        )
    return sorted(found.values(), key=lambda o: re.sub(r"[^\w ]", "", o.short_name).strip().lower())


def _clean(value) -> str:
    return " ".join(str(value or "").split())
