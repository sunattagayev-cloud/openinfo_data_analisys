"""Ranglar va sahifa uslubi."""

INK = "#191919"
MUTED = "#5f6368"
GRID = "#e6e8eb"
SURFACE = "#ffffff"

# Davrlar: eskisidan yangisiga ochdan to'qqa.
PERIOD_COLORS = {1: ["#0f4a96"], 2: ["#84b9f3", "#0f4a96"], 3: ["#84b9f3", "#338ced", "#0f4a96"]}

# Tarkib guruhlari: tartib o'zgarmaydi. (fon, ustidagi matn)
CATEGORY_COLORS = [("#257de0", "#ffffff"), ("#f47230", INK), ("#00b894", INK), ("#f2a600", INK),
                   ("#ee7fac", INK), ("#008a17", "#ffffff")]
OTHER_COLOR = ("#cfd3d8", INK)

INCREASE, DECREASE, TOTAL = "#257de0", "#ec4647", "#8b9096"

STATUS = {
    "good": ("●", "Yaxshi", "#006c10"),
    "watch": ("▲", "O'rtacha", "#8a5a00"),
    "risk": ("■", "E'tibor talab", "#b42324"),
}

CSS = """
<style>
.block-container {padding-top: 2.2rem; max-width: 1280px;}
.org-title {font-size: 1.55rem; font-weight: 650; line-height: 1.25; margin: 0; color: #191919;}
.org-meta {color: #5f6368; font-size: .9rem; margin: .25rem 0 0;}
.headline {font-size: 1.12rem; line-height: 1.5; margin: 1rem 0 .4rem; color: #191919; max-width: 62rem;}
.kpis {display: grid; grid-template-columns: repeat(auto-fit, minmax(195px, 1fr)); gap: .75rem; margin: .6rem 0 .4rem;}
.kpi {background: #fff; border: 1px solid #e2e5e9; border-radius: 8px; padding: .8rem .95rem;}
.kpi-name {color: #5f6368; font-size: .84rem;}
.kpi-value {font-size: 1.4rem; font-weight: 650; color: #191919; margin: .15rem 0 .1rem; white-space: nowrap;}
.kpi-delta {font-size: .84rem; color: #5f6368;}
.good {color: #006c10; font-weight: 600;} .bad {color: #b42324; font-weight: 600;}
.prose p {margin: 0 0 .6rem; line-height: 1.55; color: #191919;}
.verdicts {margin: 0; padding-left: 1.1rem;} .verdicts li {margin-bottom: .45rem; line-height: 1.5;}
.ratios {width: 100%; border-collapse: collapse; font-size: .92rem;}
.ratios th {text-align: right; color: #5f6368; font-weight: 500; padding: .4rem .6rem; border-bottom: 1px solid #cfd3d8;}
.ratios td {text-align: right; padding: .45rem .6rem; border-bottom: 1px solid #eceef1; font-variant-numeric: tabular-nums; white-space: nowrap;}
.ratios th:first-child, .ratios td:first-child {text-align: left; white-space: normal;}
.ratios .group td {color: #5f6368; font-size: .84rem; padding-top: .9rem; font-weight: 600;}
.ratios .hint {color: #5f6368; font-size: .8rem;}
.table-scroll {overflow-x: auto;}
</style>
"""
