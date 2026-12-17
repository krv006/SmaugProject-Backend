# SmaugProject — BI platforma MVP

> **Texnik topshiriq (TZ):** SQL bazalar, Excel/CSV fayllar va vizualizatsiya
> **Holati:** loyihalash · **Sana:** 2026-12-13 · **Muallif:** Kamron Rustamov

MVP foydalanuvchiga **10 daqiqa ichida** SQL bazaga yoki Excel faylga ulanib, savol berib, grafikli dashboard yig'ish imkonini beradi.
Mahsulot web ilova bo'ladi (**FastAPI + React + TypeScript**) va mijoz serverida **Docker Compose** orqali o'rnatiladi.

---

## Mundarija

> 📄 To'liq TZ bitta faylda: **[TZ.md](TZ.md)**
>
> 📄 **2-qism (v2):** interaktiv dashboard — cross-filter, drill-down, drillthrough, RLS va Oracle: **[TZ-v2.md](TZ-v2.md)**

| № | Bo'lim | Qisqacha |
|---|---|---|
| 01 | [Kirish va raqobatchilar](01-overview.md) | Muammo, maqsadli foydalanuvchilar, raqobatchilar tahlili |
| 02 | [MVP doirasi](02-scope.md) | MVP ichida va undan keyin nima bo'ladi |
| 03 | [Rollar va ruxsatlar](03-roles-permissions.md) | Admin / Analyst / Viewer, kolleksiyalar |
| 04 | [SQL ma'lumot manbalari](04-data-sources.md) | PostgreSQL, MySQL, MSSQL ulanishi va sinxronizatsiya |
| 05 | [Fayl yuklash](05-file-upload.md) | Excel/CSV → DuckDB, tozalash qoidalari |
| 06 | [So'rovlar](06-queries.md) | Vizual query builder va SQL muharriri |
| 07 | [Vizualizatsiya va dashboardlar](07-visualization-dashboards.md) | Grafik turlari, dashboard, filtrlar |
| 08 | [Arxitektura va stack](08-architecture.md) | Servislar, texnologiyalar, papka tuzilishi |
| 09 | [Metadata bazasi modeli](09-database-model.md) | Jadvallar, maydonlar, indekslar |
| 10 | [**API endpointlar**](10-api-endpoints.md) | REST API `/api/v1`, xato formati |
| 11 | [Xavfsizlik](11-security.md) | Autentifikatsiya, read-only, shifrlash |
| 12 | [Nofunksional talablar](12-non-functional.md) | Tezlik, limitlar, lokalizatsiya, sifat |
| 13 | [Joylashtirish](13-deployment.md) | Docker Compose, server talablari, backup |
| 14 | [Bosqichlar va reja](14-roadmap.md) | 8 hafta, 4 bosqich |
| 15 | [Qabul qilish mezonlari](15-acceptance-criteria.md) | 10 ta ssenariy |
| 16 | [Xavflar va ochiq savollar](16-risks.md) | Xavflar jadvali, hal qilinmagan savollar |

---

## Bir qarashda

```mermaid
flowchart LR
    A[SQL baza yoki<br/>Excel/CSV fayl] --> B[Sxema sync /<br/>DuckDB import]
    B --> C[Query builder<br/>yoki SQL]
    C --> D[Vizualizatsiya]
    D --> E[Dashboard]
```

**MVP muvaffaqiyat mezoni:** bitta real mijoz o'z ma'lumoti ustida kamida 1 ta dashboard'ni **4 hafta davomida har hafta** ochib turadi.
