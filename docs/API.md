# SmaugProject API (1–2-bosqich)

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

Rol, parol o'zgarsa, foydalanuvchi faolsizlantirilsa yoki logout qilsa, uning **barcha** tokenlari bekor bo'ladi.

## Rollar

| Rol | Qiymat | Ruxsatlar |
|---|---|---|
| Admin | `admin` | hamma endpoint'lar |
| Analyst | `analyst` | auth, `/me`, ruxsat berilgan manbalarni ko'rish, fayl yuklash va o'z fayllarini boshqarish, o'z vazifalari |
| Viewer | `viewer` | auth, `/me`, `/columns/{column_id}/values` |

## Xatolar

```json
{"error": {"code": "VALIDATION_ERROR", "message": "So'rov ma'lumotlari noto'g'ri",
           "details": {"errors": [{"loc": ["body", "password"], "msg": "...", "type": "value_error"}]}}}
```

| HTTP | `code` | Qachon |
|---|---|---|
| 400 | `CONNECTION_FAILED` | manbaga ulanib bo'lmadi; `details.reason` ga qarang |
| 400 | `QUERY_TIMEOUT`, `QUERY_FAILED` | manbada so'rov (preview) bajarilmadi |
| 401 | `AUTH_INVALID` | token yo'q, yaroqsiz yoki bekor qilingan; email yoki parol noto'g'ri |
| 403 | `FORBIDDEN` | rol yoki manba ruxsati yetarli emas; boshqa foydalanuvchining faylini o'zgartirish; setup takroran chaqirildi |
| 404 | `NOT_FOUND` | obyekt yoki yo'l topilmadi |
| 405 | `VALIDATION_ERROR` | metod qo'llab-quvvatlanmaydi |
| 409 | `CONFLICT` | takroriy email/nom, oxirgi Admin, o'zini o'chirish, fayl allaqachon import qilingan |
| 413 | `FILE_TOO_LARGE` | fayl `FILE_MAX_MB` dan katta |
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

**Kirish darajasi** (`access_level`): Admin hamma manbada `sql`. Analyst guruhlari orqali berilgan eng yuqori daraja (`none` / `query_builder` / `sql`); ichki "Yuklangan fayllar" manbasida doim `sql`. Viewer manbalarga kirmaydi (`403`), faqat `GET /columns/{column_id}/values` ishlaydi.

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

Ruxsat: hamma rol (dashboard filtrlari uchun). Javob: `{"column_id": "uuid", "values": ["Samarqand", "Toshkent"]}`. Matn va mantiqiy ustunlarda birinchi 1000 ta noyob qiymat, kuniga bir marta yangilanadi. 1000 dan ko'p yoki hali skanerlanmagan bo'lsa `values: null`.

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
| `entity_type` | `organization`, `user`, `group`, `data_source`, `file` |
| `date_from`, `date_to` | ISO 8601, chegaralar kiradi; zonasiz bo'lsa UTC |
| `limit` | 1–200, standart 50 |
| `offset` | standart 0 |

`action`: `auth.login_success`, `auth.login_failed`, `auth.logout`, `system.setup_completed`, `user.created`, `user.updated`, `user.role_changed`, `user.password_reset`, `user.deactivated`, `group.created`, `group.updated`, `group.deleted`, `group.member_added`, `group.member_removed`, `datasource.created`, `datasource.updated`, `datasource.deleted`, `datasource.permissions_changed`, `datasource.sync_requested`, `file.uploaded`, `file.import_requested`, `file.replaced`, `file.appended`, `file.deleted`.

```json
{"items": [{"id": "uuid", "created_at": "2026-12-13T10:00:00Z", "user_id": "uuid", "user_email": "admin@company.uz",
            "action": "user.created", "entity_type": "user", "entity_id": "uuid",
            "details": {"email": "ali@company.uz", "role": "analyst"}, "ip": "10.0.0.5"}],
 "total": 1, "limit": 50, "offset": 0}
```

Noma'lum email bilan login urinishida `user_id` va `user_email` `null` bo'ladi.

### GET /health

Ruxsat: ochiq. Javob `200`: `{"status": "ok", "version": "0.1.0", "checks": {"database": "ok", "redis": "ok", "worker": "ok"}}`. Redis sozlanmagan bo'lsa `redis` va `worker` `"disabled"` (vazifalar so'rov ichida bajariladi). Navbatda birorta RQ worker bo'lmasa `worker: "error"`. Biror tekshiruv `error` bo'lsa, `503` va `status: "degraded"`.
