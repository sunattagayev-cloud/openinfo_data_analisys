"""Hisobot shakllaridagi ichki tengliklar.

Har bir tenglik: natija = qo'shiluvchilar yig'indisi (minusli kodlar ayiriladi).
Formulalar rasmiy shakllarning o'zidan olingan ("стр. 130 = 012+022+030+..." va hokazo).
Balans va moliyaviy natija kodlari ustma-ust tushgani uchun alohida saqlanadi.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Identity:
    result: str
    terms: tuple[tuple[str, int], ...]
    # Yumshoq tenglik: amalda ko'pincha to'liq emas. Raqamni tasdiqlaydi, lekin bajarilmasa xato sanalmaydi.
    soft: bool = False

    @property
    def codes(self) -> tuple[str, ...]:
        return (self.result, *(code for code, _ in self.terms))

    def expected(self, values: dict[str, float]) -> float:
        return sum(sign * (values.get(code) or 0.0) for code, sign in self.terms)

    def solve(self, code: str, values: dict[str, float]) -> float:
        """Tenglik bajarilishi uchun `code` qanday bo'lishi kerakligi."""
        if code == self.result:
            return self.expected(values)
        sign = next(s for c, s in self.terms if c == code)
        rest = sum(s * (values.get(c) or 0.0) for c, s in self.terms if c != code)
        return ((values.get(self.result) or 0.0) - rest) * sign

    def holds(self, values: dict[str, float], tolerance: float = 0.005) -> bool | None:
        """None - tenglikni tekshirish uchun ma'lumot yo'q (hammasi nol)."""
        numbers = [abs(values.get(code) or 0.0) for code in self.codes]
        top = max(numbers)
        if top == 0:
            return None
        return abs((values.get(self.result) or 0.0) - self.expected(values)) <= max(tolerance * top, 2)


def _eq(text: str) -> Identity:
    """"195 = 192 + 193 - 194" ko'rinishidagi yozuv; "~" bilan boshlansa - yumshoq tenglik."""
    soft = text.strip().startswith("~")
    left, right = text.strip().lstrip("~").split("=")
    tokens = right.replace("-", " - ").replace("+", " + ").split()
    terms, sign = [], 1
    for token in tokens:
        if token in "+-":
            sign = 1 if token == "+" else -1
        else:
            terms.append((token, sign))
    return Identity(left.strip(), tuple(terms), soft)


def _all(text: str) -> tuple[Identity, ...]:
    return tuple(_eq(line) for line in text.strip().splitlines())


@dataclass(frozen=True)
class NetGroup:
    net: str
    gross: tuple[str, ...]
    reserve: str
    header: str = ""  # banklar sof yoki brutto summani ko'pincha shu sarlavha qatoriga yozadi


@dataclass(frozen=True)
class Rules:
    balance: tuple[Identity, ...]
    income: tuple[Identity, ...]
    # Yakun qatori -> shu raqam xato yozilishi mumkin bo'lgan sarlavha qatori.
    aliases: dict[str, str]
    # "Brutto - zaxira = sof" guruhlari va ular kiradigan jami.
    groups: tuple["NetGroup", ...] = ()
    total: str = ""


RULES: dict[str, Rules] = {
    "bank": Rules(
        _all("""
            186 = 183 + 184 - 185
            189 = 187 - 188
            195 = 192 + 193 - 194
            198 = 196 - 197
            206 = 203 + 204 - 205
            208 = 179 + 180 + 181 + 186 + 189 + 190 + 195 + 198 + 199 + 200 + 201 + 206 + 207
            221 = 211 + 212 + 213 + 214 + 215 + 216 + 217 + 218 + 219 + 220
            233 = 223 + 226 + 227 + 232
            ~223 = 224 + 225
            ~227 = 228 + 230 + 231
            234 = 221 + 233
            208 = 234
        """),
        _all("""
            246 = 236 + 237 + 238 + 239 + 240 + 241 + 242 + 243 + 244 + 245
            253 = 248 + 249 + 250 + 251 + 252
            257 = 254 + 255 + 256
            258 = 253 + 257
            259 = 246 - 258
            ~261 = 259 - 260
            268 = 263 + 264 + 265 + 266 + 267
            275 = 270 + 271 + 272 + 273 + 274
            276 = 261 + 268 - 275
            285 = 278 + 279 + 280 + 281 + 282 + 283 + 284
            287 = 276 - 285 - 286
            289 = 287 - 288
            292 = 289 + 290 + 291
        """),
        {"208": "178", "221": "210", "233": "222", "246": "235", "258": "247", "268": "262", "275": "269", "285": "277"},
        (NetGroup("186", ("183", "184"), "185", "182"), NetGroup("189", ("187",), "188"),
         NetGroup("195", ("192", "193"), "194", "191"), NetGroup("198", ("196",), "197"),
         NetGroup("206", ("203", "204"), "205", "202")), "208",
    ),
    "microfinance": Rules(
        _all("""
            052 = 050 - 051
            062 = 060 - 061
            072 = 070 - 071
            102 = 100 - 101
            120 = 010 + 020 + 030 + 040 + 052 + 062 + 072 + 080 + 090 + 102 + 110
            280 = 210 + 220 + 230 + 240 + 250 + 260 + 270
            360 = 310 + 320 + 330 + 340 + 350
            370 = 280 + 360
            120 = 370
        """),
        _all("""
            180 = 110 + 120 + 130 + 140 + 150 + 160 + 170
            270 = 210 + 220 + 230 + 240 + 250 + 260
            310 = 180 - 270
            330 = 310 - 320
            470 = 410 + 420 + 430 + 440 + 450 + 460
            550 = 510 + 520 + 530 + 540
            600 = 330 + 470 - 550
            780 = 710 + 720 + 730 + 740 + 750 + 760 + 770
            900 = 600 - 780 - 800
            1100 = 900 - 1000
            1200 = 1100 + 1110
        """),
        {},
        (NetGroup("052", ("050",), "051"), NetGroup("062", ("060",), "061"), NetGroup("072", ("070",), "071"),
         NetGroup("102", ("100",), "101")), "120",
    ),
    "jsc": Rules(
        _all("""
            012 = 010 - 011
            022 = 020 - 021
            030 = 040 + 050 + 060 + 070 + 080
            130 = 012 + 022 + 030 + 090 + 100 + 110 + 120
            140 = 150 + 160 + 170 + 180
            210 = 220 + 230 + 240 + 250 + 260 + 270 + 280 + 290 + 300 + 310
            320 = 330 + 340 + 350 + 360
            390 = 140 + 190 + 200 + 210 + 320 + 370 + 380
            400 = 130 + 390
            480 = 410 + 420 + 430 - 440 + 450 + 460 + 470
            490 = 500 + 510 + 520 + 530 + 540 + 550 + 560 + 570 + 580 + 590
            600 = 610 + 620 + 630 + 640 + 650 + 660 + 670 + 680 + 690 + 700 + 710 + 720 + 730 + 740 + 750 + 760
            770 = 490 + 600
            780 = 480 + 770
            400 = 780
        """),
        _all("""
            030 = 010 - 020
            040 = 050 + 060 + 070 + 080
            100 = 030 - 040 + 090
            110 = 120 + 130 + 140 + 150 + 160
            170 = 180 + 190 + 200 + 210
            220 = 100 + 110 - 170
            240 = 220 + 230
            270 = 240 - 250 - 260
        """),
        {},
    ),
    "insurance": Rules(
        _all("""
            012 = 010 - 011
            022 = 020 - 021
            030 = 040 + 050 + 060 + 070 + 080
            130 = 012 + 022 + 030 + 090 + 100 + 110 + 120
            140 = 150 + 160
            220 = 230 + 240 + 250 + 260 + 270 + 280 + 290 + 300
            200 = 210 + 220 - 400
            190 = 200 + 310 + 320 + 330 + 340 + 350 + 360 + 370 + 380 + 390
            410 = 420 + 430 + 440 + 450
            480 = 140 + 170 + 180 + 190 + 410 + 460 + 470
            490 = 130 + 480
            570 = 500 + 510 + 520 - 530 + 540 + 550 + 560
            580 = 590 + 600 + 610 + 620 + 630 + 640 + 650 + 660
            670 = 680 + 690 + 700 + 710
            720 = 580 - 670
            1190 = 730 + 930
            1200 = 570 + 720 + 1190
            490 = 1200
        """),
        _all("""
            060 = 010 + 020 + 030 + 040 + 050
            080 = 060 - 070
            090 = 100 + 110 + 120 + 130
            150 = 080 - 090 + 140
            160 = 170 + 180 + 190 + 200 + 210
            220 = 230 + 240 + 250 + 260
            270 = 150 + 160 - 220
            290 = 270 + 280
            320 = 290 - 300 - 310
        """),
        {},
    ),
}
