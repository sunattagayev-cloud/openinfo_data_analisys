"""HTML saytni haqiqiy brauzerlarda tekshirish: Chrome, Firefox va Safari dvigateli (WebKit).

    python -m tests.browser_check [chromium firefox webkit]
"""
from __future__ import annotations

import sys
import tempfile
import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from playwright.sync_api import Page, sync_playwright

from tools.site_build import build_site

from .test_site import write_raw


class Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *args) -> None:
        pass


def watch(page: Page) -> list[str]:
    problems: list[str] = []
    page.on("console", lambda m: problems.append(m.text) if m.type == "error" else None)
    page.on("pageerror", lambda e: problems.append(str(e)))
    return problems


def fits(page: Page) -> bool:
    return page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")


def check(browser, address: str, folder: Path, old: bool) -> None:
    context = browser.new_context(viewport={"width": 390, "height": 844}, accept_downloads=True)
    if old:  # eski brauzer: ichki gzip ochuvchi ishlaydi
        context.add_init_script("delete window.DecompressionStream")
    page = context.new_page()
    problems = watch(page)
    page.goto(address)
    page.wait_for_selector(".list table")
    assert fits(page)
    page.fill("input[type=search]", "ANOR")
    assert page.locator(".list tbody tr:visible").count() == 1
    page.locator(".list tbody tr:visible a").click()
    page.wait_for_selector(".kpi")
    assert "org=207324986" in page.url and fits(page)
    for i in range(6):
        page.get_by_role("tab").nth(i).click()
        assert page.locator(".panel.on").count() == 1 and fits(page), f"bo'lim {i}"
    page.get_by_role("button", name="Tun").click()
    assert page.evaluate("getComputedStyle(document.body).backgroundColor") == "rgb(18, 19, 22)"
    page.get_by_role("button", name="Русский").click()
    page.wait_for_selector("text=Финансовый анализ организации")
    assert "lang=ru" in page.url
    with page.expect_download() as download:
        page.get_by_role("button", name="Скачать HTML-файл").click()
    file = folder / "report.html"
    download.value.save_as(file)
    page.go_back()
    page.wait_for_selector(".list table")
    assert not problems, problems

    alone = context.new_page()
    problems = watch(alone)
    alone.goto(file.as_uri())
    alone.wait_for_selector(".kpi")
    alone.get_by_role("button", name="English").click()
    alone.wait_for_selector("text=Company financial analysis")
    assert not problems, problems
    context.close()


def main() -> None:
    names = sys.argv[1:] or ["chromium", "firefox", "webkit"]
    with tempfile.TemporaryDirectory() as temp:
        folder = Path(temp)
        build_site(write_raw(folder / "raw"), folder / "public")
        server = ThreadingHTTPServer(("127.0.0.1", 0), partial(Quiet, directory=folder / "public"))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        with sync_playwright() as playwright:
            for name in names:
                options = {"channel": "chrome"} if name == "chrome" else {}
                browser = getattr(playwright, "chromium" if name == "chrome" else name).launch(**options)
                for old in (False, True):
                    check(browser, f"http://127.0.0.1:{server.server_port}/", folder, old)
                print(f"OK  {name} {browser.version}")
                browser.close()
        server.shutdown()


if __name__ == "__main__":
    main()
