# Deploy

Docker va joylashtirish uchun kerak bo'ladigan hamma fayllar shu papkada.

| Fayl | Vazifasi |
|---|---|
| `Dockerfile` | API image'i (Python 3.13, uvicorn 4 worker, root bo'lmagan foydalanuvchi) |
| `Dockerfile.dockerignore` | Image'ga tushmaydigan fayllar (`.env`, testlar, docs, venv) |
| `entrypoint.sh` | Konteyner ishga tushganda `alembic upgrade head` bajaradi |
| `docker-compose.yml` | Production / staging: `api`, `postgres`, `redis` |
| `docker-compose.dev.yml` | Lokal ishlab chiqish: faqat `postgres` va `redis` (portlar ochiq) |
| `.env.example` | Production sozlamalari namunasi |
| `init-env.sh` | `.env.example` dan `.env` yaratadi va sirlarni generatsiya qiladi (`make env`) |

> Build context loyiha ildizi (`..`), shuning uchun `Dockerfile` ichidagi yo'llar ildizga nisbatan yozilgan.
>
> Linux serverda hamma amallar loyiha ildizidagi **`Makefile`** orqali bajariladi: `make help`.

## Production / staging (Makefile bilan)

```bash
make env       # deploy/.env yaratiladi, SECRET_KEY / ENCRYPTION_KEY / POSTGRES_PASSWORD generatsiya qilinadi
make up        # build + ishga tushirish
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

### Reverse proxy

Ilova mijoz yuborgan `X-Real-IP` header'iga ishonmaydi. Oldida nginx bo'lsa, `.env` da `FORWARDED_ALLOW_IPS` ga nginx manzilini yozing va nginx'da `proxy_set_header X-Forwarded-For $remote_addr;` bo'lsin. Aks holda barcha mijozlar bitta (proksi) IP bilan ko'rinadi. `*` qo'ymang: login limitini aylanib o'tish mumkin bo'lib qoladi.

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

- `nginx` servisi: HTTPS, frontend statik fayllari, `/api` proksi
- `worker` va `scheduler` servislari (RQ)
- SSL sertifikatini sozlash (nginx bilan birga; sirlar `make env` bilan allaqachon generatsiya qilinadi)
- Kunlik avtomatik zaxira (cron + `make backup`)
- Offline o'rnatish uchun `docker save` arxivi
