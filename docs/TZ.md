# TZ: BI platforma MVP — SQL, fayllar va vizualizatsiya

> **Sana:** 2026-12-13 · **Muallif:** Kamron Rustamov · **Asl hujjat:** [claude.ai artifact](https://claude.ai/artifact/4ZBdatwbmqGBik33u9yhgG)

[← Mundarija](README.md) · Bu fayl TZ'ning to'liq, bitta faylli nusxasi. Bo'limlarga ajratilgan variant: [README.md](README.md) · Davomi (2-qism): [TZ-v2.md](TZ-v2.md)

---

## Kirish

MVP foydalanuvchiga 10 daqiqa ichida SQL bazaga yoki Excel faylga ulanib, savol berib, grafikli dashboard yig'ish imkonini beradi. Mahsulot web ilova bo'ladi (FastAPI + React + TypeScript), mijoz serverida Docker Compose orqali o'rnatiladi.

**Muammo.** O'zbekistondagi o'rta kompaniyalar va bank bo'limlarida ma'lumot MSSQL, PostgreSQL, 1C va Excel fayllariga tarqalgan. Hisobotlar qo'lda Excel'da yig'iladi. Global BI vositalari (Power BI, Domo) yo bulutga bog'liq, yo foydalanuvchi boshiga qimmat, yo o'zbek tilida qo'llab-quvvatlash yo'q.

**Maqsadli birinchi foydalanuvchilar:**

- Ishlab chiqaruvchi va distribyutor kompaniyalar (savdo, ombor, xomashyo tannarxi)
- Bank va moliya tashkilotlarining tahlil bo'limlari (keyingi bosqich)

**MVP muvaffaqiyat mezoni:** bitta real mijoz o'z ma'lumoti ustida kamida 1 ta dashboard'ni 4 hafta davomida har hafta ochib turadi.

## Raqobatchilar tahlili

MVP Metabase'ning soddaligini, Superset'ning SQL xavfsizlik sozlamalarini va Domo'ning fayl yuklash tajribasini oladi. Domo'ning ETL, AI va 1000+ konnektori MVP'ga kirmaydi.

| Mahsulot | Kuchli tomoni | Biz nimani olamiz | Nimani olmaymiz |
|---|---|---|---|
| [Metabase](https://www.metabase.com/docs/latest/questions/query-builder/editor) | SQL bilmaydiganlar uchun vizual query builder: Data → Filter → Summarize → Visualize | Vizual so'rov qurish oqimi, guruhlash turiga qarab grafikni avtomatik tanlash, sxema sinxronizatsiyasi | Models, Metrics, X-ray, pullik embedding |
| [Apache Superset](https://superset.apache.org/docs/faq) | Kuchli SQL Lab, ko'p grafik turi, baza darajasidagi xavfsizlik sozlamalari | Baza bo'yicha sozlamalar: DML ruxsati, qatorlar limiti, timeout | 40+ grafik turi, Jinja shablonlar, Celery'ga bog'liq murakkablik |
| [Domo](https://domo.com/features) | 1000+ konnektor, Magic ETL, Beast Mode formulalari, AI agentlar | Excel/CSV yuklash tajribasi, hisoblangan maydonlar g'oyasi (keyingi bosqich) | Magic ETL, AI, App Studio, bulutga bog'liqlik |
| Redash | Oddiy SQL + grafik + dashboard | Minimal oqim: so'rov → vizualizatsiya → dashboard | Ko'p ma'lumot manbalari, alertlar |
| Power BI | Korporativ standart, Excel bilan integratsiya | Dashboard filtrlari tajribasi | Desktop ilova, DAX, Microsoft ekotizimi |

**Asosiy saboqlar:**

- **Metabase sxemani sinxronlaydi, lekin to'liq jadvallarni saqlamaydi.** U faqat metadata, namunaviy qiymatlar va statistikani saqlaydi. Standart holatda har soatda yengil sinxronizatsiya va kuniga bir marta qiymatlarni skanerlash bajariladi ([manba](https://www.metabase.com/docs/latest/databases/sync-scan)). Biz ham shunday qilamiz.
- **Filtr dropdown'lari uchun qiymatlar keshlanadi.** Metabase har bir ustun uchun birinchi 1000 ta noyob qiymatni oladi ([manba](https://www.metabase.com/docs/latest/troubleshooting-guide/sync-fingerprint-scan.md)). MVP'da ham shu limit.
- **Xavfsizlik baza darajasida sozlanadi.** Superset'da har bir baza uchun DML'ga ruxsat alohida yoqiladi, natijalar SQL_MAX_ROW bilan cheklanadi ([manba](https://docs.preset.io/v1/docs/step-3-optional-settings)). Bizda DML umuman taqiqlanadi.
- **On-prem ma'lumotni bulutga olib chiqish Domo'ning zaif joyi.** Domo ichki tarmoqdagi ma'lumotni Workbench nomli Windows ilovasi orqali o'z bulutiga yuboradi. Bizning ilova esa mijoz serverining ichida ishlaydi.

## MVP doirasi

MVP jadvaldagi "MVP ichida" ustuni bilan cheklanadi. Qolgan hamma narsa birinchi mijozning talabi bo'yicha keyingi bosqichlarga o'tadi.

| Modul | MVP ichida | MVP'dan keyin |
|---|---|---|
| Ma'lumot manbalari | PostgreSQL, MySQL/MariaDB, MSSQL | Oracle, ClickHouse, 1C (OData), Google Sheets, REST API |
| Fayllar | CSV, XLSX, XLS, 200 MB gacha | Parquet, JSON, fayl versiyalari, papkani kuzatish |
| So'rovlar | SQL muharriri, vizual query builder (filtr, guruhlash, agregat, saralash, limit) | Join'lar builder'da, hisoblangan maydonlar, SQL parametrlari |
| Vizualizatsiya | Jadval, bar, line, area, pie, KPI raqam, pivot jadval | Xarita, funnel, combo, scatter, heatmap |
| Dashboard | Grid layout, kartalar, matn bloki, global sana va qiymat filtrlari, avto-yangilanish | Drill-down, embed, public link, PDF eksport |
| Foydalanuvchilar | Login, 3 ta rol, kolleksiyalar bo'yicha ruxsatlar | SSO/LDAP, row-level security, audit UI |
| Avtomatlashtirish | Kesh va jadval bo'yicha yangilash | Telegram/email hisobotlar, alertlar |
| Til | O'zbek (lotin), rus, ingliz | — |

**MVP'ga aniq kirmaydi:** ETL/transformatsiya quruvchi, AI yordamchi, real-vaqt streaming, multi-tenant SaaS, mobil ilova.

## Foydalanuvchilar, rollar va ruxsatlar

Tizimda uchta global rol bor, kontentga kirish esa kolleksiyalar (papkalar) orqali boshqariladi. Bu model Metabase'dagi kolleksiya ruxsatlariga o'xshaydi va MVP uchun yetarli.

| Harakat | Admin | Analyst | Viewer |
|---|---|---|---|
| Ma'lumot manbasi qo'shish, tahrirlash, o'chirish | Ha | Yo'q | Yo'q |
| Fayl yuklash | Ha | Ha | Yo'q |
| SQL muharririda so'rov yozish | Ha | Ha (ruxsat berilgan manbalarda) | Yo'q |
| Vizual query builder | Ha | Ha | Yo'q |
| Vizualizatsiya va dashboard yaratish | Ha | Ha | Yo'q |
| Dashboard ko'rish va filtrlash | Ha | Ha | Ha (ruxsat berilgan kolleksiyada) |
| Foydalanuvchi va rollarni boshqarish | Ha | Yo'q | Yo'q |
| Tizim sozlamalari, audit log | Ha | Yo'q | Yo'q |

**Kolleksiya ruxsatlari:** har bir kolleksiya uchun guruhga view yoki edit beriladi. So'rov, vizualizatsiya va dashboard bitta kolleksiyaga tegishli bo'ladi.

**Ma'lumot manbasi ruxsatlari:** Admin har bir guruhga manba bo'yicha none, query_builder yoki sql darajasini beradi. Viewer manbaga to'g'ridan-to'g'ri kirmaydi, faqat saqlangan vizualizatsiyalar natijasini ko'radi.

**Birinchi ishga tushirish:** o'rnatishdan keyin birinchi ochilishda setup sahifasi chiqadi va birinchi Admin yaratiladi.

## SQL ma'lumot manbalari

Admin PostgreSQL, MySQL/MariaDB yoki MSSQL bazasini forma orqali ulaydi. Tizim sxemani avtomatik o'qiydi, lekin jadvallardagi ma'lumotni nusxalamaydi: so'rovlar har doim manbaning o'zida bajariladi.

### Qo'llab-quvvatlanadigan drayverlar

| Baza | Python drayveri | SQLAlchemy URL | Eslatma |
|---|---|---|---|
| PostgreSQL 12+ | psycopg (v3) | postgresql+psycopg:// | Sxemalar ro'yxati qo'llab-quvvatlanadi |
| MySQL 8 / MariaDB 10.5+ | PyMySQL | mysql+pymysql:// | utf8mb4 majburiy |
| MSSQL 2016+ | pyodbc + ODBC Driver 18 | mssql+pyodbc:// | Docker image'ga driver o'rnatiladi; TrustServerCertificate sozlamasi bo'ladi |

### Ulanish formasi maydonlari

- Nomi (foydalanuvchiga ko'rinadi), baza turi
- Host, port, baza nomi, foydalanuvchi, parol
- SSL rejimi: o'chirilgan / talab qilinadi / sertifikatni tekshirish
- Ixtiyoriy: SSH tunnel (host, port, user, kalit yoki parol)
- Kengaytirilgan: so'rov timeout (standart 60 s), maksimal qatorlar (standart 10 000), ulanishlar pool hajmi (standart 5), faqat tanlangan sxemalar

### Funksional talablar

1. **"Ulanishni tekshirish" tugmasi** 10 soniyada natija beradi: muvaffaqiyat yoki aniq xato matni (host topilmadi, parol noto'g'ri, port yopiq, SSL xatosi).
2. **Read-only tekshiruvi.** Saqlashdan oldin tizim ulangan foydalanuvchining yozish huquqlarini tekshiradi. Huquq bo'lsa, ogohlantirish chiqadi va read-only foydalanuvchi yaratish bo'yicha tayyor SQL ko'rsatiladi.
3. **Parolni shifrlash.** Parol va SSH kaliti metadata bazasida AES-256-GCM (Python cryptography kutubxonasi) bilan shifrlanadi. Kalit .env faylda turadi, API javobida parol hech qachon qaytarilmaydi.
4. **Sxema sinxronizatsiyasi.** Saqlangandan keyin va har soatda background job sxemalar, jadvallar, view'lar, ustunlar, ularning turlari, PK va FK'larni o'qiydi. O'chirilgan jadvallar is_active=false bo'ladi, bog'langan vizualizatsiyalar buzilmaydi.
5. **Ustun turini aniqlash.** Har bir ustunga semantik tur beriladi: number, string, date, datetime, boolean, category, id. Bu query builder va grafik tanlashda ishlatiladi.
6. **Filtr qiymatlarini skanerlash.** Kategoriya ustunlari uchun kuniga bir marta birinchi 1000 ta noyob qiymat keshlanadi. Natija dashboard filtrlarining dropdown'larida chiqadi.
7. **Data browser.** Analyst manba → sxema → jadval daraxtini ko'radi. Jadvalni bossa, birinchi 100 qator va ustunlar statistikasi (null %, min, max, noyob qiymatlar soni) chiqadi.
8. **Qo'lda sinxronlash** tugmasi bor, oxirgi sinxronizatsiya vaqti va holati ko'rsatiladi.

### Tarmoq talabi

Ilova manba bazaga to'g'ridan-to'g'ri yeta olishi kerak. Shuning uchun MVP mijoz serverida o'rnatiladi. Ichki tarmoqqa bulutdan kirish uchun "agent" MVP'ga kirmaydi.

## Fayl yuklash (Excel, CSV)

Yuklangan har bir fayl DuckDB jadvaliga aylanadi va oddiy SQL manba kabi ishlatiladi: query builder, SQL muharriri va grafiklar unda bir xil ishlaydi. Barcha fayllar bitta ichki "Yuklangan fayllar" manbasida turadi.

### Yuklash oqimi

1. **Yuklash.** Drag-and-drop yoki fayl tanlash. Qabul qilinadi: .csv, .tsv, .xlsx, .xls. Maksimal hajm 200 MB (sozlanadi). Katta fayl bo'laklab (chunked) yuklanadi, progress bar ko'rsatiladi.
2. **Varaq tanlash.** Excel'da bir nechta varaq bo'lsa, ro'yxat chiqadi. Har bir tanlangan varaq alohida jadval bo'ladi.
3. **Preview va sozlash.** Birinchi 100 qator ko'rsatiladi. Foydalanuvchi quyidagilarni o'zgartira oladi:
   - sarlavha qatori raqami (standart 1) va o'tkazib yuboriladigan qatorlar soni
   - CSV uchun ajratgich (, ; \t |, avtomatik aniqlanadi) va kodirovka (UTF-8, CP1251, avtomatik aniqlanadi)
   - har bir ustunning nomi va turi: son, matn, sana, sana-vaqt, mantiqiy
   - sana formati (DD.MM.YYYY, YYYY-MM-DD, MM/DD/YYYY)
   - ustunni import qilmaslik

4. **Import.** Background job faylni DuckDB jadvaliga yozadi. Turga mos kelmagan qiymatlar NULL bo'ladi va hisobotda "X ta qiymat o'qilmadi" deb ko'rsatiladi.
5. **Natija.** Jadval nomi, qatorlar soni, ustunlar va ogohlantirishlar ko'rsatiladi. "So'rov yaratish" tugmasi darhol query builder'ni ochadi.

### Tozalash qoidalari (avtomatik)

- Ustun nomlari snake_case'ga o'tkaziladi, takrorlanganlariga _2 qo'shiladi, bo'shlariga column_N nomi beriladi
- Butunlay bo'sh qatorlar va ustunlar o'chiriladi
- Birlashtirilgan (merged) kataklar yuqoridagi qiymat bilan to'ldiriladi
- Excel'dagi formulalar emas, hisoblangan qiymatlar olinadi
- Sonlardagi bo'shliq va vergul ajratgichlar (1 250 000,50) to'g'ri o'qiladi
- Excel seriya sanalari (masalan 45291) sanaga aylantiriladi

### Faylni yangilash

- **Almashtirish:** yangi fayl eski jadvalni to'liq almashtiradi. Ustunlar mos kelsa, unga bog'langan grafiklar ishlashda davom etadi.
- **Qo'shish (append):** yangi qatorlar oxiriga qo'shiladi. Ustunlar tarkibi mos kelishi shart.
- Ustunlar mos kelmasa, farq ko'rsatiladi va import to'xtatiladi.

### Saqlash

- Asl fayl storage/uploads/{dataset_id}/ papkasida saqlanadi
- DuckDB fayli storage/duckdb/files.duckdb
- Jadval o'chirilsa, asl fayl ham o'chiriladi, bog'langan vizualizatsiyalar "manba topilmadi" holatiga o'tadi

### Texnik eslatma

DuckDB bitta jarayonda yozishni qo'llab-quvvatlaydi. Shuning uchun importlarni faqat worker bajaradi, API esa faylni read-only rejimda ochadi.

## So'rovlar: SQL muharriri va vizual query builder

So'rov yaratishning ikki yo'li bor: SQL bilmaydiganlar uchun vizual query builder va analitiklar uchun SQL muharriri. Ikkalasi ham saqlanadigan "So'rov" (Question) obyektini yaratadi, unga keyin vizualizatsiya ulanadi.

### Vizual query builder

Oqim Metabase'dagi kabi ketma-ket bloklardan iborat ([manba](https://www.metabase.com/docs/latest/getting-started/ask-a-question)):

1. **Ma'lumot:** manba va jadval (yoki yuklangan fayl, yoki saqlangan so'rov) tanlanadi.
2. **Filtr:** ustun + operator + qiymat. Operatorlar turga qarab: son uchun =, ≠, >, <, oraliq, bo'sh; matn uchun teng, ichida bor, bilan boshlanadi, ro'yxatda; sana uchun oxirgi N kun/oy, bu oy, bu yil, oraliq. Filtrlar AND bilan birlashadi, MVP'da OR guruhi bitta daraja.
3. **Agregatsiya:** count, count distinct, sum, avg, min, max, median. Bir nechta agregat bir vaqtda bo'lishi mumkin.
4. **Guruhlash:** bir yoki ikkita ustun. Sana ustunlari uchun qadam tanlanadi: kun, hafta, oy, chorak, yil.
5. **Saralash va limit:** istalgan ustun yoki agregat bo'yicha, limit 1–10 000.
6. **Natija:** "Bajarish" bosilganda natija jadval yoki avtomatik tanlangan grafikda chiqadi.

**Texnik talab:** builder holati JSON (query_spec) sifatida saqlanadi. Backend uni SQLAlchemy Core orqali manbaning dialektiga mos SQL'ga kompilyatsiya qiladi. Foydalanuvchi "SQL'ni ko'rish" tugmasi bilan hosil bo'lgan SQL'ni ko'radi va uni SQL muharririga o'tkaza oladi (teskari yo'nalishda emas).

### SQL muharriri

- Monaco Editor: sintaksis rang berish, jadval va ustun nomlarini avto-to'ldirish (sinxronlangan sxemadan), Ctrl+Enter bilan bajarish
- Chap panelda sxema daraxti, ustunni bosish uni kursor joyiga qo'yadi
- Faqat belgilangan qismni bajarish
- Natija pastda jadvalda, bajarilish vaqti va qatorlar soni bilan
- Uzoq so'rovni "To'xtatish" tugmasi
- So'rovlar tarixi (foydalanuvchi bo'yicha oxirgi 100 ta)

### Bajarilish qoidalari (ikkala yo'l uchun)

- **Faqat o'qish.** SQL sqlglot bilan tahlil qilinadi. SELECT va WITH ... SELECT dan boshqa har qanday buyruq (INSERT, UPDATE, DELETE, DROP, ALTER, CREATE, EXEC, GRANT) rad etiladi. Bu read-only baza foydalanuvchisiga qo'shimcha himoya, uning o'rnini bosmaydi.
- **Bitta buyruq.** ; bilan bir nechta buyruq yuborish taqiqlanadi.
- **Qatorlar limiti.** Natijaga avtomatik limit qo'shiladi (manba sozlamasi, standart 10 000).
- **Timeout.** Manba sozlamasidagi vaqtdan oshsa, so'rov bazada bekor qilinadi.
- **Kesh.** Bir xil SQL + manba natijasi Redis'da saqlanadi (standart 10 daqiqa, vizualizatsiya bo'yicha sozlanadi).
- **Log.** Har bir so'rov query_executions jadvaliga yoziladi: kim, qachon, qaysi manba, davomiyligi, qatorlar soni, xato.

## Vizualizatsiya va dashboardlar

Har bir saqlangan so'rov bitta vizualizatsiyaga ega bo'ladi, dashboard esa shu vizualizatsiyalardan yig'iladi. Grafiklar ECharts bilan chiziladi.

### Grafik turlari

| Tur | Qachon ishlatiladi | Talab qilinadigan maydonlar |
|---|---|---|
| Jadval | Har doim, standart ko'rinish | — |
| KPI raqam | Bitta qiymat (jami savdo) | 1 son; ixtiyoriy: oldingi davr bilan solishtirish % |
| Bar (vertikal / gorizontal) | Kategoriyalarni solishtirish | X: kategoriya, Y: 1+ son |
| Stacked bar | Qismlar yig'indisi kategoriya bo'yicha | X, Y, seriya ustuni |
| Line | Vaqt bo'yicha o'zgarish | X: sana, Y: 1+ son |
| Area | Vaqt bo'yicha hajm | X: sana, Y: son |
| Pie / donut | Butunning qismlari, 7 tagacha bo'lak | Kategoriya, son |
| Pivot jadval | Ikki o'lchovli jamlanma | Qator, ustun, qiymat |

### Grafikni avtomatik tanlash

Natija kelganda tizim standart turni tanlaydi, foydalanuvchi uni o'zgartira oladi:

- 1 qator va 1 son ustun → KPI raqam
- sana bo'yicha guruhlangan → line
- kategoriya bo'yicha guruhlangan → bar
- boshqa holatlar → jadval

### Sozlamalar paneli

- X/Y o'qlariga ustunlarni biriktirish, seriya bo'yicha ajratish
- O'q nomlari, legenda (ko'rsatish/yashirish, joyi)
- Son formati: ming ajratgich, kasr soni, prefiks/suffiks (so'm, $, %), qisqartirish (1,2 mln)
- Ranglar: standart palitra, seriyaga qo'lda rang
- Jadval uchun: ustunlar tartibi, yashirish, shartli rang (qiymat > X bo'lsa qizil)

### Dashboard

- **Layout:** 12 ustunli grid (react-grid-layout). Kartalarni sudrab joylashtirish va o'lchamini o'zgartirish mumkin.
- **Karta turlari:** vizualizatsiya, matn/sarlavha bloki (markdown).
- **Global filtrlar:** sana oralig'i, kategoriya (dropdown, keshlangan qiymatlardan), son oralig'i. Har bir filtr qaysi kartalarning qaysi ustuniga ulanishini muharrir tanlaydi.
- **Filtr holati URL'da saqlanadi**, havolani ulashganda filtrlar ham o'tadi.
- **Avto-yangilanish:** o'chirilgan / 1 / 5 / 15 / 60 daqiqa.
- **Rejimlar:** ko'rish va tahrirlash. Tahrirlash faqat edit ruxsati borlarga.
- **Yuklanish:** har bir karta alohida va parallel yuklanadi, xato bo'lsa faqat o'sha karta xato ko'rsatadi.
- **Eksport:** karta natijasini CSV yoki XLSX'ga yuklab olish. PDF MVP'dan keyin.

### Kolleksiyalar

So'rovlar va dashboardlar kolleksiyalarda (papkalarda) saqlanadi. Har bir foydalanuvchida shaxsiy kolleksiya bor. Qidiruv nomi bo'yicha ishlaydi.

## Arxitektura va texnologik stack

Ilova modulli monolit: bitta FastAPI backend, bitta worker va React frontend. Mikroservislar MVP uchun ortiqcha murakkablik.

```mermaid
flowchart TD
    BR["Brauzer<br/>React + TypeScript, ECharts, Monaco"]
    NG["nginx<br/>HTTPS, frontend fayllari, /api proksi"]

    subgraph compose [Docker Compose]
        API["api (FastAPI)<br/>auth, ruxsat, so'rov bajarish"]
        RD["Redis<br/>navbat va natija keshi"]
        WK["worker + scheduler (RQ)<br/>sync, scan, fayl importi"]
        PG[("PostgreSQL<br/>metadata bazasi")]
        DK[("DuckDB + storage<br/>yuklangan fayllar")]
    end

    subgraph client [Mijoz tarmog'i · read-only]
        CDB[("Mijoz bazalari<br/>PostgreSQL, MySQL, MSSQL")]
    end

    BR --> NG --> API
    API --> RD --> WK
    API --> PG
    API --> DK
    API -.-> CDB
    WK --> PG
    WK --> DK
    WK -.-> CDB
```

API so'rovlarni mijoz bazalarida va DuckDB'da bajaradi, uzoq vazifalarni Redis navbati orqali worker'ga beradi. Mijoz bazalari (punktir chiziqli) Docker Compose'dan tashqarida, mijozning tarmog'ida turadi.

### Stack

| Qatlam | Texnologiya | Izoh |
|---|---|---|
| Backend | Python 3.12, FastAPI, Pydantic v2, uvicorn | Sinxron drayverlar ishlatiladigan endpoint'lar def bilan yoziladi, async def emas |
| ORM va migratsiya | SQLAlchemy 2.0, Alembic | Metadata bazasi uchun ORM, manbalar uchun SQLAlchemy Core |
| SQL tahlili | sqlglot | SELECT tekshiruvi, LIMIT qo'shish, dialektlar orasida tarjima |
| Fayllar | DuckDB, openpyxl, xlrd, charset-normalizer | Excel/CSV o'qish va saqlash |
| Navbat | Redis 7 + RQ, rq-scheduler | Celery MVP uchun ortiqcha |
| Frontend | Vite, React 18, TypeScript (strict) | Next.js kerak emas: SSR va SEO talab qilinmaydi |
| Server state | TanStack Query | Kesh, qayta so'rash, loading holatlari |
| Jadvallar | TanStack Table + virtualizatsiya | 10 000 qatorgacha silliq ko'rsatish |
| Grafiklar | Apache ECharts (echarts-for-react) | Apache 2.0 litsenziya |
| SQL muharriri | Monaco Editor | Avto-to'ldirish sxemadan |
| Dashboard grid | react-grid-layout | Sudrash va o'lcham o'zgartirish |
| UI | Mantine yoki shadcn/ui + Tailwind | Tayyor komponentlar |
| Formalar | React Hook Form + Zod |  |
| API client | orval (OpenAPI → TS) | Backend tiplari frontend'ga avtomatik |
| i18n | react-i18next | uz, ru, en |

### Papka tuzilishi

```
backend/app/
  core/          # config, security, db session
  auth/  users/  collections/
  datasources/   # ulanishlar, sync, drayverlar
  files/         # yuklash, parse, DuckDB import
  query/         # query_spec → SQL, validator, executor, kesh
  questions/  dashboards/
  jobs/          # RQ vazifalari
frontend/src/
  api/           # orval generatsiyasi
  features/      # datasources, files, query, dashboards, admin
  components/  i18n/
```

## Metadata bazasi modeli

Ilovaning o'z ma'lumotlari PostgreSQL'da saqlanadi, migratsiyalar Alembic bilan boshqariladi. Har bir jadvalda id (UUID), created_at, updated_at bor. Kelajakdagi multi-tenant uchun asosiy jadvallarda org_id birinchi kundanoq turadi.

| Jadval | Asosiy maydonlar | Vazifasi |
|---|---|---|
| organizations | name, settings (JSONB) | Tashkilot. MVP'da bitta yozuv |
| users | org_id, email, password_hash, full_name, role (admin/analyst/viewer), locale, is_active, last_login_at | Foydalanuvchilar |
| groups, group_members | name; group_id, user_id | Ruxsat guruhlari |
| data_sources | org_id, name, engine (postgres/mysql/mssql/files), host, port, database, username, secret_encrypted, options (JSONB: ssl, ssh, timeout, max_rows, schemas), sync_status, last_synced_at | Ulanishlar |
| datasource_permissions | data_source_id, group_id, level (none/query_builder/sql) | Manba ruxsatlari |
| db_tables | data_source_id, schema, name, type (table/view), row_estimate, is_active | Sinxronlangan jadvallar |
| db_columns | table_id, name, db_type, semantic_type, is_pk, fk_column_id, position, stats (JSONB), cached_values (JSONB) | Ustunlar va statistika |
| uploaded_files | data_source_id, table_id, original_name, storage_path, size_bytes, file_type, sheet, import_options (JSONB), status, row_count, warnings (JSONB), uploaded_by | Yuklangan fayllar |
| collections, collection_permissions | name, parent_id, owner_id; collection_id, group_id, level (view/edit) | Papkalar va ruxsatlar |
| questions | collection_id, name, description, data_source_id, mode (builder/sql), query_spec (JSONB), sql_text, viz_type, viz_settings (JSONB), cache_ttl, created_by | Saqlangan so'rov + vizualizatsiya |
| dashboards | collection_id, name, description, filters (JSONB), refresh_interval, created_by | Dashboardlar |
| dashboard_cards | dashboard_id, question_id (null bo'lishi mumkin), card_type (viz/text), text, layout (JSONB: x, y, w, h), filter_mappings (JSONB) | Dashboard kartalari |
| query_executions | user_id, data_source_id, question_id, sql_hash, status, duration_ms, row_count, error, started_at | So'rovlar logi |
| jobs | type (sync/scan/import), target_id, status, progress, error, started_at, finished_at | Background vazifalar holati |
| audit_log | user_id, action, entity_type, entity_id, details (JSONB), ip | Muhim harakatlar logi |

**Indekslar:** questions(collection_id), dashboard_cards(dashboard_id), db_columns(table_id), query_executions(started_at), audit_log(created_at).

## API endpointlar

REST API /api/v1 prefiksi bilan ishlaydi. FastAPI avtomatik OpenAPI sxemasini chiqaradi, frontend uchun TypeScript client orval bilan generatsiya qilinadi. Uzoq jarayonlar 202 Accepted va job_id qaytaradi, holati /jobs/{id} orqali so'raladi.

| Metod | Yo'l | Vazifasi | Rol |
|---|---|---|---|
| POST | /auth/login | Login, access + refresh token | Hamma |
| POST | /auth/refresh, /auth/logout | Token yangilash, chiqish | Hamma |
| GET | /me | Joriy foydalanuvchi | Hamma |
| GET, POST, PATCH, DELETE | /users, /groups | Foydalanuvchi va guruhlar | Admin |
| GET, POST | /data-sources | Manbalar ro'yxati, yangi manba | Admin (POST) |
| GET, PATCH, DELETE | /data-sources/{id} | Manbani ko'rish, tahrirlash, o'chirish | Admin |
| POST | /data-sources/test | Saqlamasdan ulanishni tekshirish | Admin |
| POST | /data-sources/{id}/sync | Qo'lda sinxronizatsiya → job | Admin |
| GET | /data-sources/{id}/schema | Sxema → jadval → ustun daraxti | Analyst+ |
| GET | /tables/{id}/preview | Birinchi 100 qator + ustun statistikasi | Analyst+ |
| GET | /columns/{id}/values | Filtr uchun keshlangan qiymatlar | Hamma |
| POST | /files/upload | Chunked yuklash, upload_id qaytaradi | Analyst+ |
| GET | /files/{upload_id}/inspect | Varaqlar, preview, aniqlangan turlar | Analyst+ |
| POST | /files/{upload_id}/import | Sozlamalar bilan import → job | Analyst+ |
| POST | /files/{id}/replace, /files/{id}/append | Faylni yangilash → job | Analyst+ |
| POST | /query/run | Builder query_spec yoki SQL'ni bajarish | Analyst+ |
| POST | /query/compile | query_spec → SQL matni | Analyst+ |
| POST | /query/{execution_id}/cancel | So'rovni to'xtatish | Analyst+ |
| GET, POST, PATCH, DELETE | /questions, /questions/{id} | Saqlangan so'rovlar CRUD | Ruxsat bo'yicha |
| POST | /questions/{id}/results | Natija (kesh bilan), dashboard filtrlari parametr sifatida | Ruxsat bo'yicha |
| GET | /questions/{id}/export?format=csv\|xlsx | Natijani yuklab olish | Ruxsat bo'yicha |
| GET, POST, PATCH, DELETE | /dashboards, /dashboards/{id} | Dashboard CRUD, layout va filtrlar bilan | Ruxsat bo'yicha |
| GET, POST, PATCH, DELETE | /collections | Kolleksiyalar | Ruxsat bo'yicha |
| GET | /jobs/{id} | Background job holati | Egasi |
| GET | /search?q= | So'rov va dashboardlarni qidirish | Hamma |
| GET | /health | Servis holati (DB, Redis, worker) | Ochiq |

**Xato formati:** {"error": {"code": "QUERY_TIMEOUT", "message": "...", "details": {}}}. Kodlar ro'yxati: AUTH_INVALID, FORBIDDEN, NOT_FOUND, VALIDATION_ERROR, CONNECTION_FAILED, QUERY_NOT_ALLOWED, QUERY_TIMEOUT, QUERY_FAILED, FILE_TOO_LARGE, FILE_PARSE_ERROR.

## Xavfsizlik talablari

Asosiy xavf shundaki, tizim mijozning ishlab turgan bazasiga ulanadi. Shuning uchun himoya uch qatlamda quriladi: read-only baza foydalanuvchisi, SQL tahlili va ilova ruxsatlari.

**Autentifikatsiya**

- Parollar argon2id bilan hashlanadi, minimal uzunlik 10 belgi
- Access token (JWT) 15 daqiqa, refresh token 7 kun, httpOnly + Secure + SameSite=Strict cookie'da
- Login'ga 5 marta xato urinishdan keyin 15 daqiqalik blok (IP + email bo'yicha)
- Admin foydalanuvchi parolini tiklay oladi, email orqali tiklash MVP'dan keyin

**Ma'lumot manbalariga kirish**

- Mijozga read-only foydalanuvchi yaratish bo'yicha tayyor SQL skriptlar beriladi (PostgreSQL, MySQL, MSSQL uchun)
- SQL sqlglot bilan tahlil qilinadi, faqat SELECT ruxsat etiladi, bir nechta buyruq taqiqlanadi
- Har bir so'rovga timeout va qatorlar limiti majburiy qo'llanadi
- Parollar va SSH kalitlari AES-256-GCM bilan shifrlanadi, shifrlash kaliti .env'da, API javoblarida chiqmaydi
- Query builder SQL'ni faqat SQLAlchemy Core orqali yasaydi, qiymatlar parametr sifatida bog'lanadi (SQL injection himoyasi)

**Ilova**

- Har bir endpoint rol va kolleksiya ruxsatini backend'da tekshiradi. Frontend'dagi yashirish himoya hisoblanmaydi
- Fayl yuklashda kengaytma va MIME turi tekshiriladi, fayl nomi tozalanadi, fayllar web root'dan tashqarida saqlanadi
- Excel makroslari (.xlsm) qabul qilinmaydi
- CORS faqat ilovaning o'z domeni uchun ochiq
- Xavfsizlik header'lari: Content-Security-Policy, X-Frame-Options: DENY, Strict-Transport-Security
- Audit log yoziladi: login, manba qo'shish/o'zgartirish/o'chirish, rol o'zgarishi, fayl yuklash va o'chirish, eksport

**Infratuzilma**

- HTTPS nginx orqali (mijozning sertifikati yoki self-signed)
- Postgres va Redis tashqi portlarga ochilmaydi, faqat Docker ichki tarmog'ida ishlaydi
- Barcha sirlar .env'da, repoga tushmaydi

## Nofunksional talablar

MVP 4 vCPU, 8 GB RAM'li bitta serverda 20 ta bir vaqtdagi foydalanuvchiga xizmat qilishi kerak.

| Ko'rsatkich | Talab |
|---|---|
| Dashboard ochilishi (10 karta, kesh bor) | 2 soniyadan kam |
| API javobi (so'rov bajarishdan tashqari) | p95 300 ms dan kam |
| 50 MB CSV importi | 60 soniyadan kam |
| 1 mln qatorli faylda guruhlash so'rovi (DuckDB) | 2 soniyadan kam |
| Qatorlar limiti (standart / maksimal) | 10 000 / 100 000 |
| So'rov timeout (standart / maksimal) | 60 s / 300 s |
| Fayl hajmi (standart maksimal) | 200 MB |
| Bir vaqtda bitta manbaga so'rovlar | 5 (pool hajmi) |
| Qo'llab-quvvatlanadigan brauzerlar | Chrome, Edge, Firefox, Safari (oxirgi 2 versiya) |
| Ekran | 1280 px va kengroq; planshetda dashboard ko'rish ishlaydi |

**Lokalizatsiya:** interfeys o'zbek (lotin), rus va ingliz tillarida, react-i18next bilan. Raqamlar 1 250 000,50 formatida, sanalar DD.MM.YYYY. Standart vaqt zonasi Asia/Tashkent.

**Kuzatuv:** strukturalangan JSON loglar, /health endpoint, xatolar uchun ixtiyoriy Sentry (self-hosted ham bo'ladi).

**Sifat:** backend'da pytest, test qamrovi kamida 60% (query compiler va SQL validator uchun 90%). Frontend'da Vitest + Playwright bilan 5 ta asosiy oqim uchun e2e test. CI: GitHub Actions'da lint (ruff, eslint), tip tekshiruvi (mypy, tsc), testlar.

## Joylashtirish

Mahsulot mijoz serverida bitta docker compose up -d buyrug'i bilan ishga tushadi. Internetsiz (offline) o'rnatish ham qo'llab-quvvatlanadi.

| Servis | Image | Vazifasi |
|---|---|---|
| nginx | nginx:alpine | HTTPS, frontend statik fayllari, /api proksi |
| api | o'zimizniki (Python 3.12) | FastAPI, uvicorn, 4 worker |
| worker | api bilan bir xil image | RQ worker: sinxronizatsiya, skanerlash, import |
| scheduler | api bilan bir xil image | Har soatlik sync, kunlik scan |
| postgres | postgres:16 | Metadata bazasi |
| redis | redis:7 | Navbat, kesh, rate-limit |

**Volume'lar:** pgdata (metadata), storage (yuklangan fayllar va DuckDB fayli).

**Server talablari:** Linux (Ubuntu 22.04+ yoki RHEL 8+), Docker 24+, kamida 4 vCPU, 8 GB RAM, 50 GB disk.

**O'rnatish paketi:**

- docker-compose.yml, .env.example, install.sh (sirlarni generatsiya qiladi, sertifikatni sozlaydi)
- Offline variant: docker save bilan arxivlangan image'lar
- backup.sh: pg_dump + storage papkasi arxivi, kunlik cron uchun
- Yangilash: yangi image'lar yuklanadi, ishga tushishda Alembic migratsiyasi avtomatik bajariladi

**Muhitlar:** dev (lokal, hot reload), staging (demo server, sample bazalar bilan), mijoz production.

## Bosqichlar va reja

MVP bitta to'liq vaqtli dasturchi uchun 8 haftaga rejalashtirilgan. Ish boshqa loyihalar bilan parallel ketsa, muddat taxminan 2 barobar uzayadi.

```mermaid
flowchart LR
    P1["Poydevor<br/>1–2-hafta"] --> P2["Ma'lumot<br/>3–4-hafta"] --> P3["So'rovlar<br/>5–6-hafta"] --> P4["Dashboard<br/>7–8-hafta"]
    P1 -.- D1(["Demo: login ishlaydi"])
    P2 -.- D2(["Demo: baza va fayl"])
    P3 -.- D3(["Demo: grafik saqlanadi"])
    P4 -.- D4(["Pilot mijozga demo"])
    style P4 stroke-width:3px
```

Har bosqich oxirida staging serverda ishlaydigan demo bo'ladi. Keyingi bosqich demo qabul qilingandan keyin boshlanadi. 5-haftaga qadar pilot mijozning namunaviy ma'lumoti qo'lda bo'lishi kerak.

## Qabul qilish mezonlari

MVP quyidagi 10 ta ssenariy toza serverda, staging muhitida xatosiz bajarilganda qabul qilingan hisoblanadi.

- Toza Ubuntu serverda install.sh + docker compose up 15 daqiqada ishlaydigan tizimni beradi, setup sahifasida birinchi Admin yaratiladi
- Admin PostgreSQL, MySQL va MSSQL test bazalarini ulaydi, "Ulanishni tekshirish" noto'g'ri parolda aniq xato ko'rsatadi
- Yozish huquqi bor foydalanuvchi bilan ulanganda read-only ogohlantirishi chiqadi
- Sinxronizatsiyadan keyin data browser'da jadvallar, ustunlar va 100 qatorli preview ko'rinadi
- CP1251 kodirovkali, ; ajratgichli CSV va 3 varaqli, birlashtirilgan katakli XLSX to'g'ri import qilinadi
- Analyst query builder'da "oylar bo'yicha savdo summasi, oxirgi 12 oy" so'rovini SQL yozmasdan yaratadi va line grafik avtomatik tanlanadi
- SQL muharririda DELETE, DROP va SELECT 1; DROP TABLE x rad etiladi, QUERY_NOT_ALLOWED xatosi chiqadi
- 6 ta kartali dashboard yaratiladi, sana va kategoriya filtri barcha mos kartalarga ta'sir qiladi, filtrli havola boshqa foydalanuvchida bir xil natija beradi
- Viewer faqat ruxsat berilgan kolleksiyadagi dashboardni ko'radi, boshqa kolleksiya va SQL muharririga API orqali ham kira olmaydi (403)
- Interfeys o'zbek, rus va ingliz tillarida to'liq tarjima qilingan, tarjimasiz kalit qolmagan

## Xavflar va ochiq savollar

Eng katta xavf texnik emas: real mijoz ma'lumotisiz qurilgan MVP noto'g'ri narsani optimallashtiradi.

| Xavf | Ta'siri | Choralar |
|---|---|---|
| Birinchi mijoz yo'q | Funksiyalar taxmin asosida quriladi | 3-haftaga qadar bitta mijozdan anonimlashtirilgan namunaviy ma'lumot olish |
| Mijoz bazasi ichki tarmoqda | Bulutdagi demo unga ulana olmaydi | MVP faqat on-prem; demo uchun mijozning Excel eksporti |
| Iflos Excel fayllari | Import xatolari, ishonch yo'qoladi | 20 ta real fayl to'plami bilan testlash, aniq xato xabarlari |
| MSSQL drayveri va kodirovka | Kirill/lotin matnlari buziladi | Docker image'da ODBC 18, NVARCHAR bilan test |
| Og'ir so'rov mijozning ishlab turgan bazasini sekinlashtiradi | Mijoz IT'si tizimni o'chiradi | Timeout, pool limiti, kesh; replika bazaga ulanish tavsiyasi |
| Bitta dasturchi, parallel boshqa ishlar | Muddat 2 barobar cho'ziladi | Scope'ni qat'iy ushlash, har hafta demo |
| Litsenziyalar | Tijoriy sotishda cheklov | Faqat MIT/Apache/BSD kutubxonalar; AGPL va ELv2 ishlatilmaydi |

**Ochiq savollar:**

- Birinchi pilot mijoz kim va uning ma'lumoti qaysi bazada?
- 1C integratsiyasi MVP'ga kerakmi yoki Excel eksporti yetarlimi?
- Mahsulot nomi va brend
- Narx modeli: litsenziya + o'rnatish + oylik qo'llab-quvvatlash, qaysi nisbatda?
- Shartnoma qaysi yuridik shakl orqali tuziladi?
