# 12 · Nofunksional talablar

[← Oldingi: Xavfsizlik](11-security.md) · [Mundarija](README.md) · [Keyingi: Joylashtirish →](13-deployment.md)

---

MVP **4 vCPU, 8 GB RAM**'li bitta serverda **20 ta** bir vaqtdagi foydalanuvchiga xizmat qilishi kerak.

## Ko'rsatkichlar

| Ko'rsatkich | Talab |
|---|---|
| Dashboard ochilishi (10 karta, kesh bor) | < 2 s |
| API javobi (so'rov bajarishdan tashqari) | p95 < 300 ms |
| 50 MB CSV importi | < 60 s |
| 1 mln qatorli faylda guruhlash so'rovi (DuckDB) | < 2 s |
| Qatorlar limiti (standart / maksimal) | 10 000 / 100 000 |
| So'rov timeout (standart / maksimal) | 60 s / 300 s |
| Fayl hajmi (standart maksimal) | 200 MB |
| Bir vaqtda bitta manbaga so'rovlar | 5 (pool hajmi) |
| Qo'llab-quvvatlanadigan brauzerlar | Chrome, Edge, Firefox, Safari (oxirgi 2 versiya) |
| Ekran | 1280 px va kengroq; planshetda dashboard ko'rish ishlaydi |

## Lokalizatsiya

| Parametr | Qiymat |
|---|---|
| Tillar | O'zbek (lotin), rus, ingliz — `react-i18next` |
| Raqam formati | `1 250 000,50` |
| Sana formati | `DD.MM.YYYY` |
| Vaqt zonasi | `Asia/Tashkent` |

## Kuzatuv

- Strukturalangan JSON loglar
- `/health` endpoint
- Xatolar uchun ixtiyoriy Sentry (self-hosted ham bo'ladi)

## Sifat

| Soha | Talab |
|---|---|
| Backend testlari | `pytest`, qamrov kamida **60%** (query compiler va SQL validator uchun **90%**) |
| Frontend testlari | Vitest + Playwright, 5 ta asosiy oqim uchun e2e test |
| CI | GitHub Actions: lint (`ruff`, `eslint`), tip tekshiruvi (`mypy`, `tsc`), testlar |

---

[← Oldingi: Xavfsizlik](11-security.md) · [Mundarija](README.md) · [Keyingi: Joylashtirish →](13-deployment.md)
