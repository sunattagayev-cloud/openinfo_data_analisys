"""HTML variant fayllarini tuzish: qobiq (index.html), tashkilot to'plamlari va bitta faylga joylangan hisobot."""
from __future__ import annotations

import gzip
import json
from base64 import b64encode
from pathlib import Path

from openinfo.i18n import LANGUAGES, Translator, messages
from openinfo.market import Market, Position, period_key
from openinfo.service import Series
from openinfo.view import Analysis
from ui.palette import BLOCKS_CSS, DARK, ICON, LIGHT, logo, variables

from .report import TABS, page

HERE = Path(__file__).parent
# Sarlavha va raqamlar shrifti (OFL): faqat kerakli belgilar qoldirilgan, lotin va kirill, jumladan o'zbekcha harflar.
FONT = ("Fira Sans Condensed", {500: "fira-sans-condensed-500.woff2", 600: "fira-sans-condensed-600.woff2"})
APP_URL = "https://moliyaviy-tahlil.streamlit.app/"
SITE_URL = "https://sunattagayev-cloud.github.io/openinfo_data_analisys/"
_EMBED = '<script id="embed" type="application/json">null</script>'
# Qobiqda ishlatiladigan yozuvlar.
_TEXTS = ("app.title", "app.page_title", "app.basis", "set.language", "set.theme", "set.theme_system", "set.theme_light", "set.theme_dark",
          "pick.sector", "pick.period", "pick.compare", "pick.annual", "pick.quarter", "pick.nothing",
          *(f"sector.{key}" for key in ("bank", "insurance", "jsc", "microfinance")), *(f"tab.{key}" for key in TABS),
          *(key for key in messages() if key.startswith("web.")))


def shell() -> str:
    """Yagona HTML fayl: uslub, skript, logotip va uch tildagi yozuvlar ichida, tashqi murojaat yo'q."""
    theme = f""":root {{color-scheme: light; {variables(LIGHT)} {_chart_colors(LIGHT)}}}
:root[data-theme="dark"] {{{_dark()}}}
@media (prefers-color-scheme: dark) {{:root:not([data-theme="light"]) {{{_dark()}}}}}
"""
    fonts = "".join(f"@font-face {{font-family: '{FONT[0]}'; font-weight: {weight}; font-display: swap; "
                    f"src: url(data:font/woff2;base64,{b64encode((HERE / 'fonts' / name).read_bytes()).decode()}) format('woff2');}}\n"
                    for weight, name in FONT[1].items())
    texts = {code: {key: Translator(code)(key) for key in _TEXTS} for code in LANGUAGES}
    years = {code: [Translator(code)("pick.years", count=n) for n in (2, 3)] for code in LANGUAGES}
    config = {"languages": LANGUAGES, "texts": texts, "years": years, "tabs": TABS, "app": APP_URL, "site": SITE_URL}
    html = (HERE / "shell.html").read_text(encoding="utf-8")
    parts = {"/*css*/": fonts + theme + BLOCKS_CSS + (HERE / "app.css").read_text(encoding="utf-8"),
             "/*js*/": "".join((HERE / name).read_text(encoding="utf-8") for name in ("inflate.js", "motion.js", "map.js", "app.js")),
             "/*config*/": _script_json(config), "<!--logo-->": _class(logo(False), "on-light") + _class(logo(True), "on-dark"),
             "%icon%": "data:image/png;base64," + b64encode(Path(ICON).read_bytes()).decode()}
    for mark, text in parts.items():
        if html.count(mark) != 1:
            raise ValueError(f"shell.html: {mark} bir marta uchrashi kerak")
        html = html.replace(mark, text)
    return html


def _class(image: str, name: str) -> str:
    return image.replace('class="logo"', f'class="logo {name}"')


def _dark() -> str:
    return f"color-scheme: dark; {variables(DARK)} {_chart_colors(DARK)}"


def _chart_colors(p) -> str:
    colors = {f"p{i}": color for i, color in enumerate(p.periods, 1)}
    for i, (fill, ink) in enumerate((*p.categories, p.other)):
        colors[f"c{i}"], colors[f"c{i}-ink"] = fill, ink
    colors.update(up=p.increase, down=p.decrease, total=p.total, page="#f7f8fa" if p is LIGHT else "#121316", band="#0b3a78" if p is LIGHT else "#132c52")
    return " ".join(f"--{name}: {color};" for name, color in colors.items())


def _script_json(data) -> str:
    """<script> ichida xavfsiz JSON."""
    return json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")


def period_page(series: Series, positions: dict[str, Position], market: Market | None, name: str, inn: str, t: Translator) -> dict:
    return {"key": period_key(series.current.period), "label": t.period(series.current.period),
            "annual": series.current.period.quarter == 4, "years": len(series.statements),
            "html": page(Analysis(series, positions, market, t), name, inn)}


def pack(data: dict) -> bytes:
    return gzip.compress(json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode("utf-8"), compresslevel=9, mtime=0)


def standalone(bundles: dict[str, bytes], language: str) -> str:
    """Internetsiz ham ochiladigan bitta .html fayl. `bundles`: til -> pack() natijasi."""
    data = {"lang": language, "data": {code: b64encode(packed).decode() for code, packed in bundles.items()}}
    html = shell()
    if html.count(_EMBED) != 1:
        raise ValueError("shell.html: embed bloki topilmadi")
    return html.replace(_EMBED, _EMBED.replace("null", _script_json(data)))


def organization_bundle(sector: str, key: str, name: str, short: str, pages: list[dict]) -> dict:
    return {"sector": sector, "key": key, "name": name, "short": short, "pages": pages}


def single_report(series: Series, positions: dict[str, Position], market: Market | None, sector: str, inn: str, name: str, short: str,
                  language: str) -> str:
    """Bitta davr tahlili uch tilda, bitta faylda (Streamlit'dagi yuklash tugmasi uchun)."""
    bundles = {}
    for code in LANGUAGES:
        found = period_page(series, positions, market, name, inn, Translator(code))
        bundles[code] = pack(organization_bundle(sector, inn, name, short, [found]))
    return standalone(bundles, language)
