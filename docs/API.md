# SmaugProject API (1-bosqich)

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

| Rol | Qiymat | 1-bosqichda |
|---|---|---|
| Admin | `admin` | hamma endpoint'lar |
| Analyst | `analyst` | auth va `/me` |
| Viewer | `viewer` | auth va `/me` |

## Xatolar

```json
{"error": {"code": "VALIDATION_ERROR", "message": "So'rov ma'lumotlari noto'g'ri",
           "details": {"errors": [{"loc": ["body", "password"], "msg": "...", "type": "value_error"}]}}}
```

| HTTP | `code` | Qachon |
|---|---|---|
| 401 | `AUTH_INVALID` | token yo'q, yaroqsiz yoki bekor qilingan; email yoki parol noto'g'ri |
| 403 | `FORBIDDEN` | rol yetarli emas; setup takroran chaqirildi |
| 404 | `NOT_FOUND` | obyekt yoki yo'l topilmadi |
| 405 | `VALIDATION_ERROR` | metod qo'llab-quvvatlanmaydi |
| 409 | `CONFLICT` | takroriy email/nom, oxirgi Admin, o'zini o'chirish |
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

## Audit va servis

### GET /audit-log

Ruxsat: Admin. Yozuvlar yangisidan eskisiga qarab keladi.

| Query | Izoh |
|---|---|
| `user_id` | amalni bajargan foydalanuvchi |
| `action` | quyidagi ro'yxatdan |
| `entity_type` | `organization`, `user`, `group` |
| `date_from`, `date_to` | ISO 8601, chegaralar kiradi; zonasiz bo'lsa UTC |
| `limit` | 1–200, standart 50 |
| `offset` | standart 0 |

`action`: `auth.login_success`, `auth.login_failed`, `auth.logout`, `system.setup_completed`, `user.created`, `user.updated`, `user.role_changed`, `user.password_reset`, `user.deactivated`, `group.created`, `group.updated`, `group.deleted`, `group.member_added`, `group.member_removed`.

```json
{"items": [{"id": "uuid", "created_at": "2026-12-13T10:00:00Z", "user_id": "uuid", "user_email": "admin@company.uz",
            "action": "user.created", "entity_type": "user", "entity_id": "uuid",
            "details": {"email": "ali@company.uz", "role": "analyst"}, "ip": "10.0.0.5"}],
 "total": 1, "limit": 50, "offset": 0}
```

Noma'lum email bilan login urinishida `user_id` va `user_email` `null` bo'ladi.

### GET /health

Ruxsat: ochiq. Javob `200`: `{"status": "ok", "version": "0.1.0", "checks": {"database": "ok", "redis": "ok"}}`. Redis sozlanmagan bo'lsa `redis: "disabled"`. Biror tekshiruv `error` bo'lsa, `503` va `status: "degraded"`.
