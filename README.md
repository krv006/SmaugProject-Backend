# SmaugProject — Backend

BI platforma MVP backend'i: SQL bazalar va Excel/CSV fayllar ustida so'rov, vizualizatsiya va dashboard.
**FastAPI · SQLAlchemy 2.0 · Alembic · PostgreSQL · Redis**

To'liq texnik topshiriq (TZ) `api-docs` branch'ida: `docs/` papkasi.

## Holat

| Bosqich | Mazmuni | Holat |
|---|---|---|
| 1. Poydevor | Config, metadata DB, Alembic, auth (JWT + cookie), rollar, users/groups, audit log, Docker | ✅ |
| 2. Ma'lumot | SQL ulanishlar (PostgreSQL, MySQL, MSSQL), sxema sync, skanerlash, fayl yuklash (DuckDB), worker + scheduler | ✅ |
| 3. So'rovlar | SQL muharriri, validator, query builder, kesh, tarix, saqlangan so'rovlar va grafik sozlamalari (backend; UI frontend jamoasida) | ✅ |
| 4. Dashboard | Kolleksiyalar va ruxsatlar, dashboard (12 ustunli grid, viz/matn kartalari, global filtrlar, avto-yangilanish), CSV/XLSX eksport, qidiruv | ✅ |

## Makefile (Linux)

Linux'da hamma ishlar `make` orqali bajariladi. To'liq ro'yxat: `make help`.

| Buyruq | Vazifasi |
|---|---|
| `make install` | `.venv` yaratish, paketlarni o'rnatish, `.env` nusxalash |
| `make db-up` / `make db-down` | Lokal PostgreSQL + Redis (Docker) |
| `make migrate` | Migratsiyalarni bajarish |
| `make migration m="izoh"` | Yangi migratsiya yaratish |
| `make run` | API'ni hot reload bilan ishga tushirish |
| `make check` | lint + mypy + testlar (push'dan oldin) |
| `make env` | `deploy/.env` yaratish, sirlarni generatsiya qilish |
| `make up` / `make down` | Production servislarini ishga tushirish / to'xtatish |
| `make ps` / `make logs s=api` | Holat va loglar |
| `make health` | `/health` tekshiruvi |
| `make update` | `git pull` + qayta build + ishga tushirish |
| `make backup` | Baza (`pg_dump`) va storage zaxirasi `backups/` ga (14 kundan eskilari o'chadi) |
| `make server-install d=domen` | Toza serverga o'rnatish (`deploy/install.sh`) |
| `make shell` / `make dbshell` | API konteyneri / psql konsoli |

### Lokal (Linux)

```bash
make install
make db-up
make migrate
make run
```

### Serverda birinchi marta

```bash
git clone https://github.com/krv006/SmaugProject-Backend.git smaug && cd smaug
sudo deploy/install.sh --domain bi.company.uz --email admin@company.uz
```

`install.sh` serverni tekshiradi, sirlarni generatsiya qiladi, HTTPS sertifikatini sozlaydi (Let's Encrypt, o'z-o'zidan imzolangan yoki tashkilot sertifikati), hamma servislarni ishga tushiradi va kunlik zaxira cron'ini qo'shadi. Internetsiz o'rnatish va boshqa variantlar: [deploy/README.md](deploy/README.md).

## Lokal ishga tushirish (Windows)

```powershell
# 1. Virtual muhit va paketlar
py -3.13 -m venv .venv
.venv\Scripts\pip install -r requirements-dev.txt

# 2. Sozlamalar
copy .env.example .env

# 3. PostgreSQL va Redis (Docker Desktop yoqilgan bo'lishi kerak)
docker compose -f deploy/docker-compose.dev.yml up -d

# 4. Migratsiyalar va server
.venv\Scripts\alembic upgrade head
.venv\Scripts\fastapi dev app/main.py
```

Swagger: http://127.0.0.1:8000/docs. Birinchi ochilishda `POST /api/v1/setup` bilan tashkilot va birinchi Admin yaratiladi.

## Production (Docker Compose)

Docker va deploy uchun kerak bo'ladigan hamma fayllar [`deploy/`](deploy/README.md) papkasida.

```bash
make env   # yoki: cd deploy && cp .env.example .env va sirlarni qo'lda to'ldiring
make up    # yoki: cd deploy && docker compose up -d --build
```

Migratsiyalar konteyner ishga tushganda avtomatik bajariladi. Batafsil: [deploy/README.md](deploy/README.md).

## Tekshiruvlar

```powershell
.venv\Scripts\pytest
.venv\Scripts\ruff check .
.venv\Scripts\ruff format --check .
.venv\Scripts\mypy app
```

Shu tekshiruvlar GitHub Actions'da (`.github/workflows/ci.yml`) PostgreSQL bilan ham ishlaydi.

## API

Barcha yo'llar `/api/v1` prefiksi bilan. To'liq hujjat `api-docs` branch'ida: [docs/API.md](https://github.com/krv006/SmaugProject-Backend/blob/api-docs/docs/API.md), [docs/openapi.json](https://github.com/krv006/SmaugProject-Backend/blob/api-docs/docs/openapi.json). Sxema `python -m app.core.export_openapi` bilan yaratiladi.

| Metod | Yo'l | Vazifasi | Rol |
|---|---|---|---|
| GET | `/setup/status` | Setup kerakmi | Ochiq |
| POST | `/setup` | Tashkilot + birinchi Admin | Ochiq (faqat bir marta) |
| POST | `/auth/login` | Login, access + refresh token (httpOnly cookie) | Ochiq |
| POST | `/auth/refresh` | Tokenni yangilash | Refresh cookie |
| POST | `/auth/logout` | Chiqish, barcha tokenlarni bekor qilish | Hamma |
| GET, PATCH | `/me` | Joriy foydalanuvchi | Hamma |
| GET, POST | `/users` | Foydalanuvchilar ro'yxati, yaratish | Admin |
| GET, PATCH, DELETE | `/users/{id}` | Ko'rish, tahrirlash (rol, parol tiklash), faolsizlantirish | Admin |
| GET, POST | `/groups` | Guruhlar | Admin |
| GET, PATCH, DELETE | `/groups/{id}` | Guruh (a'zolari bilan) | Admin |
| POST | `/groups/{id}/members` | A'zo qo'shish | Admin |
| DELETE | `/groups/{id}/members/{user_id}` | A'zoni olib tashlash | Admin |
| GET | `/audit-log` | Audit log: `user_id`, `action`, `entity_type`, `date_from`, `date_to`, `limit` (≤200), `offset` | Admin |
| GET | `/health` | DB, Redis va worker holati | Ochiq |
| GET, POST | `/data-sources` | Manbalar (Analyst: ruxsat berilganlari), yangi manba | Analyst+ / Admin |
| POST | `/data-sources/test` | Saqlamasdan ulanishni va read-only'ni tekshirish | Admin |
| GET, PATCH, DELETE | `/data-sources/{id}` | Ko'rish, tahrirlash (qayta tekshiruv + sync), o'chirish | Analyst+ / Admin |
| POST | `/data-sources/{id}/sync` | Qo'lda sinxronlash → 202, `job_id` | Admin |
| GET | `/data-sources/{id}/schema` | Sxema → jadval → ustun daraxti | Analyst+ |
| GET, PUT | `/data-sources/{id}/permissions` | Guruhlarga `none` / `query_builder` / `sql` | Admin |
| GET | `/tables/{id}/preview` | Birinchi 100 qator + ustun statistikasi | Analyst+ |
| GET | `/columns/{id}/values` | Filtr uchun keshlangan qiymatlar | Analyst+ |
| POST | `/files/upload` | Fayl yuklash (.csv, .tsv, .xlsx, .xls, 200 MB gacha) | Analyst+ |
| GET | `/files`, `/files/{id}` | Fayllar va import holati | Analyst+ |
| GET | `/files/{id}/inspect` | Varaqlar, preview, aniqlangan turlar | Analyst+ |
| POST | `/files/{id}/import` | Sozlamalar bilan import → 202, har varaqqa `job_id` | Analyst+ (egasi) |
| POST | `/files/{id}/replace`, `/files/{id}/append` | Jadvalni almashtirish / qatorlar qo'shish → 202 | Analyst+ (egasi) |
| DELETE | `/files/{id}` | Jadval va faylni o'chirish | Analyst+ (egasi) |
| GET | `/jobs/{id}` | Background vazifa holati | Egasi yoki Admin |
| POST | `/query/run` | SQL yoki builder so'rovini bajarish | Analyst+ (`sql` / `query_builder`) |
| POST | `/query/compile` | `query_spec` dan SQL (bajarilmaydi) | Analyst+ |
| POST | `/query/{execution_id}/cancel` | Bajarilayotgan so'rovni to'xtatish | Egasi yoki Admin |
| GET | `/query/history` | O'zining oxirgi 100 so'rovi | Analyst+ |
| GET, POST | `/questions` | Saqlangan so'rovlar | Hamma / Analyst+ |
| GET, PATCH, DELETE | `/questions/{id}` | Ko'rish, tahrirlash, o'chirish | Ruxsatga qarab |
| POST | `/questions/{id}/results` | Saqlangan so'rov natijasi (kesh bilan) | Ruxsatga qarab |
| GET | `/questions/{id}/export?format=csv\|xlsx` | Natijani faylga yuklab olish | Ruxsatga qarab |
| GET, POST | `/collections` | Ko'rinadigan kolleksiyalar (shaxsiy ham), yangi kolleksiya | Hamma / Analyst+ |
| GET, PATCH, DELETE | `/collections/{id}` | Ichidagilar bilan ko'rish, nomlash, ko'chirish, bo'shini o'chirish | Ruxsatga qarab |
| GET, PUT | `/collections/{id}/permissions` | Guruhlarga `view` / `edit` | Admin |
| GET, POST | `/dashboards` | Dashboardlar, yangi dashboard | Hamma / Analyst+ |
| GET, PATCH, DELETE | `/dashboards/{id}` | Filtrlar, kartalar va layout bilan | Ruxsatga qarab |
| POST | `/dashboards/{id}/cards/{card_id}/results` | Karta natijasi dashboard filtrlari bilan | Kolleksiyani ko'ra oladigan |
| GET | `/dashboards/{id}/cards/{card_id}/export` | Karta natijasi (filtrlar bilan) CSV/XLSX'ga | Kolleksiyani ko'ra oladigan |
| GET | `/dashboards/{id}/filters/{filter_id}/values` | Kategoriya filtri qiymatlari | Kolleksiyani ko'ra oladigan |
| GET | `/search?q=` | So'rov, dashboard va kolleksiyalarni nomi bo'yicha qidirish | Hamma |

Xato formati: `{"error": {"code": "AUTH_INVALID", "message": "...", "details": {}}}`

## Loglar

Ilova stdout'ga bitta qatorli JSON loglar yozadi. Har bir so'rov uchun `request_id`, `method`, `path` (query string'siz), `status`, `duration_ms`, `ip`, `user_id` yoziladi. Javobdagi `X-Request-ID` header'i shu `request_id` ga teng. Daraja: `LOG_LEVEL`.

Tahlil qilish (fayl yoki stdin):

```bash
fastapi dev app/main.py > app.log 2>&1
python -m app.core.log_parser app.log                    # xulosa: statuslar, IP'lar, sekin yo'llar
python -m app.core.log_parser app.log --status 5xx --show
python -m app.core.log_parser app.log --min-ms 500 --since 2026-12-13T09:00:00+05:00 --show
docker compose -f deploy/docker-compose.yml logs --no-log-prefix api | python -m app.core.log_parser
```

## Papka tuzilishi

```text
app/
├── core/          # config, database, security (argon2, JWT), crypto (AES-GCM), errors
├── db/            # Base, mixin'lar, barcha modellar (Alembic uchun)
├── auth/          # setup, login, refresh, logout, me, rate-limit, rol tekshiruvi
├── users/         # foydalanuvchilar va guruhlar
├── collections/   # kolleksiyalar va ularning ruxsatlari
├── audit/         # audit log
├── datasources/   # manbalar: drayverlar, read-only tekshiruvi, sxema sync, skanerlash, ruxsatlar
├── files/         # yuklash, o'qish/tozalash (CSV, XLSX, XLS), DuckDB importi
├── jobs/          # Job modeli, RQ vazifalari, scheduler
├── query/         # SQL validator, query builder kompilyatori, bajarish, kesh, tarix
├── questions/     # saqlangan so'rovlar, ularga ruxsat, CSV/XLSX eksport
├── dashboards/    # dashboardlar, kartalar, global filtrlar
├── search/        # /search
└── health/        # /health
alembic/           # migratsiyalar
deploy/            # Dockerfile, docker-compose (prod + dev), nginx, certbot, entrypoint, .env.example
tests/             # pytest
```
