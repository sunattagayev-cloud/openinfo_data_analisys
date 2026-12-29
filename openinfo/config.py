"""Sozlamalar: API manzillari, sohalar va davr kodlari."""
from __future__ import annotations

import os
from dataclasses import dataclass

BASE_URL = os.environ.get("OPENINFO_BASE_URL", "https://new-api.openinfo.uz/api/v2/reports")

# API bitta sahifada ko'pi bilan 500 ta yozuv qaytaradi.
PAGE_SIZE = 500


@dataclass(frozen=True)
class Endpoint:
    key: str
    path: str
    form: str  # hisobot shakli: bank | insurance | jsc | microfinance
    kind: str  # annual | quarter

    @property
    def url(self) -> str:
        return f"{BASE_URL}/{self.path}/"


ENDPOINTS: dict[str, Endpoint] = {
    e.key: e
    for e in (
        Endpoint("bank_annual", "bank/annual", "bank", "annual"),
        Endpoint("bank_quarter", "bank/quarter", "bank", "quarter"),
        Endpoint("insurance_annual", "insurance/annual", "insurance", "annual"),
        Endpoint("insurance_quarter", "insurance/quarter", "insurance", "quarter"),
        Endpoint("jsc_annual", "jsc/annual", "jsc", "annual"),
        Endpoint("jsc_quarter", "jsc/quarter", "jsc", "quarter"),
        Endpoint("microfinance_quarter", "microfinance/quarter", "microfinance", "quarter"),
    )
}


@dataclass(frozen=True)
class Sector:
    key: str
    # Tashkilotlar ro'yxati shu manzillarning eng yangi yozuvlaridan yig'iladi.
    directory: tuple[tuple[str, int], ...]  # (endpoint, nechta sahifa)
    # Tanlangan tashkilotning hisobotlari shu manzillardan qidiriladi.
    # Bir davr ikki joyda uchrasa, ro'yxatda oldin turgani olinadi.
    sources: tuple[str, ...]


# Mikromoliya tashkilotlari uchun alohida choraklik shakl 2026-yilda paydo bo'lgan;
# yillik va eski choraklik hisobotlari bank bo'limida turadi.
SECTORS: dict[str, Sector] = {
    s.key: s
    for s in (
        Sector("bank", (("bank_quarter", 1), ("bank_annual", 1)), ("bank_annual", "bank_quarter")),
        Sector("insurance", (("insurance_quarter", 1), ("insurance_annual", 1)),
               ("insurance_annual", "insurance_quarter")),
        Sector("jsc", (("jsc_quarter", 3), ("jsc_annual", 2)),
               ("jsc_annual", "jsc_quarter")),
        Sector("microfinance", (("microfinance_quarter", 1), ("bank_annual", 1), ("bank_quarter", 1)),
               ("microfinance_quarter", "bank_annual", "bank_quarter")),
    )
}

# API'dagi quarter_no kodi -> chorak raqami (hisobotlar yil boshidan o'suvchi yakunda beriladi).
QUARTER_CODES = {"2": 1, "5": 2, "7": 3}
