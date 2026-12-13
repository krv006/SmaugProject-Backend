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

> Build context loyiha ildizi (`..`), shuning uchun `Dockerfile` ichidagi yo'llar ildizga nisbatan yozilgan.

## Production / staging

```bash
cd deploy
cp .env.example .env
# .env ichida SECRET_KEY, ENCRYPTION_KEY, POSTGRES_PASSWORD ni to'ldiring
docker compose up -d --build
```

Sirlarni generatsiya qilish (loyiha ildizida):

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
- `install.sh`: sirlarni generatsiya qiladi, sertifikatni sozlaydi
- `backup.sh`: `pg_dump` + `storage` arxivi
- Offline o'rnatish uchun `docker save` arxivi
