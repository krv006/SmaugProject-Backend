# SmaugProject API (MVP, 1–4-bosqich)

- **Bazaviy manzil:** `http://localhost:8000/api/v1`. Quyidagi barcha yo'llar shu prefiksga nisbatan.
- **Interaktiv hujjat:** `/docs` (Swagger), `/redoc`.
- **Mashina o'qiydigan sxema:** [`openapi.json`](openapi.json) (yoki ishlab turgan serverda `/openapi.json`).
- **Format:** so'rov va javoblar JSON. ID'lar UUID, vaqtlar ISO 8601 (UTC).

## Autentifikatsiya

Login yoki setup muvaffaqiyatli bo'lsa, server ikkita `httpOnly`, `SameSite=Strict` cookie o'rnatadi:

| Cookie | Muddati | Yo'li |
|---|---|---|
| `access_token` | 15 daqiqa | `/` |
| `refresh_token` | 7 kun | `/api/v1/auth` |

API mijozlari (skript, Swagger) cookie o'rniga `Authorization: Bearer <access_token>` yuborishi mumkin. Ikkalasi bo'lsa, **cookie ustun**. Refresh token faqat cookie'dan o'qiladi.

**Brauzer (frontend) uchun:**

1. So'rovlarni `credentials: "include"` bilan yuboring.
2. `401` kelsa, `POST /auth/refresh` ni chaqiring va so'rovni qaytaring. Refresh ham `401` bersa, login sahifasiga o'ting.
3. Lokalda frontend va API bir xil host nomida bo'lsin (ikkalasi `localhost`). `localhost` va `127.0.0.1` aralashsa, `SameSite=Strict` cookie yuborilmaydi.
4. Boshqa origin'dan ishlansa, u `CORS_ORIGINS` da bo'lishi kerak.

Lokal frontendni serverga ulash (Vite proxy yoki Bearer token, kod namunalari bilan): [FRONTEND.md](FRONTEND.md).

Rol, parol o'zgarsa, foydalanuvchi faolsizlantirilsa yoki logout qilsa, uning **barcha** tokenlari bekor bo'ladi.

## Rollar

| Rol | Qiymat | Ruxsatlar |
|---|---|---|
| Admin | `admin` | hamma endpoint'lar |
| Analyst | `analyst` | auth, `/me`, ruxsat berilgan manbalarni ko'rish va ularda so'rov bajarish, saqlangan so'rovlar, fayl yuklash va o'z fayllarini boshqarish, o'z vazifalari, `edit` ruxsatli kolleksiyalarda savol, dashboard va ichki kolleksiya yaratish |
| Viewer | `viewer` | auth, `/me`, kolleksiya ruxsati orqali saqlangan so'rovlar, dashboardlar va ularning natijasini ko'rish, filtrlash va eksport qilish, qidiruv |

## Xatolar

```json
{"error": {"code": "VALIDATION_ERROR", "message": "So'rov ma'lumotlari noto'g'ri",
           "details": {"errors": [{"loc": ["body", "password"], "msg": "...", "type": "value_error"}]}}}
```

| HTTP | `code` | Qachon |
|---|---|---|
| 400 | `CONNECTION_FAILED` | manbaga ulanib bo'lmadi; `details.reason` ga qarang |
| 400 | `QUERY_NOT_ALLOWED` | SQL faqat o'qish qoidasiga mos emas (`SELECT` emas, bir nechta buyruq, taqiqlangan funksiya) |
| 400 | `QUERY_TIMEOUT`, `QUERY_FAILED` | manbada so'rov bajarilmadi: vaqt tugadi, baza xatosi yoki to'xtatildi |
| 401 | `AUTH_INVALID` | token yo'q, yaroqsiz yoki bekor qilingan; email yoki parol noto'g'ri |
| 403 | `FORBIDDEN` | rol yoki manba ruxsati yetarli emas; boshqa foydalanuvchining faylini o'zgartirish; setup takroran chaqirildi |
| 404 | `NOT_FOUND` | obyekt yoki yo'l topilmadi |
| 405 | `VALIDATION_ERROR` | metod qo'llab-quvvatlanmaydi |
| 409 | `CONFLICT` | takroriy email/nom, oxirgi Admin, o'zini o'chirish, fayl allaqachon import qilingan, `execution_id` band, so'rov allaqachon tugagan |
| 413 | `FILE_TOO_LARGE` | fayl `FILE_MAX_MB` dan katta |
| 422 | `FILTER_REQUIRED` | majburiy dashboard filtri tanlanmagan (`details.filter_id`) |
| 422 | `FILE_PARSE_ERROR` | fayl turi qabul qilinmaydi, mazmuni kengaytmaga mos emas, makrosli yoki o'qib bo'lmadi |
| 422 | `VALIDATION_ERROR` | maydonlar noto'g'ri; `details.errors` ga qarang |
| 429 | `RATE_LIMITED` | login bloklangan; `Retry-After` header'i soniyalarda |
| 500 | `INTERNAL_ERROR` | kutilmagan xato |

Har bir javobda `X-Request-ID` bor. Xato haqida xabar berganda shu qiymatni ilova qiling: loglardan `python -m app.core.log_parser app.log --request-id <id> --show` bilan topiladi.

## Obyektlar

**User**

```json
{"id": "uuid", "email": "ali@company.uz", "full_name": "Ali Valiyev", "role": "analyst", "locale": "uz",
 "is_active": true, "last_login_at": null, "created_at": "2026-12-13T10:00:00Z"}
```

**Token javobi** (setup, login, refresh)

```json
{"access_token": "...", "token_type": "bearer", "expires_in": 900, "user": {"...": "User"}}
```

**Group:** `{"id", "name", "created_at"}`. Batafsil ko'rinishda qo'shimcha `members: User[]`.

**Maydon qoidalari:** parol 10–128 belgi; `full_name`, `organization_name`, guruh nomi 1–200 belgi; `locale`: `uz` | `ru` | `en`; email kichik harfga o'tkaziladi.

## Setup va auth

### GET /setup/status

Ruxsat: ochiq. Javob `200`: `{"needs_setup": true}`. Frontend birinchi ochilishda shu bilan setup sahifasini tanlaydi.

### POST /setup

Ruxsat: ochiq, faqat tizimda foydalanuvchi bo'lmaganda. Tashkilot va birinchi Admin'ni yaratadi.

```bash
curl -c cookies.txt -X POST http://localhost:8000/api/v1/setup \
  -H 'Content-Type: application/json' \
  -d '{"organization_name": "Smaug LLC", "email": "admin@company.uz", "full_name": "Bosh Admin", "password": "<kamida 10 belgi>"}'
```

Javob `201`: token javobi va cookie'lar. Xatolar: `403` (allaqachon sozlangan), `422`.

### POST /auth/login

Ruxsat: ochiq. Body: `{"email", "password"}`. Javob `200`: token javobi va cookie'lar.

Xatolar: `401` (email yoki parol noto'g'ri, foydalanuvchi faol emas), `422`, `429`. Bitta IP + email bo'yicha 5 ta xato urinishdan keyin 15 daqiqalik blok; blok paytida to'g'ri parol ham `429` oladi.

### POST /auth/refresh

Ruxsat: `refresh_token` cookie. Body yo'q. Javob `200`: yangi token javobi va cookie'lar. Xato: `401`.

```bash
curl -b cookies.txt -c cookies.txt -X POST http://localhost:8000/api/v1/auth/refresh
```

### POST /auth/logout

Ruxsat: login qilgan foydalanuvchi. Javob `204`. Barcha qurilmalardagi tokenlar bekor bo'ladi. Access token muddati o'tgan bo'lsa, avval refresh qiling.

### GET /me

Ruxsat: login qilgan foydalanuvchi. Javob `200`: User.

### PATCH /me

Ruxsat: login qilgan foydalanuvchi. Body (hammasi ixtiyoriy): `full_name`, `locale`. Boshqa maydonlar (masalan `role`) e'tiborga olinmaydi. Javob `200`: User.

## Foydalanuvchilar (faqat Admin)

### GET /users

Query: `include_inactive` (standart `false`). Javob `200`: `User[]`, yaratilgan vaqt bo'yicha.

### POST /users

Body: `email`, `full_name`, `password` (majburiy); `role` (standart `viewer`), `locale` (standart `uz`). Javob `201`: User. Xatolar: `409` (email band, faol bo'lmagan foydalanuvchida ham), `422`.

```bash
curl -b cookies.txt -X POST http://localhost:8000/api/v1/users \
  -H 'Content-Type: application/json' \
  -d '{"email": "ali@company.uz", "full_name": "Ali Valiyev", "password": "<kamida 10 belgi>", "role": "analyst"}'
```

### GET /users/{user_id}

Javob `200`: User (faol bo'lmasa ham). Xato: `404`.

### PATCH /users/{user_id}

Body (hammasi ixtiyoriy): `full_name`, `role`, `locale`, `is_active`, `password` (parolni tiklash). `null` qiymatlar e'tiborga olinmaydi. Javob `200`: User. Xatolar: `404`, `409` (oxirgi faol Admin roli yoki faolligi olinmoqda), `422`.

### DELETE /users/{user_id}

Foydalanuvchi o'chirilmaydi, faolsizlantiriladi. Javob `204`. Xatolar: `404`, `409` (o'zini yoki oxirgi Admin'ni).

## Guruhlar (faqat Admin)

### GET /groups

Javob `200`: `Group[]`, nom bo'yicha.

### POST /groups

Body: `{"name"}`. Javob `201`: Group. Xatolar: `409` (nom band, katta-kichik harf farqlanmaydi), `422`.

### GET /groups/{group_id}

Javob `200`: Group va `members` (faol bo'lmaganlar ham). Xato: `404`.

### PATCH /groups/{group_id}

Body: `{"name"}`. Javob `200`: Group. Xatolar: `404`, `409`, `422`.

### DELETE /groups/{group_id}

Javob `204`. Xato: `404`.

### POST /groups/{group_id}/members

Body: `{"user_id"}`. Javob `204`. Xatolar: `404` (guruh yoki foydalanuvchi), `409` (allaqachon a'zo).

### DELETE /groups/{group_id}/members/{user_id}

Javob `204`. Xato: `404` (guruh yoki a'zolik).

## Ma'lumot manbalari

Admin PostgreSQL 12+, MySQL 8 / MariaDB 10.5+ yoki MSSQL 2016+ bazasini ulaydi. Tizim sxemani o'qiydi, ma'lumotni nusxalamaydi. Ulanishning o'zida ham yozish bloklanadi (PostgreSQL va MySQL'da sessiya read-only), lekin asosiy himoya mijoz bazasidagi read-only foydalanuvchi.

**Kirish darajasi** (`access_level`): Admin hamma manbada `sql`. Analyst guruhlari orqali berilgan eng yuqori daraja (`none` / `query_builder` / `sql`); ichki "Yuklangan fayllar" manbasida doim `sql`. Viewer manbalarga kirmaydi (`403`). So'rov uchun: query builder `query_builder`, SQL muharriri `sql` darajasini talab qiladi.

**Ulanish maydonlari** (`POST /data-sources`, `POST /data-sources/test`):

| Maydon | Izoh |
|---|---|
| `engine` | `postgres` / `mysql` / `mssql` |
| `host`, `port` | `port` bo'sh bo'lsa: 5432 / 3306 / 1433 |
| `database`, `username`, `password` | parol javobda hech qachon qaytmaydi (`has_password`) |
| `options.ssl_mode` | `disabled` (standart) / `require` (sertifikat tekshirilmaydi; MSSQL'da `TrustServerCertificate`) / `verify` |
| `options.timeout_seconds` | 1–300, standart 60 |
| `options.max_rows` | 1–1 000 000, standart 10 000 |
| `options.pool_size` | 1–20, standart 5 |
| `options.schemas` | faqat shu sxemalar; `null` bo'lsa hammasi (MySQL'da ulangan baza) |

**Ulanish tekshiruvi natijasi** (`check`):

```json
{"ok": true, "server_version": "16.4", "read_only": false,
 "write_privileges": ["superuser", "write_data"],
 "warning": "Foydalanuvchida yozish huquqi bor. ...",
 "readonly_sql": "CREATE ROLE smaug_reader LOGIN PASSWORD '<kuchli_parol>';\n..."}
```

**Ulanish xatosi:** `400 CONNECTION_FAILED`, `details.reason`: `auth_failed`, `host_not_found`, `port_closed`, `timeout`, `database_not_found`, `ssl_error`, `host_not_allowed`, `driver_missing`, `unknown`. `details.detail` da drayverning asl xabari. Javob 10 soniyadan oshmaydi (`DATASOURCE_CONNECT_TIMEOUT`).

**DataSource**

```json
{"id": "uuid", "name": "Savdo bazasi", "engine": "postgres", "host": "10.0.0.5", "port": 5432,
 "database": "sales", "username": "smaug_reader", "has_password": true,
 "options": {"ssl_mode": "disabled", "timeout_seconds": 60, "max_rows": 10000, "pool_size": 5, "schemas": null},
 "sync_status": "ok", "sync_error": null, "last_synced_at": "...", "last_scanned_at": "...",
 "created_at": "...", "updated_at": "...", "access_level": "sql"}
```

`sync_status`: `never` / `running` / `ok` / `failed`. Ichki fayllar manbasi `engine: "files"`, ulanish maydonlari `null`.

### GET /data-sources

Ruxsat: Analyst+. Admin hamma manbani, Analyst `access_level` `none` bo'lmaganlarini ko'radi. Javob: `DataSource[]`.

### POST /data-sources

Ruxsat: Admin. Ulanish tekshiriladi, parol AES-256-GCM bilan shifrlanadi, sxema sinxronizatsiyasi boshlanadi. Body: ulanish maydonlari + `name` (1–200, tashkilot ichida noyob, katta-kichik harf farqsiz). Javob `201`: `DataSource` + `check` + `sync_job_id`. Xatolar: `400 CONNECTION_FAILED`, `409` (nom band).

### POST /data-sources/test

Ruxsat: Admin. Saqlamasdan tekshiradi. Body: ulanish maydonlari; mavjud manbani tekshirishda `data_source_id` bering va `password` ni bo'sh qoldiring, saqlangan parol ishlatiladi. Javob `200`: `check`. Xato: `400 CONNECTION_FAILED`.

### GET /data-sources/{ds_id}

Ruxsat: Analyst+ (`query_builder` va yuqori). Javob: `DataSource`.

### PATCH /data-sources/{ds_id}

Ruxsat: Admin. Istalgan maydon: `name`, `host`, `port`, `database`, `username`, `password` (berilmasa eski parol qoladi), `options`. Ulanish maydoni o'zgarsa, ulanish qayta tekshiriladi va sinxronizatsiya boshlanadi. Javob: `DataSource` + `check` + `sync_job_id` (o'zgarmagan bo'lsa `null`). Fayllar manbasida faqat `name`.

### DELETE /data-sources/{ds_id}

Ruxsat: Admin. Manba, uning jadvallari, ustunlari va ruxsatlari o'chiriladi. Javob `204`. Fayllar manbasini o'chirib bo'lmaydi (`409`).

### POST /data-sources/{ds_id}/sync

Ruxsat: Admin. Qo'lda sinxronlash. Javob `202`: `{"job_id": "uuid", "status": "queued"}`. Sinxronizatsiya allaqachon ketayotgan bo'lsa, o'sha vazifa qaytadi. Scheduler buni har soatda o'zi qiladi; manbada yo'qolgan jadval va ustunlar `is_active=false` bo'ladi (javoblarda ko'rinmaydi, id'lari saqlanadi).

### GET /data-sources/{ds_id}/schema

Ruxsat: Analyst+ (`query_builder`). Data browser daraxti, faqat faol jadvallar:

```json
{"data_source_id": "uuid", "sync_status": "ok", "last_synced_at": "...",
 "schemas": [{"name": "public", "tables": [
   {"id": "uuid", "schema_name": "public", "name": "orders", "type": "table", "row_estimate": 120000,
    "columns": [{"id": "uuid", "name": "customer_id", "db_type": "INTEGER", "semantic_type": "id",
                 "is_pk": false, "fk_column_id": "uuid", "position": 1,
                 "stats": {"row_count": 120000, "null_count": 0, "null_percent": 0.0, "distinct_count": 5400}}]}]}]}
```

`type`: `table` / `view`. `semantic_type`: `number`, `string`, `date`, `datetime`, `boolean`, `category` (≤ 255 noyob qiymatli matn), `id` (PK, FK yoki `*_id`), `other` (JSON, binar; skanerlanmaydi). `stats` kunlik skanerlashdan: `min`/`max` faqat son va sanalarda.

### GET /data-sources/{ds_id}/permissions

Ruxsat: Admin. Javob: `[{"group_id": "uuid", "group_name": "Tahlilchilar", "level": "sql"}]`.

### PUT /data-sources/{ds_id}/permissions

Ruxsat: Admin. Ro'yxatni to'liq almashtiradi; ro'yxatda yo'q guruh `none`. Body: `{"permissions": [{"group_id": "uuid", "level": "query_builder"}]}`. Javob: yangilangan ro'yxat. Xato: `422` (guruh topilmadi yoki takrorlangan).

## Jadvallar va ustunlar

### GET /tables/{table_id}/preview

Ruxsat: Analyst+ (`query_builder`). Birinchi 100 qator manbaning o'zida (fayllar uchun DuckDB'da) bajariladi, statistika skanerlashdan olinadi.

```json
{"table_id": "uuid", "columns": [{"id": "uuid", "name": "amount", "semantic_type": "number", "stats": {}}],
 "rows": [[1, 1, 50.0, "2024-02-01T10:00:00"]]}
```

Qiymatlar JSON'ga o'giriladi: sanalar ISO 8601, `Decimal` son, binar `"<binary N bayt>"`. Xatolar: `404` (jadval manbada yo'qolgan), `400 QUERY_TIMEOUT` / `QUERY_FAILED` (`details.reason`).

### GET /columns/{column_id}/values

Ruxsat: Analyst+, manbada `query_builder` va yuqori (3-bosqichda o'zgardi: avval hamma rolga ochiq edi va istalgan ustun qiymatini o'qish mumkin edi). Viewer uchun dashboard filtri qiymatlari 4-bosqichda dashboard orqali beriladi. Javob: `{"column_id": "uuid", "values": ["Samarqand", "Toshkent"]}`. Matn va mantiqiy ustunlarda birinchi 1000 ta noyob qiymat, kuniga bir marta yangilanadi. 1000 dan ko'p yoki hali skanerlanmagan bo'lsa `values: null`.

## Fayllar

Yuklangan har bir varaq ichki "Yuklangan fayllar" manbasida alohida DuckDB jadvaliga aylanadi va oddiy jadval kabi `/tables/{table_id}/preview` va `/data-sources/{ds_id}/schema` da ko'rinadi. Faylni yuklagan foydalanuvchi yoki Admin o'zgartiradi; boshqa Analyst'lar ko'radi. Viewer yuklay olmaydi.

Oqim: `upload` → `inspect` (sozlamalarni tanlash) → `import` → `GET /jobs/{job_id}` → `GET /files/{file_id}`.

**UploadedFile**

```json
{"id": "uuid", "original_name": "Savdo 2024.xlsx", "size_bytes": 182344, "file_type": "xlsx",
 "sheet": "Savdo", "table_name": "savdo_2024", "table_id": "uuid", "status": "ready", "row_count": 1250,
 "warnings": [{"code": "values_not_parsed", "column": "summa", "count": 3, "message": "3 ta qiymat o'qilmadi"}],
 "error": null, "import_options": {"...": "..."}, "uploaded_by": "uuid", "created_at": "...", "updated_at": "..."}
```

`status`: `uploaded` (import kutilmoqda) / `importing` / `ready` / `failed`. `warnings[].code`: `values_not_parsed` (turga mos kelmagan qiymatlar NULL bo'ldi), `empty_columns_dropped`, `extra_cells_ignored`. Replace yoki append xato bilan tugasa, jadval eski holicha `ready` qoladi, `error` da sabab.

**Tozalash qoidalari** (avtomatik): ustun nomlari `snake_case` (takrorlanganiga `_2`, bo'shiga `column_N`, raqam bilan boshlansa `c_`); bo'sh qatorlar va butunlay bo'sh ustunlar tashlanadi; birlashtirilgan kataklar yuqori-chap qiymat bilan to'ldiriladi (XLSX 25 MB gacha, XLS); formulalar o'rniga Excel saqlagan qiymatlar; `1 250 000,50`, `1.250,75`, `1,250,000` kabi sonlar (bitta vergul o'nli kasr hisoblanadi); Excel seriya sanalari (`45291`).

### POST /files/upload

Ruxsat: Analyst+. `multipart/form-data`, maydon `file`. Qabul qilinadi: `.csv`, `.tsv`, `.xlsx`, `.xls`, `FILE_MAX_MB` gacha (standart 200 MB). Fayl mazmuni kengaytmaga mosligi tekshiriladi; makrosli Excel (`.xlsm`, nomi o'zgartirilgan bo'lsa ham) rad etiladi. Javob `201`: `UploadedFile` (`id` = upload_id, `status: "uploaded"`). Xatolar: `413 FILE_TOO_LARGE`, `422 FILE_PARSE_ERROR`.

### GET /files

Ruxsat: Analyst+. Tashkilotning barcha fayllari, yangisi birinchi. Javob: `UploadedFile[]`.

### GET /files/{file_id}

Ruxsat: Analyst+. Javob: `UploadedFile`.

### GET /files/{file_id}/inspect

Ruxsat: Analyst+. Faylni import qilmasdan o'qiydi.

| Query | Izoh |
|---|---|
| `sheet` | Excel varag'i; bo'sh bo'lsa birinchisi |
| `header_row` | sarlavha qatori (1 dan), `0` - sarlavha yo'q; standart 1 |
| `skip_rows` | sarlavhadan keyin tashlanadigan qatorlar; standart 0 |
| `delimiter` | `,` `;` `\t` `\|`; bo'sh bo'lsa aniqlanadi |
| `encoding` | masalan `utf-8`, `cp1251`; bo'sh bo'lsa aniqlanadi |

```json
{"file_id": "uuid", "file_type": "csv", "sheets": null, "sheet": null, "encoding": "cp1251", "delimiter": ";",
 "header_row": 1, "skip_rows": 0,
 "columns": [{"index": 0, "source_name": "Mahsulot nomi", "name": "mahsulot_nomi", "type": "text", "date_format": null},
             {"index": 2, "source_name": "Sana", "name": "sana", "type": "date", "date_format": "DD.MM.YYYY"}],
 "rows": [["Олма", "1 250 000,50", "01.02.2024"]]}
```

`type`: `number`, `text`, `date`, `datetime`, `boolean`. Tur birinchi 1000 qatordan aniqlanadi (95% qiymat mos kelishi kerak). `date_format`: `DD.MM.YYYY` / `YYYY-MM-DD` / `MM/DD/YYYY`. Xato: `422 FILE_PARSE_ERROR`.

### POST /files/{file_id}/import

Ruxsat: fayl egasi yoki Admin. Har bir varaq alohida jadval va alohida vazifa bo'ladi; ikkinchi va keyingi varaqlar uchun yangi `UploadedFile` yaratiladi.

```json
{"sheets": [{"sheet": "Savdo", "table_name": "savdo", "header_row": 1, "skip_rows": 0,
             "columns": [{"index": 0, "name": "hudud", "type": "text", "skip": false},
                         {"index": 1, "name": "oy", "type": "date", "date_format": "DD.MM.YYYY"}]}],
 "delimiter": null, "encoding": null}
```

`columns` bo'sh bo'lsa, `inspect` aniqlagan turlar ishlatiladi; ro'yxatda yo'q ustun import qilinmaydi. `table_name` bo'sh bo'lsa fayl nomidan (`savdo_2024`, ko'p varaqda `savdo_2024_ombor`), band bo'lsa `_2` qo'shiladi. Javob `202`: `{"jobs": [{"file_id": "uuid", "job_id": "uuid", "table_name": "savdo"}]}`. Xatolar: `409` (allaqachon import qilingan yoki import ketmoqda), `422` (ustun raqami, takroriy nom, CSV'da bir nechta varaq).

### POST /files/{file_id}/replace

Ruxsat: fayl egasi yoki Admin. `multipart/form-data`, maydon `file`, turi avvalgi fayl bilan bir xil. Yangi fayl avvalgi sozlamalar bilan o'qiladi va jadvalni to'liq almashtiradi; `table_id` o'zgarmaydi, bog'langan grafiklar ishlashda davom etadi. Ustunlar tarkibi mos kelishi shart, aks holda vazifa `failed`, `result.details`: `{"missing": [...], "extra": [...]}`. Javob `202`: `{"job_id", "status"}`.

### POST /files/{file_id}/append

Ruxsat: fayl egasi yoki Admin. `replace` kabi, lekin qatorlar jadval oxiriga qo'shiladi. Butun sonli ustunga kasr kelsa, ustun `DOUBLE` ga o'tkaziladi. Javob `202`.

### DELETE /files/{file_id}

Ruxsat: fayl egasi yoki Admin. Jadval metadata'si, asl fayl va DuckDB fayli o'chiriladi. Javob `204`. Import ketayotgan bo'lsa `409`.

## So'rovlar

Ikki rejim bor: **query builder** (`mode: "builder"`, `query_spec` JSON'i) va **SQL muharriri** (`mode: "sql"`). Ikkalasi ham manbaning o'zida (fayllar uchun DuckDB'da) bajariladi va logga yoziladi.

**SQL qoidalari.** Faqat bitta `SELECT` yoki `WITH ... SELECT` (`UNION`, `INTERSECT`, `EXCEPT` mumkin). Yozuvchi buyruqlar, `SELECT ... INTO`, `FOR UPDATE`, fayl o'qiydigan, boshqa serverga ulanadigan, sessiyani o'zgartiradigan va matndagi SQL'ni bajaradigan funksiyalar `400 QUERY_NOT_ALLOWED`. Bazaga matningiz emas, tekshirilgan daraxtdan qayta yig'ilgan SQL yuboriladi: izohlar tashlanadi, yozilish ko'rinishi biroz o'zgarishi mumkin (javobdagi `sql` shu). Fayllar manbasida jadval nomi `jadval` yoki `files.jadval` ko'rinishida yoziladi, fayllarni bir-biriga `JOIN` qilish mumkin.

**Limitlar.** Natija manbaning `options.max_rows` qiymati bilan cheklanadi (standart 10 000, eng ko'pi 100 000); kesilsa `truncated: true`. Vaqt `options.timeout_seconds` (standart 60, eng ko'pi 300).

**Kesh.** Bir xil manbadagi bir xil SQL natijasi 10 daqiqa (`QUERY_CACHE_TTL`) saqlanadi: `cached: true`. Yangilash tugmasi `use_cache: false` yuborsin. Manba sozlamasi o'zgarsa yoki fayl yangilansa, kesh eskiradi.

**Vaqt zonasi.** `this_month`, `last_days` kabi filtrlar "bugun"ni `TIMEZONE` (standart `Asia/Tashkent`) bo'yicha oladi. Zonali (`timestamptz`) ustunni sana qadami bilan guruhlash manba bazasining o'z zonasida hisoblanadi.

**Natija** (`RunResult`)

```json
{"execution_id": "uuid",
 "columns": [{"name": "ordered_at", "type": "date"}, {"name": "sum_amount", "type": "number"}],
 "rows": [["2024-01-01", 1250000], ["2024-02-01", 980000]],
 "row_count": 2, "truncated": false, "duration_ms": 38, "cached": false,
 "sql": "SELECT ...", "suggested_viz": "line"}
```

`type`: `semantic_type` qiymatlari. SQL rejimida tur qiymatlardan aniqlanadi (ustun butunlay `null` bo'lsa `other`). `suggested_viz`: `kpi` / `line` / `bar` / `table`.

**QuerySpec**

```json
{"source": {"table_id": "uuid"},
 "filters": [
   {"column": "ordered_at", "op": "last_months", "value": 12},
   {"any_of": [{"column": "city", "op": "eq", "value": "Toshkent"},
               {"column": "city", "op": "is_null"}]}],
 "group_by": [{"column": "ordered_at", "step": "month"}],
 "aggregations": [{"func": "sum", "column": "amount"}],
 "order_by": [{"by": "ordered_at", "direction": "asc"}],
 "limit": 1000}
```

| Maydon | Qoida |
|---|---|
| `source` | `table_id` yoki `question_id` (saqlangan so'rov, shu manbadan, zanjir 3 tagacha). SQL savol bir marta bajarilgan bo'lishi kerak (ustunlari shunda ma'lum bo'ladi) |
| `columns` | agregatsiyasiz so'rovda ko'rsatiladigan ustunlar; berilmasa hammasi |
| `filters` | 20 tagacha, o'zaro `AND`; `any_of` bir darajali `OR` |
| `group_by` | 2 tagacha; `step` faqat sana ustunida: `day`, `week` (dushanbadan), `month`, `quarter`, `year` |
| `aggregations` | 10 tagacha: `count` (ustunsiz ham), `count_distinct`, `sum`, `avg`, `min`, `max`, `median` (faqat PostgreSQL va fayllar) |
| `order_by` | 5 tagacha; `by` natijadagi ustun nomi: guruh ustuni o'z nomi bilan, agregat `{func}_{column}` (masalan `sum_amount`) yoki `count` |
| `limit` | 1–10 000; berilmasa manba limiti |

**Filtr amallari** (`op`):

| Ustun turi | Amallar |
|---|---|
| `number`, `id` | `eq`, `ne`, `gt`, `gte`, `lt`, `lte`, `between` (`[a, b]`), `in` (ro'yxat) |
| `string`, `category` | `eq`, `ne`, `in`, `contains`, `starts_with` (oxirgi ikkisi katta-kichik harfga befarq) |
| `date`, `datetime` | `eq`, `ne`, `gt`, `gte`, `lt`, `lte`, `between`, `last_days` (N), `last_months` (N), `this_month`, `this_year` |
| `boolean` | `eq`, `ne` |
| hamma tur | `is_null`, `not_null` |

Sana `YYYY-MM-DD` yoki `YYYY-MM-DDTHH:MM:SS`. `datetime` ustunida vaqtsiz sana butun kunni bildiradi. `last_days: 7` bugun bilan birga 7 kun; `last_months: 12` joriy oy bilan birga 12 ta kalendar oy. Qiymatlar SQL'ga parametr sifatida bog'lanadi.

**SQL teglari** (TZ v2). SQL savolda `{{teg}}` va ixtiyoriy `[[ ... ]]` bloklar ishlatiladi:

```sql
SELECT region, sum(amount) FROM sales
WHERE sold_at >= {{boshlanish}}            -- majburiy teg
  [[AND region IN ({{viloyat}})]]           -- qiymat bo'lmasa blok butunlay tushadi
GROUP BY region
```

| Qoida | Izoh |
|---|---|
| Teg nomi | `A-Z`, `a-z`, `0-9`, `_`, harf bilan boshlanadi, 40 belgigacha |
| `[[ ... ]]` | ichidagi teglarning hammasiga qiymat berilsa qoladi, aks holda olib tashlanadi; ichma-ich blok yo'q |
| Blokdan tashqaridagi teg | majburiy: qiymatsiz bajarishda `400 QUERY_NOT_ALLOWED` (`details.tag`). Saqlashda sinov qiymati bilan tekshiriladi, majburiy teg saqlashga to'sqinlik qilmaydi |
| Qiymat | matnga qo'shilmaydi, bind parametr bo'ladi. Ro'yxat vergul bilan bir nechta parametrga aylanadi, shuning uchun `IN ({{teg}})` ko'rinishida yozing |
| Boshqa parametr belgilari | `:nom`, `?` kabi belgilar teg bor SQL'da `400` |

Qiymatlar dashboard filtridan (`filter_mappings` da `"{{teg}}"`) yoki muharrirda `POST /query/run` ning `parameters` maydonidan keladi.

### POST /query/run

Ruxsat: Analyst+. `mode: "sql"` uchun manbada `sql`, `builder` uchun `query_builder` darajasi.

```json
{"data_source_id": "uuid", "mode": "sql", "sql": "SELECT city, count(*) FROM customers GROUP BY 1",
 "execution_id": "uuid", "use_cache": true}
```

`builder` rejimida `sql` o'rniga `query_spec`. `parameters` (ixtiyoriy, faqat SQL): teglarni sinash uchun `{"viloyat": ["Toshkent"], "boshlanish": "2025-01-01"}`, qiymat satr, son, boolean yoki ularning ro'yxati; berilmagan teg bilan `[[ ]]` bloki tushadi. `execution_id` ixtiyoriy: frontend uni o'zi yaratib yuborsa, javob kelishidan oldin `POST /query/{execution_id}/cancel` bilan to'xtata oladi. Javob `200`: `RunResult`. Xatolar: `400 QUERY_NOT_ALLOWED` / `QUERY_TIMEOUT` / `QUERY_FAILED` (`details.reason`: `timeout`, `cancelled`, `failed`; `details.detail` baza xabari), `403`, `404`, `409` (`execution_id` band), `422` (`query_spec` noto'g'ri).

### POST /query/compile

Ruxsat: Analyst+ (`query_builder`). "SQL'ni ko'rish" tugmasi uchun: so'rov bajarilmaydi. Body: `{"data_source_id": "uuid", "query_spec": {...}}`. Javob: `{"sql": "SELECT ..."}`.

### POST /query/{execution_id}/cancel

Ruxsat: so'rovni boshlagan foydalanuvchi yoki Admin; boshqalarga `404`. Bajarilayotgan so'rov manbada to'xtatiladi; `/query/run` so'rovi `400 QUERY_FAILED` (`details.reason: "cancelled"`) bilan qaytadi. Javob `202`: `{"execution_id": "uuid", "status": "cancel_requested"}`. Tugagan so'rov uchun `409`. Bir nechta API worker bo'lsa, `REDIS_URL` sozlangan bo'lishi shart.

### GET /query/history

Ruxsat: Analyst+. O'zining oxirgi so'rovlari, yangisidan eskisiga. Query: `limit` 1–100 (standart 100).

```json
[{"id": "uuid", "data_source_id": "uuid", "question_id": null, "mode": "sql", "sql_text": "SELECT ...",
  "query_spec": null, "status": "success", "duration_ms": 38, "row_count": 2, "error": null,
  "started_at": "2026-12-13T10:00:00Z"}]
```

`status`: `running`, `success`, `failed`, `cancelled`, `timeout`. Saqlangan so'rov manba ruxsatisiz (kolleksiya orqali) bajarilgan bo'lsa, `sql_text` va `query_spec` `null`.

## Saqlangan so'rovlar (questions)

So'rov + vizualizatsiya sozlamasi. Grafikni frontend chizadi: backend `viz_type`, `viz_settings` va natija qatorlarini beradi.

**Kim ko'radi:** Admin; savol turgan kolleksiyaga `view` / `edit` ruxsati bor guruh a'zosi (manbaga ruxsatsiz ham, lekin SQL va `query_spec` ko'rinmaydi); yoki egasi, manbaga kirishi saqlangan bo'lsa. Ko'ra olmaydiganga `404`. **Kim o'zgartiradi:** Admin, egasi yoki kolleksiyada `edit` ruxsati bor Analyst; `can_edit` maydoniga qarang. So'rovning o'zini o'zgartirish uchun manba ruxsati ham kerak.

Kolleksiyalarni boshqarish API'si 4-bosqichda qo'shiladi: hozircha `collection_id` berish uchun kolleksiya bazada bo'lishi kerak, shuning uchun amalda savolni egasi va Admin ko'radi.

**Question**

```json
{"id": "uuid", "name": "Oylar bo'yicha savdo", "description": null, "collection_id": null,
 "data_source_id": "uuid", "mode": "builder", "sql": null, "query_spec": {"...": "QuerySpec"},
 "viz_type": "line", "viz_settings": {"x": "ordered_at", "y": ["sum_amount"]}, "cache_ttl": null,
 "result_columns": [{"name": "ordered_at", "type": "date"}, {"name": "sum_amount", "type": "number"}],
 "created_by": "uuid", "created_at": "...", "updated_at": "...", "can_edit": true}
```

`viz_type`: `table`, `kpi`, `bar`, `stacked_bar`, `line`, `area`, `pie`, `pivot`. `viz_settings`: frontend ixtiyoriy saqlaydigan JSON (20 KB gacha), backend talqin qilmaydi. `cache_ttl`: soniya, `null` standart, `0` keshsiz. `data_source_id: null`: manba o'chirilgan.

### GET /questions

Ruxsat: hamma rol; faqat ko'ra oladiganlari qaytadi, nomi bo'yicha tartiblangan. Query: `search` (nomdan qidiradi). Javob: `Question[]`.

### POST /questions

Ruxsat: Analyst+. Body: `name` (1–200), `data_source_id`, `mode`, `sql` yoki `query_spec`; ixtiyoriy `description`, `collection_id` (`edit` ruxsati kerak), `viz_type`, `viz_settings`, `cache_ttl` (0–86 400). So'rov saqlashdan oldin tekshiriladi. Javob `201`: `Question`. Xatolar: `400 QUERY_NOT_ALLOWED`, `403`, `404`, `422`.

### GET /questions/{question_id}

Ruxsat: savolni ko'ra oladigan. Javob: `Question`.

### PATCH /questions/{question_id}

Ruxsat: `can_edit`. Faqat berilgan maydonlar o'zgaradi (`description`, `collection_id`, `cache_ttl` ga `null` berish mumkin). So'rovni o'zgartirish uchun `sql` yoki `query_spec` (rejim almashsa `mode` ham) yuboriladi. Manba o'zgartirilmaydi. Javob: `Question`.

### DELETE /questions/{question_id}

Ruxsat: `can_edit`. Javob `204`. So'rovlar logidagi yozuvlar saqlanib qoladi.

### POST /questions/{question_id}/results

Ruxsat: savolni ko'ra oladigan (Viewer ham). Body: `{"execution_id": "uuid", "use_cache": true}` (ikkalasi ixtiyoriy, bo'sh obyekt `{}` yetarli). Javob: `RunResult`; manbaga ruxsati yo'qlarga `sql: null` va xatoda baza matni (`details.detail`) berilmaydi. Xatolar: `/query/run` dagidek, manba o'chirilgan bo'lsa `404`.

### GET /questions/{question_id}/export

Ruxsat: savolni ko'ra oladigan har kim (`/results` bilan bir xil). Query: `format` = `csv` (standart) yoki `xlsx`. Javob: fayl, `Content-Disposition: attachment` (asl nom `filename*` da). Qatorlar manbaning `max_rows` limiti bilan.

- CSV: UTF-8 BOM bilan (Excel kirill va o'zbek harflarini to'g'ri ochadi), vergul ajratgich.
- XLSX: sana ustunlari Excel sanasi (`DD.MM.YYYY`), sonlar son.
- `=`, `+`, `-`, `@` bilan boshlanadigan matn formula bo'lib bajarilmaydi: CSV'da oldiga `'` qo'yiladi, XLSX'da matn katak.
- Har bir eksport audit'ga yoziladi (`question.exported`, format va qatorlar soni bilan).

Xatolar: `/results` dagi kabi; `format` noto'g'ri bo'lsa `422`.

## Kolleksiyalar

So'rovlar va dashboardlar kolleksiyalarda (papkalarda) saqlanadi.

- **Shaxsiy kolleksiya:** har bir foydalanuvchida bitta (nomi foydalanuvchi ismi). Unga va ichidagilarga faqat egasi va Admin kiradi. Nomini o'zgartirib, ko'chirib yoki o'chirib bo'lmaydi, guruh ruxsati berilmaydi.
- **Umumiy kolleksiya:** Admin guruhlarga `view` (ko'rish) yoki `edit` (savol va dashboard qo'shish, tahrirlash) beradi. Admin hammasida `edit`. Ichki kolleksiya yaratilganda ota kolleksiya ruxsatlari nusxalanadi, keyin ular alohida boshqariladi (avtomatik meros yo'q).
- Viewer `edit` olsa ham hech narsa yaratmaydi va tahrirlamaydi.
- Ichma-ich 10 darajagacha.

**Collection**

```json
{"id": "uuid", "name": "Savdo", "parent_id": null, "is_personal": false, "owner_id": "uuid",
 "level": "edit", "created_at": "..."}
```

`level`: joriy foydalanuvchining darajasi (`view` / `edit`).

### GET /collections

Ruxsat: hamma. Foydalanuvchi ko'ra oladigan kolleksiyalar, tekis ro'yxat (daraxt `parent_id` orqali quriladi), o'z shaxsiy kolleksiyasi bilan. Admin boshqalarning shaxsiy kolleksiyalarini ro'yxatda ko'rmaydi, lekin id orqali ochadi. Javob: `Collection[]`.

### POST /collections

Ruxsat: Analyst+. Body: `{"name", "parent_id"}`. `parent_id: null` (yuqori daraja) faqat Admin uchun; aks holda ota kolleksiyaga `edit` kerak. Javob `201`: `Collection`. Xatolar: `403`, `404` (ota kolleksiya), `422` (chuqurlik).

### GET /collections/{collection_id}

Ruxsat: kolleksiyani ko'ra oladigan. Javob: `Collection` + ichidagilar:

```json
{"...": "Collection",
 "collections": [{"...": "Collection"}],
 "questions": [{"id": "uuid", "name": "Oylik savdo", "description": null, "viz_type": "line", "updated_at": "..."}],
 "dashboards": [{"id": "uuid", "name": "Savdo paneli", "description": null, "updated_at": "..."}]}
```

### PATCH /collections/{collection_id}

Ruxsat: kolleksiyaga `edit` (Analyst+). Body: `name` va/yoki `parent_id` (ko'chirish; yangi ota kolleksiyaga `edit` kerak, yuqori darajaga faqat Admin). Xatolar: `409` (shaxsiy kolleksiya), `422` (o'z ichiga ko'chirish, shaxsiy va umumiy orasida ko'chirish, chuqurlik).

### DELETE /collections/{collection_id}

Ruxsat: kolleksiyaga `edit` (Analyst+). Faqat bo'sh kolleksiya o'chiriladi. Javob `204`. Xato: `409` (ichida kolleksiya, savol yoki dashboard bor; shaxsiy kolleksiya).

### GET /collections/{collection_id}/permissions

Ruxsat: Admin. Javob: `[{"group_id": "uuid", "group_name": "Savdo bo'limi", "level": "view"}]`. Shaxsiy kolleksiyada `409`.

### PUT /collections/{collection_id}/permissions

Ruxsat: Admin. Ro'yxatni to'liq almashtiradi; ro'yxatda yo'q guruh kolleksiyani ko'rmaydi. Ichki kolleksiyalarga tarqalmaydi. Body: `{"permissions": [{"group_id": "uuid", "level": "edit"}]}`. Javob: yangilangan ro'yxat. Xatolar: `409` (shaxsiy), `422` (guruh topilmadi yoki takrorlangan).

## Dashboardlar

Dashboard kolleksiyada turadi va ruxsat faqat shu kolleksiyadan olinadi: `view` bilan ko'riladi va filtrlanadi, `edit` bilan (Analyst+) tahrirlanadi. **Dashboardni ko'ra olgan foydalanuvchi uning kartalari natijasini ham ko'radi**, hatto savolning o'z kolleksiyasiga yoki manbaga ruxsati bo'lmasa ham: Viewer ma'lumotni shu yo'l bilan ko'radi. Shuning uchun kartaga savol qo'shayotgan muharrir o'sha savolni ko'ra olishi tekshiriladi.

**Global filtrlar** (`filters`):

```json
[{"id": "sana", "name": "Sana", "type": "date",
  "default": {"op": "last_months", "value": 12}},
 {"id": "hudud", "name": "Hudud", "type": "category", "default": null}]
```

| `type` | Operatorlar (`op`) | `value` | Ulanadigan ustun turi |
|---|---|---|---|
| `date` | `between`, `last_days`, `last_months`, `this_month`, `this_year` | `["2024-01-01", "2024-12-31"]`, `30`, `null` | `date`, `datetime` |
| `category` | `eq`, `in` | `"Toshkent"`, `["Toshkent", "Samarqand"]` | `string`, `category`, `id`, `boolean` |
| `number` | `between`, `gte`, `lte`, `eq` | `[100, 500]`, `100` | `number` |
| `text` | `contains`, `eq` | `"mebel"` (katta-kichik harfga befarq) | `string`, `category` |
| `boolean` | `eq` | `true` | `boolean` |

`id`: `a-z`, `0-9`, `_`, `-`, 40 belgigacha, dashboard ichida noyob. Ko'pi bilan 20 ta filtr.

Qo'shimcha maydonlar (TZ v2):

| Maydon | Izoh |
|---|---|
| `field_id` | maydonlar katalogidagi maydon (`/semantic-fields`), turi filtr turi bilan bir xil bo'lishi kerak. Jadval ustidagi builder kartalarga maydonning shu jadvaldagi ustuni avtomatik ulanadi |
| `depends_on` | bog'liq (kaskad) filtr: ota-filtr id'lari, 5 tagacha. Faqat `category` va `text` turlari; o'ziga, noma'lum filtrga yoki aylana bog'lanish `422` |
| `required` | `true`: qiymat (yoki `default`) bo'lmasa kartalar `422 FILTER_REQUIRED` qaytaradi |

**Filtrni kartaga ulash:** kartaning `filter_mappings` maydoni `{filter_id: ustun nomi}`. Filtr faqat ulangan kartalarga ta'sir qiladi.

- Builder savol: manba jadval ustunlari (agregatsiya va guruhlashdan oldin qo'llanadi). Masalan, "oylar bo'yicha savdo" savolini `sana` filtri `ordered_at` ustuni orqali filtrlaydi.
- SQL savol: natija ustunlari (savol natijasi kamida bir marta ochilgan bo'lishi kerak, aks holda `422`) yoki SQL tegi: `{"viloyat": "{{viloyat}}"}`. Tegga `in`, `eq`, `contains`, `gte`, `lte` amallari qiymati beriladi; `between` va nisbiy sana amallari `422`.
- Filtrda `field_id` bo'lsa va kartada qo'lda ulanish bo'lmasa, ulanish maydon orqali olinadi. Kartadagi `effective_mappings` amalda qo'llanadigan ulanishlarni ko'rsatadi.

**Filtr holati URL'da:** frontend tanlangan qiymatlarni URL'da saqlaydi va har bir karta so'roviga yuboradi; shuning uchun havola boshqa foydalanuvchida ham bir xil natija beradi.

**Karta** (`cards[]`):

| Maydon | Izoh |
|---|---|
| `id` | mavjud karta; yangi karta uchun `null` |
| `card_type` | `viz` (savol) yoki `text` (markdown) |
| `question_id` | faqat `viz` |
| `text` | faqat `text`, 10 000 belgigacha |
| `layout` | `{"x": 0–11, "y": 0+, "w": 1–12, "h": 1–100}`, `x + w ≤ 12` (react-grid-layout) |
| `filter_mappings` | faqat `viz`, `{filter_id: ustun nomi}` yoki `{filter_id: "{{teg}}"}` |

Ko'pi bilan 50 ta karta.

**Dashboard**

```json
{"id": "uuid", "name": "Savdo paneli", "description": null, "collection_id": "uuid", "refresh_interval": 5,
 "created_by": "uuid", "created_at": "...", "updated_at": "...", "can_edit": true,
 "filters": [{"id": "sana", "name": "Sana", "type": "date", "default": null, "field_id": null,
              "depends_on": [], "required": false}],
 "cards": [{"id": "uuid", "card_type": "viz", "question_id": "uuid",
            "question": {"id": "uuid", "name": "Oylik savdo", "description": null, "viz_type": "line",
                         "viz_settings": {}, "result_columns": [{"name": "ordered_at", "type": "date"}]},
            "text": null, "layout": {"x": 0, "y": 0, "w": 6, "h": 4}, "filter_mappings": {"sana": "ordered_at"},
            "effective_mappings": {"sana": "ordered_at", "hudud": "region"}}]}
```

`refresh_interval`: avto-yangilanish, daqiqa: `0` (o'chirilgan), `1`, `5`, `15`, `60`. Kartadagi `question` savolning SQL'i va `query_spec`'isiz keladi; savol o'chirilgan bo'lsa `question_id` va `question` `null`.

### GET /dashboards

Ruxsat: hamma. Ko'ra oladigan dashboardlar, nomi bo'yicha. Query: `search` (nomida bor), `collection_id`. Javob: kartalar va filtrlarsiz qisqa ko'rinish.

### POST /dashboards

Ruxsat: Analyst+. Body: `name`, `description`, `collection_id` (`null`: shaxsiy kolleksiya; aks holda `edit` kerak), `filters`, `refresh_interval`, `cards` (`id` siz). Javob `201`: `Dashboard`. Xatolar: `403`, `404` (kolleksiya yoki savol), `422` (karta, filtr yoki ulanish noto'g'ri; `details` da `card` - kartaning tartib raqami, `column`, `available`).

### GET /dashboards/{dashboard_id}

Ruxsat: kolleksiyani ko'ra oladigan. Javob: `Dashboard`.

### PATCH /dashboards/{dashboard_id}

Ruxsat: kolleksiyaga `edit` (Analyst+). Faqat berilgan maydonlar o'zgaradi. `cards` berilsa, ro'yxat **to'liq almashtiriladi**: `id` si bor kartalar yangilanadi, yo'qlari yaratiladi, ro'yxatda yo'q kartalar o'chiriladi (grid muharriri butun layoutni bitta so'rovda saqlaydi). Faqat `filters` berilsa, o'chirilgan filtrlarning kartalardagi ulanishlari avtomatik olib tashlanadi. `collection_id` o'zgarsa, yangi kolleksiyaga `edit` kerak. Javob: `Dashboard`.

### DELETE /dashboards/{dashboard_id}

Ruxsat: kolleksiyaga `edit` (Analyst+). Javob `204`.

### POST /dashboards/{dashboard_id}/cards/{card_id}/results

Ruxsat: dashboardni ko'ra oladigan (Viewer ham). Har bir karta alohida va parallel so'raladi: xato bo'lsa faqat o'sha karta xato ko'rsatadi.

```json
{"filters": {"sana": {"op": "between", "value": ["2024-01-01", "2024-12-31"]}, "hudud": null},
 "execution_id": "uuid", "use_cache": true}
```

`filters` da berilmagan filtr uchun uning `default` qiymati ishlatiladi, `null` esa filtrni o'chiradi (`required` filtrni o'chirib bo'lmaydi: `422 FILTER_REQUIRED`). Javob: `/query/run` natijasi (`RunOut`); `sql` manbaga ruxsati yo'qlarga `null`. Natija savolning `cache_ttl` i bilan keshlanadi, bajarish `query_executions` ga yoziladi; to'xtatish `POST /query/{execution_id}/cancel`. Xatolar: `404` (karta, savol o'chirilgan, manba yo'q), `422` (dashboardda yo'q filtr, filtr turiga mos kelmaydigan operator yoki qiymat), `400 QUERY_TIMEOUT` / `QUERY_FAILED`.

### GET /dashboards/{dashboard_id}/cards/{card_id}/export

Ruxsat: dashboardni ko'ra oladigan. Karta natijasini joriy filtrlar bilan yuklab olish. Query: `format` (`csv` / `xlsx`), `filters` - `/results` dagi `filters` obyekti JSON matn sifatida (URL-encode qilinadi). Fayl formati va audit `GET /questions/{question_id}/export` dagi kabi. Xato: `422` (`filters` JSON noto'g'ri).

### GET /dashboards/{dashboard_id}/filters/{filter_id}/values

Ruxsat: dashboardni ko'ra oladigan. Kategoriya filtri dropdown'i uchun: shu filtr ulangan jadval ustunlarining keshlangan qiymatlari birlashmasi, 1000 tagacha. Javob: `{"filter_id": "hudud", "values": ["Samarqand", "Toshkent"]}`; qiymatlar keshlanmagan bo'lsa (1000 dan ko'p, hali skanerlanmagan yoki faqat SQL savollarga ulangan) `values: null`, frontend erkin matn maydonini ko'rsatadi. Xato: `404` (filtr yo'q).

### POST /dashboards/{dashboard_id}/filters/{filter_id}/values

Ruxsat: dashboardni ko'ra oladigan. Bog'liq (kaskad) filtr va qidiruvli dropdown uchun: qiymatlar bazadan `SELECT DISTINCT` bilan olinadi, 5 daqiqa keshlanadi, 1000 tagacha.

```json
{"filters": {"viloyat": {"op": "in", "value": ["Toshkent"]}}, "q": "chil"}
```

`filters`: joriy filtr qiymatlari (berilmasa `default`); faqat `depends_on` dagi ota-filtrlar qo'llanadi. `q`: qiymat ichida bor (katta-kichik harfga befarq). Qiymatlar shu filtr ulangan, jadval ustidagi builder kartalarning jadvallaridan yig'iladi; ota-filtr ulanmagan jadval o'tkazib yuboriladi. Bunday karta bo'lmasa, keshlangan qiymatlar qaytadi (`GET` dagidek, `q` bilan filtrlangan). Javob: `{"filter_id": "tuman", "values": ["Chilonzor", ...]}`. Xatolar: `404` (filtr yo'q), `422` (filtr turi `category` yoki `text` emas).

## Maydonlar katalogi (semantic fields)

Maydon bir nechta jadvaldagi ustunlarni bitta mantiqiy nomga birlashtiradi (masalan "Viloyat" = `sales.region`, `branches.region`). Dashboard filtri maydonga ulansa (`field_id`), har bir kartada maydonning o'sha jadvaldagi ustuni ishlatiladi. Keyingi bosqichlarda cross-filter, drill va RLS ham maydonga tayanadi.

```json
{"id": "uuid", "name": "Viloyat", "type": "category", "description": null,
 "columns": [{"column_id": "uuid", "column": "region", "semantic_type": "string", "table_id": "uuid",
              "table": "sales", "schema_name": "public", "data_source_id": "uuid", "is_active": true}],
 "created_at": "...", "updated_at": "..."}
```

`type`: `category`, `date`, `number`, `text`, `boolean`. Ulanadigan ustun turlari dashboard filtri jadvalidagidek. `is_active: false`: ustun yoki jadval manbada o'chirilgan. Ustun yoki jadval sinxronizatsiyada butunlay o'chsa, bog'lanish ham o'chadi.

### GET /semantic-fields

Ruxsat: Analyst+. Tashkilot maydonlari, nomi bo'yicha.

### POST /semantic-fields

Ruxsat: Admin. Body: `{"name": "Viloyat", "type": "category", "description": null, "column_ids": ["uuid"]}` (200 tagacha ustun). Javob `201`. Xatolar: `409` (nom band), `422` (ustun topilmadi yoki turi mos emas: `details.column_ids`, `details.allowed`).

### GET /semantic-fields/{field_id}

Ruxsat: Analyst+. Xato: `404`.

### PATCH /semantic-fields/{field_id}

Ruxsat: Admin. Faqat berilgan maydonlar o'zgaradi; `column_ids` berilsa ro'yxat to'liq almashtiriladi. `type` o'zgarsa, ustunlar yangi turga mosligi qayta tekshiriladi. Xatolar: `404`, `409`, `422`.

### DELETE /semantic-fields/{field_id}

Ruxsat: Admin. Javob `204`. Maydon biror dashboard filtrida ishlatilsa `422` (`details.dashboards`).

## Qidiruv

### GET /search

Ruxsat: hamma. Query: `q` (1–200 belgi, nomida bor, katta-kichik harf farqsiz), `limit` (1–100, standart 50). Faqat foydalanuvchi ko'ra oladigan savol, dashboard va kolleksiyalar; avval nomi `q` bilan boshlanadiganlar.

```json
[{"type": "dashboard", "id": "uuid", "name": "Savdo paneli", "description": null,
  "collection_id": "uuid", "updated_at": "..."}]
```

`type`: `question`, `dashboard`, `collection` (kolleksiya uchun `collection_id` - ota kolleksiya).

## Background vazifalar

Uzoq jarayonlar (sinxronizatsiya, skanerlash, import) `202` va `job_id` qaytaradi, natija shu endpoint orqali so'raladi.

### GET /jobs/{job_id}

Ruxsat: vazifani boshlagan foydalanuvchi yoki Admin; boshqalarga `404`.

```json
{"id": "uuid", "type": "import", "target_id": "uuid", "status": "success", "progress": 100,
 "result": {"rows_imported": 1250, "row_count": 1250, "warnings": [], "table_id": "uuid"},
 "error": null, "created_at": "...", "started_at": "...", "finished_at": "..."}
```

`type`: `sync`, `scan`, `import`. `status`: `queued` → `running` → `success` / `failed`. Xatoda `error` - foydalanuvchiga matn, `result.details` - qo'shimcha ma'lumot. `sync` natijasi: `{"schemas", "tables", "columns"}`; `scan`: `{"tables", "failed"}`.

## Audit va servis

### GET /audit-log

Ruxsat: Admin. Yozuvlar yangisidan eskisiga qarab keladi.

| Query | Izoh |
|---|---|
| `user_id` | amalni bajargan foydalanuvchi |
| `action` | quyidagi ro'yxatdan |
| `entity_type` | `organization`, `user`, `group`, `data_source`, `file`, `question`, `collection`, `dashboard` |
| `date_from`, `date_to` | ISO 8601, chegaralar kiradi; zonasiz bo'lsa UTC |
| `limit` | 1–200, standart 50 |
| `offset` | standart 0 |

`action`: `semantic_field.created`, `semantic_field.updated`, `semantic_field.deleted`, `auth.login_success`, `auth.login_failed`, `auth.logout`, `system.setup_completed`, `user.created`, `user.updated`, `user.role_changed`, `user.password_reset`, `user.deactivated`, `group.created`, `group.updated`, `group.deleted`, `group.member_added`, `group.member_removed`, `datasource.created`, `datasource.updated`, `datasource.deleted`, `datasource.permissions_changed`, `datasource.sync_requested`, `file.uploaded`, `file.import_requested`, `file.replaced`, `file.appended`, `file.deleted`, `question.created`, `question.updated`, `question.deleted`, `question.exported`, `collection.created`, `collection.updated`, `collection.deleted`, `collection.permissions_changed`, `dashboard.created`, `dashboard.updated`, `dashboard.deleted`.

```json
{"items": [{"id": "uuid", "created_at": "2026-12-13T10:00:00Z", "user_id": "uuid", "user_email": "admin@company.uz",
            "action": "user.created", "entity_type": "user", "entity_id": "uuid",
            "details": {"email": "ali@company.uz", "role": "analyst"}, "ip": "10.0.0.5"}],
 "total": 1, "limit": 50, "offset": 0}
```

Noma'lum email bilan login urinishida `user_id` va `user_email` `null` bo'ladi.

### GET /health

Ruxsat: ochiq. Javob `200`: `{"status": "ok", "version": "0.1.0", "checks": {"database": "ok", "redis": "ok", "worker": "ok"}}`. Redis sozlanmagan bo'lsa `redis` va `worker` `"disabled"` (vazifalar so'rov ichida bajariladi). Navbatda birorta RQ worker bo'lmasa `worker: "error"`. Biror tekshiruv `error` bo'lsa, `503` va `status: "degraded"`.
