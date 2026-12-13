# 13 · Joylashtirish

[← Oldingi: Nofunksional talablar](12-non-functional.md) · [Mundarija](README.md) · [Keyingi: Bosqichlar va reja →](14-roadmap.md)

---

Mahsulot mijoz serverida bitta buyruq bilan ishga tushadi:

```bash
docker compose up -d
```

Internetsiz (offline) o'rnatish ham qo'llab-quvvatlanadi.

## Servislar

| Servis | Image | Vazifasi |
|---|---|---|
| `nginx` | `nginx:alpine` | HTTPS, frontend statik fayllari, `/api` proksi |
| `api` | o'zimizniki (Python 3.12+) | FastAPI, uvicorn, 4 worker |
| `worker` | `api` bilan bir xil image | RQ worker: sinxronizatsiya, skanerlash, import |
| `scheduler` | `api` bilan bir xil image | Har soatlik sync, kunlik scan |
| `postgres` | `postgres:16` | Metadata bazasi |
| `redis` | `redis:7` | Navbat, kesh, rate-limit |

**Volume'lar:** `pgdata` (metadata), `storage` (yuklangan fayllar va DuckDB fayli).

## Server talablari

| Parametr | Minimal |
|---|---|
| OS | Linux (Ubuntu 22.04+ yoki RHEL 8+) |
| Docker | 24+ |
| CPU | 4 vCPU |
| RAM | 8 GB |
| Disk | 50 GB |

## O'rnatish paketi

| Fayl | Vazifasi |
|---|---|
| `docker-compose.yml` | Servislar tavsifi |
| `.env.example` | Sozlamalar namunasi |
| `install.sh` | Sirlarni generatsiya qiladi, sertifikatni sozlaydi |
| Offline arxiv | `docker save` bilan arxivlangan image'lar |
| `backup.sh` | `pg_dump` + `storage` papkasi arxivi, kunlik cron uchun |

**Yangilash:** yangi image'lar yuklanadi, ishga tushishda Alembic migratsiyasi avtomatik bajariladi.

## Muhitlar

| Muhit | Tavsif |
|---|---|
| dev | Lokal, hot reload |
| staging | Demo server, sample bazalar bilan |
| production | Mijoz serveri |

---

[← Oldingi: Nofunksional talablar](12-non-functional.md) · [Mundarija](README.md) · [Keyingi: Bosqichlar va reja →](14-roadmap.md)
