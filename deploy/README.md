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
| `install.sh` | Toza serverga o'rnatish: tekshiruvlar, `.env`, sertifikat, ishga tushirish, zaxira cron'i |
| `backup.sh` | `pg_dump` + storage arxivi, eski zaxiralarni o'chiradi (`make backup`, kunlik cron) |

> Build context loyiha ildizi (`..`), shuning uchun `Dockerfile` ichidagi yo'llar ildizga nisbatan yozilgan.
>
> Linux serverda hamma amallar loyiha ildizidagi **`Makefile`** orqali bajariladi: `make help`.

## Toza serverga o'rnatish (install.sh)

Ubuntu 22.04+ yoki RHEL 8+, Docker 24+ (`--install-docker` bilan skript o'zi o'rnatadi). Domenning DNS A yozuvi shu serverga qaratilgan, 80 va 443 portlar ochiq bo'lsin.

```bash
git clone https://github.com/krv006/SmaugProject-Backend.git smaug && cd smaug
sudo deploy/install.sh --domain bi.company.uz --email admin@company.uz
```

Skript:

1. Docker, `docker compose`, 80/443 portlar va resurslarni (4 vCPU, 8 GB RAM, 50 GB disk) tekshiradi. Resurs kam bo'lsa ogohlantiradi, Docker yoki port muammosida to'xtaydi.
2. `deploy/.env` yaratadi: `SECRET_KEY`, `ENCRYPTION_KEY`, `POSTGRES_PASSWORD` generatsiya qilinadi, `DOMAIN` va `CORS_ORIGINS` yoziladi. Mavjud `.env` dagi sirlarga tegmaydi.
3. Sertifikatni sozlaydi (`--cert-mode`, pastda).
4. Image'larni yig'adi, hamma servislarni ishga tushiradi va API sog'lom bo'lishini kutadi (migratsiyalar avtomatik).
5. Kunlik zaxira cron'ini qo'shadi: `/etc/cron.d/smaug-backup`, har kuni 02:30, `backups/` ga, 14 kun saqlanadi (`--no-backup-cron` bilan o'chiriladi).
6. Oxirida manzilni va birinchi Admin hali yaratilmagan bo'lsa, setup buyrug'ini chiqaradi.

Qayta ishga tushirish xavfsiz: masalan, domen yoki sertifikatni almashtirish uchun shu buyruqni yangi parametrlar bilan bering. Barcha parametrlar: `deploy/install.sh --help`.

### Sertifikat rejimlari

| `--cert-mode` | Qachon | Izoh |
|---|---|---|
| `letsencrypt` (standart) | Server internetga ochiq, domen bor | certbot oladi va yangilaydi; `--staging` sinov uchun |
| `self-signed` | Ichki tarmoq, domen yoki IP manzil | 825 kunlik sertifikat yaratiladi, brauzer ogohlantiradi |
| `custom` | Tashkilotning o'z sertifikati | `--cert fullchain.pem --key privkey.pem`; kalit sertifikatga mosligi tekshiriladi |

```bash
sudo deploy/install.sh --domain 10.0.5.20 --cert-mode self-signed
sudo deploy/install.sh --cert-mode custom --cert /root/bi.pem --key /root/bi.key
```

### Internetsiz (offline) o'rnatish

Internetli mashinada (Linux, Docker bilan) image'lar arxivini tayyorlang:

```bash
deploy/install.sh --export-images smaug-images.tar.gz
```

Arxivni loyiha papkasi bilan birga serverga ko'chiring va u yerda:

```bash
sudo deploy/install.sh --images smaug-images.tar.gz --domain bi.company.local --cert-mode self-signed
```

Offline serverda Let's Encrypt ishlamaydi: `self-signed` yoki `custom` ni tanlang. Yangilash ham shunday: yangi arxiv bilan `install.sh --images ...` qayta ishga tushiriladi, migratsiyalar avtomatik bajariladi.

### Zaxiradan tiklash

```bash
docker compose --project-directory deploy -f deploy/docker-compose.yml stop api worker scheduler
gunzip -c backups/db_YYYYMMDD_HHMMSS.sql.gz | docker compose --project-directory deploy -f deploy/docker-compose.yml \
    exec -T postgres sh -c 'psql -U "$POSTGRES_USER" -d postgres -c "DROP DATABASE $POSTGRES_DB" -c "CREATE DATABASE $POSTGRES_DB OWNER $POSTGRES_USER" && psql -U "$POSTGRES_USER" "$POSTGRES_DB"'
docker compose --project-directory deploy -f deploy/docker-compose.yml run --rm --no-deps -T api \
    sh -c 'rm -rf /srv/storage/* && tar -xzf - -C /srv' < backups/storage_YYYYMMDD_HHMMSS.tar.gz
make up
```

`deploy/.env` (ayniqsa `ENCRYPTION_KEY`) zaxira bilan birga saqlanishi kerak: busiz manbalar parollarini ochib bo'lmaydi.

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

### Frontend boshqa domenda

Frontend alohida saytda bo'lsa (masalan, `https://app.vercel.app`), `deploy/.env` da:

```bash
CORS_ORIGINS=["https://smart.thesofmebel.uz","https://app.vercel.app"]
COOKIE_SAMESITE=none
```

`COOKIE_SAMESITE=none` siz brauzer login cookie'sini boshqa saytdan yubormaydi. Bu rejimda cookie `Partitioned` (CHIPS) bo'ladi: Chrome third-party cookie'larni bloklaganda ham uni faqat shu frontend uchun saqlaydi. Eng ishonchli yo'l baribir frontend va API'ni bitta domenda ishlatish (masalan, Vercel `rewrites` bilan `/api` ni shu serverga yo'naltirish). Frontend `fetch(..., {credentials: "include"})` ishlatishi kerak. O'zgarishdan keyin `make up` (yoki `docker compose ... up -d api`).

### Sinov bazasi (demo-db)

BI'ni sinash uchun alohida PostgreSQL, "mebel do'koni" ma'lumotlari bilan: 3 sxema (`public`, `hr`, `marketing`), 11 jadval va 2 view, ~21 ming buyurtma (2024-yildan). Internetga ochilmaydi: faqat smaug tarmog'ida va serverda `127.0.0.1:5433`.

```bash
docker compose -f deploy/demo-db/docker-compose.yml up -d     # asosiy stack ishlab turganda
docker compose -f deploy/demo-db/docker-compose.yml down -v    # o'chirish (ma'lumot ham)
```

BI'da manba: host `demo-db`, port `5432`, baza `demo`, foydalanuvchi `postgres`, parol `1`. Faqat sinov uchun: production'da read-only foydalanuvchi ishlating.

Tayyor 30 ta savol va 3 ta dashboardni bitta buyruq bilan qo'shish, jadvallar va grafiklar qo'llanmasi: [demo-db/README.md](demo-db/README.md).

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
