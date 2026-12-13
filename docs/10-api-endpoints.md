# 10 · API endpointlar

[← Oldingi: Metadata bazasi](09-database-model.md) · [Mundarija](README.md) · [Keyingi: Xavfsizlik →](11-security.md)

---

REST API **`/api/v1`** prefiksi bilan ishlaydi.

- FastAPI avtomatik OpenAPI sxemasini chiqaradi: `/docs` (Swagger) va `/openapi.json`.
- Frontend uchun TypeScript client **orval** bilan generatsiya qilinadi.
- Uzoq jarayonlar `202 Accepted` va `job_id` qaytaradi, holati `GET /jobs/{id}` orqali so'raladi.

### Rollar belgisi

| Belgi | Ma'nosi |
|---|---|
| **Hamma** | Tizimga kirgan har qanday foydalanuvchi |
| **Analyst+** | Analyst yoki Admin |
| **Admin** | Faqat Admin |
| **Ruxsat bo'yicha** | Kolleksiya ruxsatiga qarab (`view` / `edit`) |
| **Egasi** | Jobni boshlagan foydalanuvchi |
| **Ochiq** | Autentifikatsiyasiz |

---

## Autentifikatsiya

| Metod | Yo'l | Vazifasi | Rol |
|---|---|---|---|
| `POST` | `/auth/login` | Login, access + refresh token | Hamma |
| `POST` | `/auth/refresh` | Token yangilash | Hamma |
| `POST` | `/auth/logout` | Chiqish | Hamma |
| `GET` | `/me` | Joriy foydalanuvchi | Hamma |

## Foydalanuvchilar va guruhlar

| Metod | Yo'l | Vazifasi | Rol |
|---|---|---|---|
| `GET` `POST` `PATCH` `DELETE` | `/users` | Foydalanuvchilar | Admin |
| `GET` `POST` `PATCH` `DELETE` | `/groups` | Guruhlar | Admin |

## Ma'lumot manbalari

| Metod | Yo'l | Vazifasi | Rol |
|---|---|---|---|
| `GET` | `/data-sources` | Manbalar ro'yxati | Hamma |
| `POST` | `/data-sources` | Yangi manba | Admin |
| `GET` `PATCH` `DELETE` | `/data-sources/{id}` | Manbani ko'rish, tahrirlash, o'chirish | Admin |
| `POST` | `/data-sources/test` | Saqlamasdan ulanishni tekshirish | Admin |
| `POST` | `/data-sources/{id}/sync` | Qo'lda sinxronizatsiya → job | Admin |
| `GET` | `/data-sources/{id}/schema` | Sxema → jadval → ustun daraxti | Analyst+ |
| `GET` | `/tables/{id}/preview` | Birinchi 100 qator + ustun statistikasi | Analyst+ |
| `GET` | `/columns/{id}/values` | Filtr uchun keshlangan qiymatlar | Hamma |

## Fayllar

| Metod | Yo'l | Vazifasi | Rol |
|---|---|---|---|
| `POST` | `/files/upload` | Chunked yuklash, `upload_id` qaytaradi | Analyst+ |
| `GET` | `/files/{upload_id}/inspect` | Varaqlar, preview, aniqlangan turlar | Analyst+ |
| `POST` | `/files/{upload_id}/import` | Sozlamalar bilan import → job | Analyst+ |
| `POST` | `/files/{id}/replace` | Faylni almashtirish → job | Analyst+ |
| `POST` | `/files/{id}/append` | Faylga qatorlar qo'shish → job | Analyst+ |

## So'rovlar

| Metod | Yo'l | Vazifasi | Rol |
|---|---|---|---|
| `POST` | `/query/run` | Builder `query_spec` yoki SQL'ni bajarish | Analyst+ |
| `POST` | `/query/compile` | `query_spec` → SQL matni | Analyst+ |
| `POST` | `/query/{execution_id}/cancel` | So'rovni to'xtatish | Analyst+ |

## Saqlangan so'rovlar (Questions)

| Metod | Yo'l | Vazifasi | Rol |
|---|---|---|---|
| `GET` `POST` | `/questions` | Ro'yxat, yaratish | Ruxsat bo'yicha |
| `GET` `PATCH` `DELETE` | `/questions/{id}` | Ko'rish, tahrirlash, o'chirish | Ruxsat bo'yicha |
| `POST` | `/questions/{id}/results` | Natija (kesh bilan), dashboard filtrlari parametr sifatida | Ruxsat bo'yicha |
| `GET` | `/questions/{id}/export?format=csv` yoki `xlsx` | Natijani yuklab olish | Ruxsat bo'yicha |

## Dashboardlar va kolleksiyalar

| Metod | Yo'l | Vazifasi | Rol |
|---|---|---|---|
| `GET` `POST` | `/dashboards` | Ro'yxat, yaratish | Ruxsat bo'yicha |
| `GET` `PATCH` `DELETE` | `/dashboards/{id}` | Dashboard CRUD, layout va filtrlar bilan | Ruxsat bo'yicha |
| `GET` `POST` `PATCH` `DELETE` | `/collections` | Kolleksiyalar | Ruxsat bo'yicha |

## Tizim

| Metod | Yo'l | Vazifasi | Rol |
|---|---|---|---|
| `GET` | `/jobs/{id}` | Background job holati | Egasi |
| `GET` | `/search?q=` | So'rov va dashboardlarni qidirish | Hamma |
| `GET` | `/health` | Servis holati (DB, Redis, worker) | Ochiq |

---

## Uzoq jarayonlar (jobs)

```mermaid
sequenceDiagram
    participant C as Client
    participant A as API
    participant R as Redis (RQ)
    participant W as Worker

    C->>A: POST /files/{upload_id}/import
    A->>R: vazifani navbatga qo'yish
    A-->>C: 202 Accepted {job_id}
    R->>W: vazifa
    W->>W: import / sync / scan
    loop holatni so'rash
        C->>A: GET /jobs/{job_id}
        A-->>C: {status, progress}
    end
```

## Xato formati

Barcha xatolar bir xil ko'rinishda qaytadi:

```json
{
  "error": {
    "code": "QUERY_TIMEOUT",
    "message": "So'rov 60 soniyadan oshdi",
    "details": {}
  }
}
```

### Xato kodlari

| Kod | Qachon |
|---|---|
| `AUTH_INVALID` | Login yoki token noto'g'ri |
| `FORBIDDEN` | Ruxsat yo'q |
| `NOT_FOUND` | Obyekt topilmadi |
| `VALIDATION_ERROR` | So'rov tanasi noto'g'ri |
| `CONNECTION_FAILED` | Manbaga ulanib bo'lmadi |
| `QUERY_NOT_ALLOWED` | `SELECT`dan boshqa buyruq yoki bir nechta buyruq |
| `QUERY_TIMEOUT` | So'rov timeout'dan oshdi |
| `QUERY_FAILED` | Bazada so'rov xatosi |
| `FILE_TOO_LARGE` | Fayl hajmi limitdan oshdi |
| `FILE_PARSE_ERROR` | Faylni o'qib bo'lmadi |

---

[← Oldingi: Metadata bazasi](09-database-model.md) · [Mundarija](README.md) · [Keyingi: Xavfsizlik →](11-security.md)
