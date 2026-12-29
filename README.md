# openinfo.uz: tashkilotning moliyaviy tahlili

[openinfo.uz](https://openinfo.uz) saytida e'lon qilingan hisobotlar asosida bitta tashkilotni tahlil qiladigan veb-ilova. Tashkilotni tanlaysiz, ilova uning hisobotlarini API orqali oladi va grafiklar, koeffitsiyentlar hamda o'zbekcha xulosa matnini ko'rsatadi. Ma'lumotlar bazasi kerak emas.

![Dashboard](docs/dashboard.png)

*Rasmdagi "Namuna Bank" sinov uchun to'qilgan, haqiqiy tashkilot emas.*

## Imkoniyatlar

- **Tanlov:** banklar, sug'urta, aksiyadorlik jamiyatlari, mikromoliya; nomi, birja tikeri yoki STIR bo'yicha qidirish.
- **Yillik tahlil:** oxirgi 2 yoki 3 yil.
- **Choraklik tahlil:** tanlangan davr o'tgan yilning xuddi shu davri bilan solishtiriladi.
- **Dashboard:** asosiy ko'rsatkichlar, natijalar dinamikasi, sof foyda nima hisobiga o'zgargani, balans tarkibi, koeffitsiyentlar.
- **Matnli xulosa:** kuchli tomonlar va e'tibor talab qiladigan jihatlar.
- **Ma'lumot sifati tekshiruvi:** hisobotning o'zidagi nomuvofiqliklar haqida ogohlantiradi.
- **Excel:** natijani besh varaqli faylga yuklab olish.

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

## Loyiha tuzilishi

| Fayl | Vazifasi |
|---|---|
| `app.py` | Sahifa: tanlov, kesh va bloklarni joylashtirish |
| `openinfo/config.py` | API manzillari, sohalar, chorak kodlari |
| `openinfo/client.py` | So'rovlar, sahifalash, cheklovda kutish |
| `openinfo/catalog.py` | Tashkilotlar ro'yxati, qidiruv, hisobotlarni topish |
| `openinfo/periods.py` | Hisobot davrini aniqlash |
| `openinfo/schemas.py` | Hisobot satrlari qaysi ko'rsatkichga to'g'ri kelishi |
| `openinfo/parser.py` | API javobini yagona ko'rinishga keltirish |
| `openinfo/service.py` | Taqqoslanadigan davrlarni yig'ish |
| `openinfo/analysis.py` | Koeffitsiyentlar, mo'ljallar, foyda omillari, sifat tekshiruvi |
| `openinfo/narrative.py` | O'zbekcha xulosa matnlari (qoidalar asosida) |
| `ui/` | Grafiklar, jadvallar, uslub, Excel |
| `tests/` | Testlar va mahalliy mock API |

Koeffitsiyent qo'shish yoki mo'ljalni o'zgartirish uchun `openinfo/analysis.py`, matn iboralari uchun `openinfo/narrative.py` faylini tahrirlang.

## API haqida bilib qo'yish kerak

- Ro'yxat manzillari (`.../bank/annual/`) faqat umumiy ma'lumot beradi. Moliyaviy raqamlar `.../bank/annual/{id}/` manzilida.
- `search` parametri nom, tiker va STIR bo'yicha ishlaydi. `page_size` ko'pi bilan 500.
- So'rovlar soni cheklangan (`x-ratelimit-limit: 100`), shu sabab javoblar keshlanadi: ro'yxat 6 soat, hisobot 24 soat.
- `quarter_no`: `2` = I chorak, `5` = I yarim yillik, `7` = 9 oylik. Raqamlar yil boshidan jamlangan.
- `reporting_year` ishonchli emas: ba'zan unda topshirilgan sana turadi. Ilova davrni chorak kodi va e'lon sanasi bilan tekshiradi.
- Mikromoliya tashkilotlarining yillik va eski choraklik hisobotlari `bank` bo'limida.
- Summalar ming so'mda.

## Cheklovlar

- Raqamlar tashkilot e'lon qilganidek olinadi. Topilgan nomuvofiqliklar ko'rsatiladi, lekin tuzatilmaydi.
- Koeffitsiyentlar davr oxiridagi qoldiqlarga nisbatan hisoblanadi; choraklik foyda yillik hisobga keltiriladi.
- "Yaxshi / O'rtacha / E'tibor talab" bahosi umumiy amaliyotdagi mo'ljallarga asoslangan, rasmiy me'yor emas.
- Tahlil axborot uchun, investitsiya tavsiyasi emas.

## Testlar

```bash
pip install -r requirements-dev.txt
python -m pytest                 # internetsiz, mock API bilan
python -m tests.live_check       # haqiqiy API bilan qisqa tekshiruv
```
