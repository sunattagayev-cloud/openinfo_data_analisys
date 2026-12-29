"""Test ma'lumotlari: API javobining tuzilishi aynan saqlangan ixcham namunalar.

UZMK, ASAKA, ASIA va AGAT - openinfo.uz saytida e'lon qilingan haqiqiy hisobotlardan
olingan raqamlar (ming so'm). NAMUNA BANK - to'qima tashkilot, faqat sinov uchun.
"""
from __future__ import annotations

# --- Haqiqiy raqamlar -----------------------------------------------------------

# O'zmetkombinat, 2026-yil 9 oylik (hisobot 19077). (davr boshi, davr oxiri)
UZMK_BALANCE = {
    "012": (591864996, 532674253), "022": (9255055, 8934117), "030": (440770192, 440770192),
    "100": (8600711067, 9322709635), "110": (22600232, 19923763), "130": (9665201541, 10325011960),
    "140": (1234936200, 1149273518), "190": (251502168, 202858601), "210": (1747762321, 1930386212), "211": (0, 0),
    "220": (698174788, 960899808), "320": (433602666, 195502030), "370": (352705106, 131364714),
    "390": (4028053473, 3615884008), "400": (13693255014, 13940895968), "410": (3725963175, 3725963175),
    "430": (469809571, 483625829), "450": (1568207059, 2125696372), "480": (6059780470, 6631086040.37),
    "490": (5646459621, 5264998693), "570": (5646459621, 5264998693), "580": (0, 0), "600": (1987014922, 2044811235),
    "602": (0, 0), "610": (664187461, 548385151), "730": (0, 0), "740": (955569650, 460526983), "750": (0, 0),
    "770": (7633474543, 7309809928), "780": (13693255014, 13940895968),
}
# (o'tgan yil daromad, o'tgan yil xarajat, joriy daromad, joriy xarajat)
UZMK_INCOME = {
    "010": (4653016516, 0, 5430335106, 0), "020": (0, 3847324463, 0, 3847324463), "030": (805692053, 0, 942389976, 0),
    "040": (0, 470901723, 0, 353346812), "050": (0, 27091617, 0, 39404076), "060": (0, 176743372, 0, 150395875),
    "070": (0, 267066734, 0, 163546861), "090": (245215260, 0, 10363795, 0), "100": (580005590, 0, 599406959, 0),
    "110": (427319797, 0, 645452430, 0), "150": (389477559, 0, 553174147, 0), "170": (0, 787331370, 0, 543682293),
    "180": (0, 309519830, 0, 278002696), "200": (0, 475990566, 0, 239627889), "230": (0, 0, 0, 0),
    "240": (219994018, 0, 701177096, 0), "250": (0, 31143629, 0, 109244591), "260": (0, 0, 0, 0),
    "270": (188850389, 0, 591932505, 0),
}

# Asakabank, 2025-yil (hisobot 460): title_id -> qiymat
ASAKA_2025_BALANCE = {
    "179": 1358242107, "180": 213633013, "181": 3420268906, "186": 4318059536, "189": 2309848272, "190": 0,
    "192": 41373266352, "193": 91040718, "194": 864319932, "195": 40599987138, "199": 216273874, "200": 2341052780,
    "201": 2146950549, "206": 4089203237, "207": 831647263, "208": 61845167204, "211": 3473449687, "212": 0,
    "213": 18352521053, "214": 486004, "215": 3095486138, "216": 0, "217": 27418064096, "218": 0, "219": 493867847,
    "220": 742025079, "221": 53607745584, "223": 7774342171, "227": 150814727, "232": 308523577, "233": 8237421620,
}
ASAKA_2025_INCOME = {
    "246": 5246376422, "258": 4548939985, "259": 697436437, "260": 1313117173, "261": -925488544, "263": 1169864494,
    "264": 471041990, "268": 3107495111, "275": 572083530, "276": 1609923037, "278": 741121088, "285": 1282829178,
    "286": 0, "287": 327093859, "288": 72914909, "292": 254178950,
}

# Asia Insurance, 2025-yil (hisobot 311)
ASIA_BALANCE = {
    "012": (42430224.57, 112747107.69), "030": (20902297.65, 1402297.65), "130": (63332522.22, 114149405.34),
    "140": (0, 0), "190": (67425934.30, 86272145.58), "191": (0, 0), "410": (2611386.26, 7301284.39),
    "460": (37713483.79, 92049721.67), "480": (107750804.35, 185623151.65), "490": (171083326.57, 299772556.99),
    "500": (45000000, 80000000), "520": (5422923.83, 81122674.19), "540": (8080159.71, -28853375.13),
    "570": (58503083.54, 132269299.07), "580": (57303390.33, 165120538.24), "670": (8842921.95, 42633914.66),
    "720": (48460468.38, 122486623.59), "730": (4972447.51, 0), "930": (59147327.13, 45016634.34), "932": (0, 0),
    "1190": (64119774.65, 45016634.34), "1200": (171083326.57, 299772556.99),
}
ASIA_INCOME = {
    "011": (48925011.67, 0, 129965412.09, 0), "012": (0, 64297372.68, 0, 66107607.57), "013": (64841404.21, 0, 84121847.70, 0),
    "060": (53526538.24, 0, 75388698.76, 0), "070": (0, 29851767.75, 0, 52299136.24), "080": (23674770.49, 0, 23089562.51, 0),
    "090": (0, 34738205.81, 0, 79513351.12), "110": (0, 15247222.44, 0, 24303229.96), "140": (16625864.23, 0, 18607110.96, 0),
    "150": (5562428.91, 0, 0, 37816677.65), "160": (6631517.75, 0, 14049547.23, 0), "220": (0, 2186674.09, 0, 5086396.44),
    "230": (0, 1341270.07, 0, 211283.29), "280": (0, 0, 0, 0), "290": (10007272.56, 0, 0, 28853526.86),
    "300": (0, 1927116.64, 0, 0), "310": (0, 0, 0, 0), "320": (8080155.92, 0, 0, 28853526.86),
}

# Agat Credit, 2026-yil 9 oylik (hisobot 66). Brutto va zaxira ichki ustunda (value1).
AGAT_BALANCE = {
    "010": (0, 281076), "020": (0, 16981968), "030": (0, 13767835), "040": (0, 0), "050": (366187713, 0),
    "051": (11583419, 0), "052": (0, 354604294), "062": (0, 0), "072": (0, 0), "080": (0, 23569984), "090": (0, 37036227),
    "102": (0, 0), "110": (0, 36440793), "120": (0, 482682178), "210": (0, 218579784), "230": (0, 180000000),
    "240": (0, 2369670), "270": (0, 1959753), "280": (0, 403411621), "310": (0, 73715686), "330": (0, 10668),
    "340": (0, 0), "360": (0, 79270557),
}
AGAT_INCOME = {
    "180": 88917943, "270": 46479942, "310": 42438001, "320": 23788293, "330": 18649708, "430": 1273045, "470": 24588090,
    "550": 4345620, "710": 15670159, "780": 32722024, "800": 15600, "900": 6154554, "1000": 610352, "1200": 5544203,
}

ORGS = {
    "uzmk": (383, 200460222, "“O‘zbekiston metallurgiya kombinati” aksiyadorlik jamiyati", "“O‘zmetkombinat” AJ", "UZMK, UZMKP"),
    "asaka": (12, 201589828, '"Asakabank" Aksiyadorlik jamiyati', "Asakabank", "ASBU"),
    "asia": (872, 205613819, '"ASIA INSURANCE" aksiyadorlik jamiyati', '"ASIA INSURANCE" АJ', None),
    "agat": (1058, 304463924, '"AGAT CREDIT" Aksiyadorlik jamiyati mikromoliya tashkiloti', '"AGAT CREDIT" AJ MMT', None),
    "namuna": (9001, 999999999, '"NAMUNA BANK" aksiyadorlik jamiyati (sinov uchun to\'qima)', '"NAMUNA BANK" AJ (sinov)', None),
}


# --- API ko'rinishiga o'girish ----------------------------------------------------

def _money(value: float) -> str:
    return f"{value:.2f}"


def payload(org: str, report_id: int, kind: str, section: str, balance: dict, income: dict, reporting: str | None,
            published: str, quarter_no: str | None = None) -> dict:
    """Haqiqiy API javobi tuzilishidagi hisobot."""
    org_id, inn, name, short, ticker = ORGS[org]
    id_field = "title_id" if section == "bank" else "tnum"

    def row(code: str, values) -> dict:
        base = {id_field: int(code) if id_field == "title_id" else code, "title": f"Satr {code}",
                "is_title": False, "is_highlight": False, "main_report": report_id}
        if not isinstance(values, tuple):
            return {**base, "value": _money(values)}
        return {**base, **{f"value{i}": _money(v) for i, v in enumerate(values, 1)}}

    prefix = "quarter_" if kind == "quarter" else ""
    if section == "bank" and kind == "quarter":
        balance = {k: v if isinstance(v, tuple) else (v, v) for k, v in balance.items()}
    header = {id_field: 1 if id_field == "title_id" else "000", "title": "АКТИВ", "is_title": True, "is_highlight": True}
    zero = {"value": "0.00"} if section == "bank" and kind == "annual" else {"value1": "0.00", "value2": "0.00"}
    return {
        "id": report_id, "org_type": section,
        "organization": {"id": org_id, "inn": inn, "full_name_text": name, "short_name_text": short,
                         "exchange_ticket_name": ticker, "location": "Toshkent", "detailinfo": {"director_name": "-"}},
        f"{prefix}balance_sheet_report": [{**header, **zero}, *(row(c, v) for c, v in balance.items())],
        f"{prefix}financial_results_report": [row(c, v) for c, v in income.items()],
        "int_report": None, "quarter_no": quarter_no, "pub_date": published, "status": "approved",
        "reporting_year": reporting, "created_at": published,
    }


def list_row(report: dict) -> dict:
    org = report["organization"]
    keep = ("id", "int_report", "quarter_no", "pub_date", "status", "reporting_year", "created_at")
    return {**{k: report[k] for k in keep}, "organization": org["id"], "organization_name": org["full_name_text"],
            "organization_short_name": org["short_name_text"], "organization_ticket_name": org["exchange_ticket_name"],
            "organization_inn": org["inn"]}


def _bank(balance_factor: float, income_factor: float, shift: float) -> tuple[dict, dict]:
    """Asaka tuzilishidan to'qima bank yasash: kreditning bir qismi likvid aktivga ko'chadi."""
    balance = {k: v * balance_factor for k, v in ASAKA_2025_BALANCE.items()}
    moved = balance["195"] * shift
    balance["195"] -= moved
    balance["192"] -= moved
    balance["181"] += moved
    return balance, {k: v * income_factor for k, v in ASAKA_2025_INCOME.items()}


def database() -> dict[str, list[dict]]:
    """Mock server uchun: endpoint -> hisobotlar."""
    b23, b24, b25 = _bank(0.071, 0.052, 0.06), _bank(0.084, 0.078, 0.03), _bank(0.103, 0.121, 0)
    q25, q26 = _bank(0.095, 0.080, 0.02), _bank(0.118, 0.071, 0.05)
    return {
        "jsc/quarter": [
            payload("uzmk", 19077, "quarter", "jsc", UZMK_BALANCE, UZMK_INCOME, "2026-09-30", "2026-10-28T07:56:22", "7"),
        ],
        "jsc/annual": [],
        "insurance/annual": [
            payload("asia", 311, "annual", "insurance", ASIA_BALANCE, ASIA_INCOME, "2025-12-31", "2026-07-24T15:12:11"),
        ],
        "insurance/quarter": [],
        "microfinance/quarter": [
            payload("agat", 66, "quarter", "microfinance", AGAT_BALANCE, AGAT_INCOME, "2026-09-30", "2026-10-29T18:00:15", "7"),
        ],
        "bank/annual": [
            payload("asaka", 460, "annual", "bank", ASAKA_2025_BALANCE, ASAKA_2025_INCOME, "2025-12-31", "2026-07-16T14:30:38"),
            payload("namuna", 903, "annual", "bank", *b25, "2025-12-31", "2026-06-20T10:00:00"),
            payload("namuna", 902, "annual", "bank", *b24, "2025-01-15", "2025-06-20T10:00:00"),
            payload("namuna", 901, "annual", "bank", *b23, None, "2024-06-20T10:00:00"),
        ],
        "bank/quarter": [
            payload("namuna", 912, "quarter", "bank", *q26, "2026-10-15", "2026-10-20T10:00:00", "7"),
            payload("namuna", 911, "quarter", "bank", *q25, "2025-09-30", "2025-10-20T10:00:00", "7"),
        ],
    }
