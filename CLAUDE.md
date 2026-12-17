# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

SmaugProject backend: BI platforma MVP (FastAPI, sync SQLAlchemy 2.0, Alembic, PostgreSQL, Redis). MVP'ning 4 bosqichi ham tayyor: poydevor (auth, users/groups, audit, loglar), ma'lumot (manbalar, fayllar, worker), so'rovlar (SQL muharriri, builder, saqlangan so'rovlar) va dashboard (kolleksiyalar, dashboardlar, eksport, qidiruv). UI alohida jamoada; bosqichlar jadvali `README.md` da. To'liq TZ `main` da emas: `git show origin/api-docs:docs/TZ.md`.

Koddagi izohlar va foydalanuvchiga qaytadigan xabarlar o'zbek tilida yoziladi.

## Buyruqlar

```bash
python3.13 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env                                      # faqat .env hali bo'lmasa
docker compose -f deploy/docker-compose.dev.yml up -d     # postgres + redis
alembic upgrade head
fastapi dev app/main.py

pytest                                                    # PostgreSQL kerak emas (SQLite xotirada)
pytest tests/test_auth.py::test_login_rate_limit          # bitta test
ruff check . && ruff format --check . && mypy app
alembic revision --autogenerate -m "..."                  # model o'zgargandan keyin
alembic check                                             # model va migratsiya mosligi
```

Linux'da shu ishlar `Makefile` orqali ham bajariladi (`make help`): `make install`, `make db-up`, `make migrate`, `make run`, `make check`. Server buyruqlari (`make env/up/update/backup`) `deploy/` compose'i bilan ishlaydi.

CI (`.github/workflows/ci.yml`) shu tekshiruvlarga qo'shimcha PostgreSQL'da `upgrade head` → `check` → `downgrade base` bajaradi. Testlar jadvallarni `create_all` bilan yaratadi, shuning uchun unutilgan migratsiya faqat `alembic check` da bilinadi.

## Arxitektura

Modullar mavzu bo'yicha (`app/auth/`, `app/users/`, `app/audit/`, …): har birida `router.py`, kerak bo'lsa `schemas.py`, `service.py`, `models.py`. Router `app/main.py` dagi `create_app()` da `API_PREFIX` bilan ulanadi.

- **Yangi model:** `app/db/base.py` dagi `Base`, `IdMixin`, `TimestampMixin` dan foydalaning va `app/db/models.py` ga import qiling (Alembic shu yerdan o'qiydi). JSON ustunlar uchun `JSONType`, chunki testlar SQLite'da ishlaydi.
- **Endpoint'lar `def`, `async def` emas:** manba drayverlari sinxron (TZ talabi). `get_db()` avtomatik `commit` qilmaydi.
- **Ruxsat:** `app/auth/deps.py` dagi `AdminUser`, `AnalystUser`, `CurrentUser`, `DbSession`. Ma'lumotlar `org_id` bo'yicha cheklanadi; boshqa tashkilot obyekti uchun 404 qaytariladi.
- **Xatolar:** `HTTPException` o'rniga `AppError` va `ErrorCode` (`app/core/errors.py`). Javob formati: `{"error": {"code", "message", "details"}}`.
- **Audit:** muhim harakatdan keyin `write_audit(...)` chaqiriladi, u faqat sessiyaga qo'shadi, `commit` chaqiruvchida. Yangi amal `AuditAction` ga qo'shiladi.
- **Tokenlar:** JWT httpOnly cookie'da (Bearer header ham qabul qilinadi). Bekor qilish `User.token_version` ni oshirish orqali: rol, parol yoki faollik o'zgarsa, oshirishni unutmang.
- **Loglar:** `app/core/logs.py` (JSON, stdout), `app/core/log_parser.py` (tahlil, sozlamalarsiz ishlaydi). Query string, so'rov tanasi, header va sirlarni logga yozmang. DB engine'da `hide_parameters=True`.
- **Background vazifalar:** `app/jobs/`. Endpoint `create_job(...)` qiladi, `commit` dan keyin `enqueue(job.id)`; javob 202 va `job_id`. Vazifa kodi `app/jobs/tasks.py` da, o'z sessiyasini `database.SessionLocal()` orqali ochadi. `REDIS_URL` bo'sh bo'lsa (testlar, lokal) vazifa so'rovning o'zida bajariladi. Worker jarayoni `app.db.models` ni import qilishi shart (FK'lar uchun).
- **Manbalar:** drayver URL'i va read-only sessiya `app/datasources/drivers.py` da; engine'lar `get_engine(ds)` bilan keshlanadi, manba o'zgarsa `dispose_engine`. Ulanish xatosi `classify_error` orqali `reason` ga aylanadi. Parol `secret_encrypted` da AES-GCM bilan, API javobida hech qachon qaytmaydi. Kirish darajasi `access_level()` (Admin: sql, Analyst: guruh ruxsati, fayllar manbasida doim sql, Viewer: none).
- **Fayllar:** har bir import qilingan jadval alohida DuckDB faylida (`storage/duckdb/{file_id}.duckdb`, jadval nomi `data`), TZ'dagi bitta `files.duckdb` emas: DuckDB'ga yozish paytida boshqa jarayon o'qiy olmaydi. Faqat worker yozadi, API `read_only=True` bilan ochadi; yangilash vaqtinchalik faylni `os.replace` bilan almashtiradi. Testlar `tests/test_datasources.py` da tashqi baza o'rniga SQLite faylni `drivers.build_url` ni almashtirib ishlatadi.
- **So'rovlar:** oqim `app/query/service.py` da: tayyorlash (`prepare_sql` / `prepare_builder`), keyin `run` (kesh, `QueryExecution` logi, bajarish). Bazaga foydalanuvchining xom SQL'i hech qachon yuborilmaydi, faqat `validator.py` daraxtidan qayta yig'ilgani: yangi kirish yo'li qo'shsangiz, shu yo'ldan o'tsin. Builder qiymatlari faqat bind parametr. DuckDB'da foydalanuvchi SQL'i faqat `executor.py` sandbox'ida (`enable_external_access=false`) bajariladi. Kesh va to'xtatish bayrog'i `app/query/store.py` da (Redis yoki xotira). SQLite testlari PostgreSQL'ga xos xatti-harakatni (cancel, `median`, sana qadami) tekshirmaydi.
- **Saqlangan so'rov ruxsati:** `app/questions/service.py` (`can_view`, `can_edit`). Manba ruxsati yo'q foydalanuvchiga SQL, `query_spec` va baza xatosi matni ko'rsatilmaydi (`show_sql`).
- **Kolleksiyalar:** daraja `app/collections/service.py` dagi `CollectionAccess` dan (bitta so'rovda bir marta yarating va ro'yxatlarda qayta ishlating). Shaxsiy kolleksiya (va ichidagilar): faqat egasi va Admin. Umumiy: guruhlarga berilgan `view` / `edit`, ichki kolleksiya yaratilganda ota ruxsatlari nusxalanadi, keyin meros yo'q. Shaxsiy kolleksiya foydalanuvchi yaratilganda paydo bo'ladi (`users/service.py`).
- **Dashboard:** ruxsat faqat dashboard kolleksiyasidan. Uni ko'ra olgan foydalanuvchi kartalar natijasini savol yoki manba ruxsatisiz ham oladi (Viewer shu yo'l bilan ko'radi), shuning uchun kartaga savol qo'shishda muharrir uni ko'ra olishi tekshiriladi (`validate_cards`). Global filtrlar `card_conditions` orqali savolga shart bo'lib qo'shiladi: builder savolda manba ustunlariga (agregatsiyadan oldin), SQL savolda natija ichki so'rov qilinadi (`app/questions/run.py`). Filtr faqat muharrir ulagan ustunga qo'llanadi: `/questions/{id}/results` ixtiyoriy filtr qabul qilmaydi.
- **TZ v2 (`docs/TZ-v2.md`, api-docs):** maydonlar katalogi `app/fields/` (filtrning `field_id` i builder kartaga ustunni avtomatik ulaydi, `card_mapping`). SQL teglari `{{teg}}` / `[[...]]` `app/query/template.py` da: qiymat faqat bind parametr, natija baribir `validate_sql` dan o'tadi. RLS hook `app/query/rls.py` (hozircha bo'sh): har bir jadval manbasi `_table_source` da shu orqali o'tadi, yangi kirish yo'li ham shu yerdan o'tsin.
- **Eksport:** `app/questions/export.py`; formula injection'dan himoya (CSV'da `'`, XLSX'da matn turi), har bir eksport audit'ga yoziladi.
- **Mijoz IP'si:** faqat `request.client.host`. `X-Real-IP`/`X-Forwarded-For` ni qo'lda o'qimang: login limiti shu IP'ga tayanadi. Proksi ishonchi `FORWARDED_ALLOW_IPS` orqali sozlanadi.

## API hujjati

Hujjatlar `main` da emas, `api-docs` branch'ida: `docs/API.md` va `docs/openapi.json`. Endpoint yoki sxema o'zgarsa, `API.md` ga `### METHOD /yo'l` bo'limini yozing, `python -m app.core.export_openapi` bilan sxemani yangilang va ikkalasini `api-docs` ga commit qiling (`main` ga emas). `tests/test_docs.py` fayl tekshiruvlarini `docs/` bo'lmasa o'tkazib yuboradi.

## Sozlamalar va deploy

Sozlamalar `app/core/config.py` dagi `Settings` da. Yangisini `.env.example` va `deploy/.env.example` ga ham qo'shing. `ENV=production` bo'lsa, standart `SECRET_KEY` yoki `COOKIE_SECURE=false` bilan ilova ishga tushmaydi. `REDIS_URL` bo'sh bo'lsa, login limiti jarayon xotirasida (bir nechta worker'da noto'g'ri sanaydi). Docker fayllari `deploy/` da, build context repo ildizi. Toza serverga o'rnatish `deploy/install.sh` (tekshiruvlar, `.env`, sertifikat rejimi `CERT_MODE`, offline `--images`, zaxira cron'i `deploy/backup.sh`); u qayta ishga tushirilganda sirlarga tegmasligi va hech narsa o'zgartirishdan oldin parametrlarni tekshirishi kerak. Skriptlarni o'zgartirsangiz `shellcheck` dan o'tkazing.

## `.gitignore` tuzog'i

VirtualEnv shablonidagi `bin`, `lib`, `include`, `local`, `scripts` qoidalari istalgan chuqurlikdagi shu nomli papka va fayllarni e'tiborsiz qoldiradi. Masalan, `scripts/` yoki `app/lib/` ichidagi kod commit'ga tushmaydi.
