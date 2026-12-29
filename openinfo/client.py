"""openinfo.uz API mijozi: sahifalash, qayta urinish va tushunarli xatolar."""
from __future__ import annotations

import time
from functools import lru_cache
from typing import Any

import requests

from .config import PAGE_SIZE, Endpoint


class OpenInfoError(RuntimeError):
    """Foydalanuvchiga ko'rsatiladigan xato. `code` matni: locales/ui.txt, error.<code>."""

    def __init__(self, code: str, **values):
        super().__init__(f"{code} {values or ''}".strip())
        self.code, self.values = code, values


class OpenInfoClient:
    RETRY_STATUSES = {429, 500, 502, 503, 504}

    def __init__(self, timeout: tuple[float, float] = (10, 60), retries: int = 3, sleep=time.sleep):
        self._timeout = timeout
        self._retries = retries
        self._sleep = sleep
        self.last_headers: dict[str, str] = {}
        self._session = requests.Session()
        self._session.headers.update({
            "Accept": "application/json",
            "Accept-Language": "ru",  # satr nomlari ruscha keladi, bir xil bo'lib tursin
            "User-Agent": "openinfo-data-analysis/1.0",
        })

    def list_reports(self, endpoint: Endpoint, search: str | None = None, max_pages: int = 1) -> list[dict]:
        """Hisobotlar ro'yxati, eng yangisi birinchi. Moliyaviy raqamlar bu yerda bo'lmaydi."""
        rows: list[dict] = []
        for page in range(1, max_pages + 1):
            batch, has_next = self.list_page(endpoint, page, search)
            rows.extend(batch)
            if not has_next:
                break
        return rows

    def list_page(self, endpoint: Endpoint, page: int, search: str | None = None) -> tuple[list[dict], bool]:
        params: dict[str, Any] = {"page": page, "page_size": PAGE_SIZE}
        if search:
            params["search"] = search
        data = self._get(endpoint.url, params)
        return data.get("results") or [], bool(data.get("next"))

    def get_report(self, endpoint: Endpoint, report_id: int) -> dict:
        """Bitta hisobotning to'liq mazmuni."""
        return self._get(f"{endpoint.url}{int(report_id)}/", None)

    def _get(self, url: str, params: dict | None) -> dict:
        for attempt in range(self._retries + 1):
            last = attempt == self._retries
            try:
                response = self._session.get(url, params=params, timeout=self._timeout)
            except requests.RequestException as exc:
                if last:
                    raise OpenInfoError("connection") from exc
                self._sleep(2 ** attempt)
                continue
            self.last_headers = dict(response.headers)
            if response.status_code in self.RETRY_STATUSES and not last:
                self._sleep(self._delay(response, attempt))
                continue
            if response.status_code == 429:
                raise OpenInfoError("limit")
            if response.status_code == 404:
                raise OpenInfoError("not_found")
            if not response.ok:
                raise OpenInfoError("http", status=response.status_code)
            try:
                return response.json()
            except ValueError as exc:
                raise OpenInfoError("format") from exc
        raise AssertionError("unreachable")

    @staticmethod
    def _delay(response: requests.Response, attempt: int) -> float:
        try:
            return min(float(response.headers.get("Retry-After", "")), 90.0)
        except ValueError:
            return float(2 ** attempt)


@lru_cache(maxsize=1)
def shared_client() -> OpenInfoClient:
    """Butun ilova uchun bitta ulanish. Kesh shu modulda, shuning uchun modul bilan birga yangilanadi."""
    return OpenInfoClient()
