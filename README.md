# openinfo.uz: tashkilotning moliyaviy tahlili

[openinfo.uz](https://openinfo.uz) saytida e'lon qilingan hisobotlar asosida bitta tashkilotni tahlil qiladigan veb-ilova: natijalar, balans, bozordagi o'rin, signallar va matnli xulosa. O'zbek, rus va ingliz tillarida ishlaydi. Ma'lumotlar bazasi kerak emas.

| | HTML sayt | Streamlit ilovasi |
|---|---|---|
| **Manzil** | https://sunattagayev-cloud.github.io/openinfo_data_analisys/ | https://moliyaviy-tahlil.streamlit.app/ |
| **Ochilishi** | darhol, istalgan brauzerda | birinchi ochilishda kutish mumkin |
| **Ma'lumot** | haftada bir yangilanadi | openinfo.uz'dan o'sha zahoti olinadi |
| **Qo'shimcha** | bitta faylda yuklab olish, chop etish | Excel, hisobotning barcha satrlari |

Hisob-kitob kodi bitta, shuning uchun raqam va matnlar ikkalasida bir xil.

![Dashboard](docs/dashboard.png)

<details><summary>Tungi rejim, ingliz tilida</summary>

![Tungi rejim](docs/dashboard-dark.png)

</details>

*Rasmdagi "Namuna Bank" sinov uchun to'qilgan, haqiqiy tashkilot emas.*

## Imkoniyatlar

- **Tanlov:** banklar, sug'urta, aksiyadorlik jamiyatlari, mikromoliya; nomi, birja tikeri yoki STIR bo'yicha qidirish.
- **Davrlar:** yillik hisobotlar 2 yoki 3 yil kesimida, choraklik hisobot o'tgan yilning xuddi shu davri bilan.
- **Dashboard:** asosiy ko'rsatkichlar, daromad va xarajat tarkibi, sof foyda nima hisobiga o'zgargani, choraklar dinamikasi, balans tarkibi, koeffitsiyentlar, ROE omillari.
- **Bozordagi o'rin:** aktivlar, kreditlar, tushum va boshqa ko'rsatkichlar bo'yicha o'rin, ulush, yetakchilar va soha medianasi. Aksiyadorlik jamiyatlari o'z tarmog'i ichida ham solishtiriladi.
- **Signallar:** xavf, diqqat, kuchli tomon va ma'lumot darajalarida.
- **Xatolarni tuzatish:** noto'g'ri to'ldirilgan hisobotlar avtomatik tuzatiladi, har bir tuzatish ro'yxatda ko'rsatiladi.
- **Interfeys:** uch til, kun/tun rejimi, matn o'lchami, ko'rinish va bo'limlarni tanlash. Tanlovlar havolada saqlanadi.
- **Excel:** natijani tanlangan tilda yuklab olish.

## Ishga tushirish

Python 3.11 yoki undan yangisi kerak.

```bash
git clone https://github.com/sunattagayev-cloud/openinfo_data_analisys.git
cd openinfo_data_analisys
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
streamlit run app.py
```

Ilova `http://localhost:8501` manzilida ochiladi.

### Internetga joylash

1. [share.streamlit.io](https://share.streamlit.io) saytiga GitHub hisobingiz bilan kiring.
2. Shu repozitoriyni, `main` shoxini va `app.py` faylini tanlab, joylang.

GitHub Pages mos kelmaydi: openinfo.uz API brauzerdan boshqa domenga so'rov yuborishga ruxsat bermaydi (CORS), shuning uchun so'rovni server yuborishi kerak.

## Bozor bazasi

O'rin va mediana uchun barcha tashkilotlarning raqamlari kerak. Ularni har safar yuklab bo'lmaydi, shuning uchun GitHub Actions'dagi **Bozor bazasi** jarayoni (`.github/workflows/market.yml`) haftada bir marta, yakshanba kechasi ishlaydi:

1. openinfo.uz'dan yangi va o'zgargan hisobotlarni oladi (daqiqasiga 90 so'rov, saytni zo'riqtirmaydi);
2. xom ma'lumotni `market-data` shoxiga yozadi;
3. xatolarni tuzatib, ixcham jamlanmani `data/market/` papkasiga joylaydi. Ilova shundan keyin o'zi yangilanadi.

Qo'lda yangilash: GitHub'da **Actions → Bozor bazasi → Run workflow**.

## HTML sayt

`.github/workflows/site.yml` barcha tashkilotlar tahlilini uch tilda oldindan hisoblab, GitHub Pages'ga joylaydi. U kod o'zgarganda va har safar "Bozor bazasi" jarayoni tugaganda ishlaydi. Serverda hech narsa ishlamaydi: sahifa tayyor fayllardan o'qiydi, tashqi kutubxonasi yo'q.

Har bir tashkilot uchun oxirgi 5 yillik va 8 choraklik hisobot saqlanadi (`tools/site_build.py` dagi `KEEP`).

Bosh sahifada soha xaritasi turadi: katak maydoni jami aktivlar, rangi kapital rentabelligi (ROE). Animatsiyalar `web/motion.js` da, xarita `web/map.js` da. Kompyuterda "harakatni kamaytirish" sozlamasi yoqilgan bo'lsa, sahifa animatsiyasiz ochiladi.

**HTML faylni yuklab olish** tugmasi tahlilni bitta `.html` faylga joylaydi: uni xat bilan yuborish va internetsiz ochish mumkin.

Saytni kompyuterda yig'ish:

```bash
git fetch origin market-data && mkdir -p raw && git archive FETCH_HEAD | tar -x -C raw
python -m tools.site_build --raw raw --out public
python -m http.server --directory public
```

## Tahlilga kiritilmaydigan tashkilotlar

Litsenziyasi chaqirib olingan banklar va sug'urtalovchilar tahlilga kiritilmaydi: ular ro'yxatda ham, bozor o'rni, ulushi va medianasida ham yo'q. Ro'yxat `data/closed.csv` faylida: STIR, nomi, sohasi, sanasi va rasmiy manba. Yangi satr qo'shilsa, ikkala variant ham o'zi yangilanadi.

openinfo.uz bank bo'limida turgan, lekin bank bo'lmagan tashkilotlar ham shu faylda ("UMRC SPV" va "O'zIQMK"). Ularning sanasi bo'sh qoldiriladi.

Bundan tashqari, bank, sug'urta va mikromoliya sohalarida 6 chorakdan ortiq hisobot bermagan tashkilot ham ro'yxatga tushmaydi (`openinfo/status.py`). Aksiyadorlik jamiyatlariga bu qoida qo'llanmaydi.

## Xatolar qanday tuzatiladi

Har bir hisobot shaklida ichki tengliklar bor (masalan, sof kredit = brutto kredit − zaxira; jami aktivlar = satrlar yig'indisi). `openinfo/repair.py` shu tengliklarga tayanadi va raqamni faqat yagona izoh topilganda o'zgartiradi:

| Holat | Nima qilinadi |
|---|---|
| Sof summa yoki yakun bo'sh qolgan | Boshqa satrlardan hisoblanadi |
| Raqam bo'lim sarlavhasiga yoki qo'shni qatorga yozilgan | O'z qatoriga ko'chiriladi |
| Qatorlar siljigan yoki almashib qolgan | Joyiga qaytariladi |
| Bitta raqamda xato bor (nol tushib qolgan, raqamlar o'rni almashgan) | Barcha tengliklarga mos qiymat qo'yiladi |
| Hisobot ming so'mda emas, so'mda topshirilgan | Tashkilotning boshqa davrlari bilan solishtirib, ming so'mga keltiriladi |
| Bank balansning faqat bir qismini topshirgan | Keyingi chorak hisobotidan tiklanadi; imkoni bo'lmasa, ogohlantiriladi va balans ko'rsatkichlari hisoblanmaydi |

Sof foyda satri taxmin asosida almashtirilmaydi. Tushuntirib bo'lmagan nomuvofiqliklar "Raqamlar" bo'limida alohida ko'rsatiladi.

## Loyiha tuzilishi

| Fayl | Vazifasi |
|---|---|
| `app.py` | Sahifa: tanlov, sozlamalar, bo'limlar |
| `openinfo/config.py` | API manzillari, sohalar, chorak kodlari |
| `openinfo/client.py` | So'rovlar, sahifalash, cheklovda kutish |
| `openinfo/catalog.py` | Tashkilotlar ro'yxati, qidiruv, hisobotlarni topish |
| `openinfo/periods.py` | Hisobot davrini aniqlash |
| `openinfo/schemas.py` | Hisobot satrlari qaysi ko'rsatkichga to'g'ri kelishi |
| `openinfo/identities.py`, `repair.py` | Shakllardagi tengliklar va xatolarni tuzatish |
| `openinfo/history.py` | O'lchov birligi va chala balanslarni aniqlash |
| `openinfo/parser.py` | API javobini yagona ko'rinishga keltirish |
| `openinfo/service.py` | Taqqoslanadigan davrlarni yig'ish |
| `openinfo/market.py` | Bozordagi o'rin, ulush, mediana |
| `openinfo/analysis.py` | Koeffitsiyentlar, mo'ljallar, tarkib, foyda omillari |
| `openinfo/signals.py` | Signal qoidalari |
| `openinfo/narrative.py` | Matnli tahlil |
| `openinfo/i18n.py`, `locales/` | Uch tildagi matnlar, raqam va davr formatlari |
| `openinfo/view.py` | Tahlilni yig'ish: ikkala variant uchun umumiy |
| `web/` | HTML sayt: grafiklar, sahifa, uslub, skript va shrift (Fira Sans Condensed, OFL litsenziyasi) |
| `ui/` | Grafiklar, jadvallar, ranglar, Excel; logotip `ui/assets/` papkasida |
| `tools/` | Bozor bazasini yig'ish va jamlash, HTML saytni yig'ish |
| `tests/` | Testlar, mock API va haqiqiy xatoli hisobotlar namunasi |

Tez-tez o'zgartiriladigan joylar:

- **Matn yoki tarjima:** `openinfo/locales/*.txt`. Har satrda `kalit | o'zbekcha | русский | English`.
- **Koeffitsiyent va mo'ljal:** `openinfo/analysis.py` dagi `RATIOS`.
- **Signal chegarasi:** `openinfo/signals.py`.

## API haqida bilib qo'yish kerak

- Ro'yxat manzillari (`.../bank/annual/`) faqat umumiy ma'lumot beradi. Moliyaviy raqamlar `.../bank/annual/{id}/` manzilida.
- `search` parametri nom, tiker va STIR bo'yicha ishlaydi. `page_size` ko'pi bilan 500.
- So'rovlar soni cheklangan (`x-ratelimit-limit: 100`), shu sabab javoblar keshlanadi: ro'yxat 6 soat, hisobot 24 soat.
- `quarter_no`: `2` = I chorak, `5` = I yarim yillik, `7` = 9 oylik. Raqamlar yil boshidan jamlangan.
- `reporting_year` ishonchli emas: ba'zan unda topshirilgan sana turadi. Ilova davrni chorak kodi va e'lon sanasi bilan tekshiradi.
- Mikromoliya tashkilotlarining yillik va eski choraklik hisobotlari `bank` bo'limida.
- Summalar odatda ming so'mda, lekin ba'zi tashkilotlar so'mda topshiradi.
- Bank choraklik hisobotidagi "davr boshi" ustuni ko'pincha oldingi chorak oxiriga teng.

## Cheklovlar

- Avtomatik tuzatish hisobot ichidagi mantiqqa tayanadi. Muhim qaror oldidan raqamni asl hisobotdan tekshiring: havolasi sahifa pastida.
- Bozordagi o'rin faqat shu davr uchun hisobot topshirgan tashkilotlar orasida hisoblanadi.
- Koeffitsiyentlar davr oxiridagi qoldiqlarga nisbatan hisoblanadi; choraklik foyda yillik hisobga keltiriladi.
- "Yaxshi / O'rtacha / E'tibor talab" bahosi umumiy amaliyotdagi mo'ljallarga asoslangan, rasmiy me'yor emas.
- Tahlil axborot uchun, investitsiya tavsiyasi emas.

## Testlar

```bash
pip install -r requirements-dev.txt
python -m pytest                 # internetsiz, mock API bilan
python -m tests.live_check       # haqiqiy API bilan qisqa tekshiruv
```
