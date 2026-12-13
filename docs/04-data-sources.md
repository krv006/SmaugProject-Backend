# 04 · SQL ma'lumot manbalari

[← Oldingi: Rollar](03-roles-permissions.md) · [Mundarija](README.md) · [Keyingi: Fayl yuklash →](05-file-upload.md)

---

Admin PostgreSQL, MySQL/MariaDB yoki MSSQL bazasini forma orqali ulaydi. Tizim sxemani avtomatik o'qiydi, lekin **jadvallardagi ma'lumotni nusxalamaydi**: so'rovlar har doim manbaning o'zida bajariladi.

## Qo'llab-quvvatlanadigan drayverlar

| Baza | Python drayveri | SQLAlchemy URL | Eslatma |
|---|---|---|---|
| PostgreSQL 12+ | psycopg (v3) | `postgresql+psycopg://` | Sxemalar ro'yxati qo'llab-quvvatlanadi |
| MySQL 8 / MariaDB 10.5+ | PyMySQL | `mysql+pymysql://` | `utf8mb4` majburiy |
| MSSQL 2016+ | pyodbc + ODBC Driver 18 | `mssql+pyodbc://` | Docker image'ga driver o'rnatiladi; `TrustServerCertificate` sozlamasi bo'ladi |

## Ulanish formasi maydonlari

| Guruh | Maydonlar |
|---|---|
| Asosiy | Nomi (foydalanuvchiga ko'rinadi), baza turi |
| Ulanish | Host, port, baza nomi, foydalanuvchi, parol |
| SSL rejimi | o'chirilgan / talab qilinadi / sertifikatni tekshirish |
| SSH tunnel (ixtiyoriy) | host, port, user, kalit yoki parol |
| Kengaytirilgan | so'rov timeout (standart **60 s**), maksimal qatorlar (standart **10 000**), pool hajmi (standart **5**), faqat tanlangan sxemalar |

## Funksional talablar

1. **"Ulanishni tekshirish" tugmasi** 10 soniyada natija beradi: muvaffaqiyat yoki aniq xato matni (host topilmadi, parol noto'g'ri, port yopiq, SSL xatosi).
2. **Read-only tekshiruvi.** Saqlashdan oldin tizim ulangan foydalanuvchining yozish huquqlarini tekshiradi. Huquq bo'lsa, ogohlantirish chiqadi va read-only foydalanuvchi yaratish bo'yicha tayyor SQL ko'rsatiladi.
3. **Parolni shifrlash.** Parol va SSH kaliti metadata bazasida AES-256-GCM (Python `cryptography` kutubxonasi) bilan shifrlanadi. Kalit `.env` faylda turadi, API javobida parol hech qachon qaytarilmaydi.
4. **Sxema sinxronizatsiyasi.** Saqlangandan keyin va har soatda background job sxemalar, jadvallar, view'lar, ustunlar, ularning turlari, PK va FK'larni o'qiydi. O'chirilgan jadvallar `is_active=false` bo'ladi, bog'langan vizualizatsiyalar buzilmaydi.
5. **Ustun turini aniqlash.** Har bir ustunga semantik tur beriladi: `number`, `string`, `date`, `datetime`, `boolean`, `category`, `id`. Bu query builder va grafik tanlashda ishlatiladi.
6. **Filtr qiymatlarini skanerlash.** Kategoriya ustunlari uchun kuniga bir marta birinchi 1000 ta noyob qiymat keshlanadi. Natija dashboard filtrlarining dropdown'larida chiqadi.
7. **Data browser.** Analyst `manba → sxema → jadval` daraxtini ko'radi. Jadvalni bossa, birinchi 100 qator va ustunlar statistikasi (null %, min, max, noyob qiymatlar soni) chiqadi.
8. **Qo'lda sinxronlash** tugmasi bor, oxirgi sinxronizatsiya vaqti va holati ko'rsatiladi.

## Sinxronizatsiya jadvali

```mermaid
flowchart LR
    S[Manba saqlandi] --> J1[sync job]
    H[Har soat] --> J1
    J1 --> M[(db_tables /<br/>db_columns)]
    D[Har kuni] --> J2[scan job]
    J2 --> V[(cached_values<br/>1000 ta qiymat)]
```

## Tarmoq talabi

Ilova manba bazaga **to'g'ridan-to'g'ri** yeta olishi kerak. Shuning uchun MVP mijoz serverida o'rnatiladi. Ichki tarmoqqa bulutdan kirish uchun "agent" MVP'ga kirmaydi.

---

[← Oldingi: Rollar](03-roles-permissions.md) · [Mundarija](README.md) · [Keyingi: Fayl yuklash →](05-file-upload.md)
