# Deploy

Docker va joylashtirish uchun kerak bo'ladigan hamma fayllar shu papkada.

| Fayl | Vazifasi |
|---|---|
| `Dockerfile` | api, worker va scheduler image'i (Python 3.13, ODBC Driver 18, root bo'lmagan foydalanuvchi) |
| `Dockerfile.dockerignore` | Image'ga tushmaydigan fayllar (`.env`, testlar, docs, venv) |
| `entrypoint.sh` | `api` ishga tushganda `alembic upgrade head` bajaradi (worker va scheduler'da `RUN_MIGRATIONS=0`) |
| `docker-compose.yml` | Production / staging: `api`, `worker`, `scheduler`, `postgres`, `redis`, `nginx`, `certbot` |
| `nginx/` | nginx konfiguratsiya shablonlari va `start.sh` (HTTPS'ni sertifikat paydo bo'lganda o'zi yoqadi) |
| `certbot/run.sh` | Let's Encrypt sertifikatini oladi va har 12 soatda yangilaydi |
| `docker-compose.dev.yml` | Lokal ishlab chiqish: faqat `postgres` va `redis` (portlar ochiq) |
| `.env.example` | Production sozlamalari namunasi |
| `init-env.sh` | `.env.example` dan `.env` yaratadi va sirlarni generatsiya qiladi (`make env`) |

> Build context loyiha ildizi (`..`), shuning uchun `Dockerfile` ichidagi yo'llar ildizga nisbatan yozilgan.
>
> Linux serverda hamma amallar loyiha ildizidagi **`Makefile`** orqali bajariladi: `make help`.

## Production / staging (Makefile bilan)

```bash
make env       # deploy/.env yaratiladi, SECRET_KEY / ENCRYPTION_KEY / POSTGRES_PASSWORD generatsiya qilinadi
nano deploy/.env   # DOMAIN, CERTBOT_EMAIL, CORS_ORIGINS ni tekshiring
make up        # build + ishga tushirish (nginx + HTTPS ham)
make ps        # holat
make health    # /health
make logs s=api
make update    # git pull + qayta build
make backup    # backups/ ga pg_dump + storage arxivi
```

## Production / staging (Makefile'siz)

```bash
cd deploy
cp .env.example .env
# .env ichida SECRET_KEY, ENCRYPTION_KEY, POSTGRES_PASSWORD ni to'ldiring
docker compose up -d --build
```

Sirlarni qo'lda generatsiya qilish (loyiha ildizida):

```bash
python -c "import secrets; print(secrets.token_urlsafe(48))"   # SECRET_KEY
python -m app.core.crypto                                     # ENCRYPTION_KEY
```

Tekshirish:

```bash
docker compose ps
curl http://localhost:8000/api/v1/health
```

Migratsiyalar `api` konteyneri ishga tushganda avtomatik bajariladi. Postgres va Redis tashqi portlarga ochilmaydi.

### Loglar

```bash
docker compose logs --no-log-prefix api | docker compose exec -T api python -m app.core.log_parser
```

### nginx va HTTPS

Tashqaridan faqat `nginx` ko'rinadi (80 va 443). API `127.0.0.1:8000` da, postgres va redis umuman ochilmaydi.

Birinchi `make up` da:

1. nginx faqat 80-portda ishga tushadi (`/.well-known/acme-challenge/` va HTTPS'ga yo'naltirish).
2. certbot Let's Encrypt'dan `DOMAIN` uchun sertifikat oladi (webroot usuli).
3. nginx bir daqiqa ichida sertifikatni sezadi, 443-portni yoqadi va reload qiladi.

Yangilash ham avtomatik: certbot har 12 soatda `renew` qiladi, nginx o'zgarishni sezib reload qiladi.

Talablar: `DOMAIN` ning DNS A yozuvi shu serverga qaratilgan, 80 va 443 portlar ochiq, serverda boshqa nginx/apache bu portlarni band qilmagan. Holatni ko'rish: `make logs s=certbot`, `make logs s=nginx`, `make ssl`. Sinov uchun `CERTBOT_STAGING=1` (Let's Encrypt limitlariga tushmaydi, brauzer ishonmaydi).

### Worker va scheduler

`worker` (RQ) sxema sinxronizatsiyasi, skanerlash va fayl importini bajaradi; DuckDB fayllariga faqat u yozadi. `scheduler` har daqiqada tekshirib, har soatlik sync va kunlik skanerlash vazifalarini navbatga qo'yadi. Ikkalasi API bilan bitta image'dan ishlaydi (`RUN_MIGRATIONS=0`: migratsiyani faqat `api` bajaradi). Worker ishlamasa `/health` 503 qaytaradi (`checks.worker = error`). Loglar: `make logs s=worker`.

Image'da MSSQL uchun Microsoft ODBC Driver 18 o'rnatilgan.

### Reverse proxy

Ilova mijoz yuborgan `X-Real-IP` header'iga ishonmaydi. nginx `X-Forwarded-For` ni mijoz IP'si bilan qayta yozadi, uvicorn esa uni faqat nginx'ning doimiy IP'sidan (`172.28.10.10`, `FORWARDED_ALLOW_IPS`) qabul qiladi. Bu qiymatni `*` qilmang: login limitini aylanib o'tish mumkin bo'lib qoladi.

### Server talablari

Linux (Ubuntu 22.04+ yoki RHEL 8+), Docker 24+, kamida 4 vCPU, 8 GB RAM, 50 GB disk.

### Yangilash

```bash
git pull
docker compose up -d --build
```

## Lokal ishlab chiqish

Loyiha ildizidan:

```powershell
docker compose -f deploy/docker-compose.dev.yml up -d
.venv\Scripts\alembic upgrade head
.venv\Scripts\fastapi dev app/main.py
```

## Keyingi bosqichlarda qo'shiladi

TZ'dagi o'rnatish paketining qolgan qismlari:

- nginx'da frontend statik fayllari (frontend tayyor bo'lganda)
- Kunlik avtomatik zaxira (cron + `make backup`)
- Offline o'rnatish uchun `docker save` arxivi
