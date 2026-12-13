# 08 · Arxitektura va texnologik stack

[← Oldingi: Vizualizatsiya](07-visualization-dashboards.md) · [Mundarija](README.md) · [Keyingi: Metadata bazasi →](09-database-model.md)

---

Ilova **modulli monolit**: bitta FastAPI backend, bitta worker va React frontend. Mikroservislar MVP uchun ortiqcha murakkablik.

## MVP arxitekturasi

Ilova mijoz serverida ishlaydi, mijoz bazalariga **faqat o'qish uchun** ulanadi.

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

## Stack

| Qatlam | Texnologiya | Izoh |
|---|---|---|
| Backend | Python 3.12+, FastAPI, Pydantic v2, uvicorn | Sinxron drayverlar ishlatiladigan endpoint'lar `def` bilan yoziladi, `async def` emas |
| ORM va migratsiya | SQLAlchemy 2.0, Alembic | Metadata bazasi uchun ORM, manbalar uchun SQLAlchemy Core |
| SQL tahlili | sqlglot | `SELECT` tekshiruvi, `LIMIT` qo'shish, dialektlar orasida tarjima |
| Fayllar | DuckDB, openpyxl, xlrd, charset-normalizer | Excel/CSV o'qish va saqlash |
| Navbat | Redis 7 + RQ, rq-scheduler | Celery MVP uchun ortiqcha |
| Frontend | Vite, React 18, TypeScript (strict) | Next.js kerak emas: SSR va SEO talab qilinmaydi |
| Server state | TanStack Query | Kesh, qayta so'rash, loading holatlari |
| Jadvallar | TanStack Table + virtualizatsiya | 10 000 qatorgacha silliq ko'rsatish |
| Grafiklar | Apache ECharts (`echarts-for-react`) | Apache 2.0 litsenziya |
| SQL muharriri | Monaco Editor | Avto-to'ldirish sxemadan |
| Dashboard grid | react-grid-layout | Sudrash va o'lcham o'zgartirish |
| UI | Mantine yoki shadcn/ui + Tailwind | Tayyor komponentlar |
| Formalar | React Hook Form + Zod | — |
| API client | orval (OpenAPI → TS) | Backend tiplari frontend'ga avtomatik |
| i18n | react-i18next | uz, ru, en |

## Papka tuzilishi

```text
backend/app/
├── core/           # config, security, db session
├── auth/
├── users/
├── collections/
├── datasources/    # ulanishlar, sync, drayverlar
├── files/          # yuklash, parse, DuckDB import
├── query/          # query_spec → SQL, validator, executor, kesh
├── questions/
├── dashboards/
└── jobs/           # RQ vazifalari

frontend/src/
├── api/            # orval generatsiyasi
├── features/       # datasources, files, query, dashboards, admin
├── components/
└── i18n/
```

---

[← Oldingi: Vizualizatsiya](07-visualization-dashboards.md) · [Mundarija](README.md) · [Keyingi: Metadata bazasi →](09-database-model.md)
