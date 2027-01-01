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


def until(page: Page, script: str, seconds: float = 8) -> None:
    """Shart bajarilishini kutish. Saytdagi CSP `wait_for_function` ishlatadigan eval ni taqiqlaydi."""
    for _ in range(int(seconds * 20)):
        if page.evaluate(script):
            return
        page.wait_for_timeout(50)
    raise AssertionError(f"kutilgan holat kelmadi: {script}")


def settled(page: Page) -> None:
    """Sahifani pastgacha ko'rib chiqqach, hech bir grafik chizilmay qolmagan va raqamlar tayyor matnning o'zi bo'lishi kerak."""
    page.evaluate("scrollTo(0, 0)")
    page.wait_for_timeout(400)
    for _ in range(40):
        page.evaluate("scrollBy(0, innerHeight * .6)")
        page.wait_for_timeout(150)
        if page.evaluate("scrollY + innerHeight >= document.documentElement.scrollHeight - 2"):
            break
    until(page, "![...document.querySelectorAll('.wait, .play')].some((node) => node.getClientRects().length)")
    page.evaluate("scrollTo(0, 0)")


def check_motion(browser, address: str) -> None:
    """Kompyuter ekrani: xarita, soha almashishi, sanoq natijasi va "harakatni kamaytirish" sozlamasi."""
    shown = []
    for reduced in ("no-preference", "reduce"):
        context = browser.new_context(viewport={"width": 1280, "height": 800}, reduced_motion=reduced)
        page = context.new_page()
        problems = watch(page)
        page.goto(address)
        page.wait_for_selector(".map .tile")
        inside = """() => {const box = document.querySelector('.map').getBoundingClientRect();
            return [...document.querySelectorAll('.tile')].every((tile) => {const r = tile.getBoundingClientRect();
                return r.width > 0 && r.left >= box.left - 1 && r.right <= box.right + 1 && r.bottom <= box.bottom + 1;});}"""
        until(page, inside)
        page.get_by_role("searchbox").fill("yangi bank")
        page.get_by_text("15.01.2026").wait_for()
        page.get_by_role("searchbox").fill("")
        page.get_by_role("button", name="Aksiyadorlik").click()
        page.wait_for_timeout(1300)
        assert page.evaluate(inside)
        page.get_by_role("button", name="Banklar").click()
        page.wait_for_timeout(1300)
        page.locator(".tile[data-org='207324986']").click()
        page.wait_for_selector(".kpi-value")
        settled(page)
        for name in ("Natija", "Balans", "Koeffitsiyentlar"):
            page.get_by_role("tab", name=name).click()
            settled(page)
            for button in page.locator(".panel.on .switcher button").all()[1:]:
                button.click()
                settled(page)
        shown.append(page.locator(".kpi-value").all_inner_texts())
        page.go_back()
        page.wait_for_selector(".map .tile")
        problems.clear()  # quyida yo'q fayl ataylab so'raladi (404)
        page.goto(address + "?org=310454165")
        page.get_by_text("15.01.2026").wait_for()
        problems.clear()
        assert not problems, problems
        context.close()
    assert shown[0] == shown[1] and len(shown[0]) >= 6, shown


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
    until(page, "getComputedStyle(document.body).backgroundColor === 'rgb(18, 19, 22)'")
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
                check_motion(browser, f"http://127.0.0.1:{server.server_port}/")
                print(f"OK  {name} {browser.version}")
                browser.close()
        server.shutdown()


if __name__ == "__main__":
    main()
