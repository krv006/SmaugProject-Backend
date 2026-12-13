# 01 · Kirish va raqobatchilar

[← Mundarija](README.md) · [Keyingi: MVP doirasi →](02-scope.md)

---

## Kirish

MVP foydalanuvchiga 10 daqiqa ichida SQL bazaga yoki Excel faylga ulanib, savol berib, grafikli dashboard yig'ish imkonini beradi. Mahsulot web ilova bo'ladi (FastAPI + React + TypeScript), mijoz serverida Docker Compose orqali o'rnatiladi.

### Muammo

O'zbekistondagi o'rta kompaniyalar va bank bo'limlarida ma'lumot MSSQL, PostgreSQL, 1C va Excel fayllariga tarqalgan. Hisobotlar qo'lda Excel'da yig'iladi.

Global BI vositalari (Power BI, Domo) uchta muammodan biriga ega:

- bulutga bog'liq;
- foydalanuvchi boshiga qimmat;
- o'zbek tilida qo'llab-quvvatlash yo'q.

### Maqsadli birinchi foydalanuvchilar

- Ishlab chiqaruvchi va distribyutor kompaniyalar (savdo, ombor, xomashyo tannarxi)
- Bank va moliya tashkilotlarining tahlil bo'limlari (keyingi bosqich)

### MVP muvaffaqiyat mezoni

> Bitta real mijoz o'z ma'lumoti ustida kamida **1 ta dashboard**'ni **4 hafta** davomida **har hafta** ochib turadi.

---

## Raqobatchilar tahlili

MVP Metabase'ning soddaligini, Superset'ning SQL xavfsizlik sozlamalarini va Domo'ning fayl yuklash tajribasini oladi. Domo'ning ETL, AI va 1000+ konnektori MVP'ga kirmaydi.

| Mahsulot | Kuchli tomoni | Biz nimani olamiz | Nimani olmaymiz |
|---|---|---|---|
| [Metabase](https://www.metabase.com/docs/latest/questions/query-builder/editor) | SQL bilmaydiganlar uchun vizual query builder: Data → Filter → Summarize → Visualize | Vizual so'rov qurish oqimi, guruhlash turiga qarab grafikni avtomatik tanlash, sxema sinxronizatsiyasi | Models, Metrics, X-ray, pullik embedding |
| [Apache Superset](https://superset.apache.org/docs/faq) | Kuchli SQL Lab, ko'p grafik turi, baza darajasidagi xavfsizlik sozlamalari | Baza bo'yicha sozlamalar: DML ruxsati, qatorlar limiti, timeout | 40+ grafik turi, Jinja shablonlar, Celery'ga bog'liq murakkablik |
| [Domo](https://domo.com/features) | 1000+ konnektor, Magic ETL, Beast Mode formulalari, AI agentlar | Excel/CSV yuklash tajribasi, hisoblangan maydonlar g'oyasi (keyingi bosqich) | Magic ETL, AI, App Studio, bulutga bog'liqlik |
| Redash | Oddiy SQL + grafik + dashboard | Minimal oqim: so'rov → vizualizatsiya → dashboard | Ko'p ma'lumot manbalari, alertlar |
| Power BI | Korporativ standart, Excel bilan integratsiya | Dashboard filtrlari tajribasi | Desktop ilova, DAX, Microsoft ekotizimi |

### Asosiy saboqlar

1. **Sxemani sinxronlash, ma'lumotni nusxalamaslik.** Metabase to'liq jadvallarni saqlamaydi: faqat metadata, namunaviy qiymatlar va statistikani saqlaydi. Standart holatda har soatda yengil sinxronizatsiya va kuniga bir marta qiymatlarni skanerlash bajariladi ([manba](https://www.metabase.com/docs/latest/databases/sync-scan)). Biz ham shunday qilamiz.
2. **Filtr qiymatlari keshlanadi.** Metabase har bir ustun uchun birinchi 1000 ta noyob qiymatni oladi ([manba](https://www.metabase.com/docs/latest/troubleshooting-guide/sync-fingerprint-scan.md)). MVP'da ham shu limit.
3. **Xavfsizlik baza darajasida sozlanadi.** Superset'da har bir baza uchun DML'ga ruxsat alohida yoqiladi, natijalar `SQL_MAX_ROW` bilan cheklanadi ([manba](https://docs.preset.io/v1/docs/step-3-optional-settings)). Bizda DML umuman taqiqlanadi.
4. **On-prem — bizning ustunligimiz.** Domo ichki tarmoqdagi ma'lumotni Workbench nomli Windows ilovasi orqali o'z bulutiga yuboradi. Bizning ilova esa mijoz serverining ichida ishlaydi.

---

[← Mundarija](README.md) · [Keyingi: MVP doirasi →](02-scope.md)
