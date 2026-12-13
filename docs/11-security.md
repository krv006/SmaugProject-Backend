# 11 · Xavfsizlik talablari

[← Oldingi: API endpointlar](10-api-endpoints.md) · [Mundarija](README.md) · [Keyingi: Nofunksional talablar →](12-non-functional.md)

---

Asosiy xavf shundaki, tizim mijozning **ishlab turgan bazasiga** ulanadi. Shuning uchun himoya uch qatlamda quriladi:

```mermaid
flowchart LR
    Q[So'rov] --> L1[1-qatlam: Ilova ruxsatlari<br/>rol + kolleksiya]
    L1 --> L2[2-qatlam: SQL tahlili<br/>sqlglot: faqat SELECT]
    L2 --> L3[3-qatlam: Read-only<br/>baza foydalanuvchisi]
    L3 --> DB[(Mijoz bazasi)]
```

## Autentifikatsiya

- Parollar **argon2id** bilan hashlanadi, minimal uzunlik **10 belgi**
- Access token (JWT) **15 daqiqa**, refresh token **7 kun**, `httpOnly` + `Secure` + `SameSite=Strict` cookie'da
- Login'ga **5 marta** xato urinishdan keyin **15 daqiqalik** blok (IP + email bo'yicha)
- Admin foydalanuvchi parolini tiklay oladi, email orqali tiklash MVP'dan keyin

## Ma'lumot manbalariga kirish

- Mijozga read-only foydalanuvchi yaratish bo'yicha tayyor SQL skriptlar beriladi (PostgreSQL, MySQL, MSSQL uchun)
- SQL `sqlglot` bilan tahlil qilinadi, faqat `SELECT` ruxsat etiladi, bir nechta buyruq taqiqlanadi
- Har bir so'rovga timeout va qatorlar limiti majburiy qo'llanadi
- Parollar va SSH kalitlari **AES-256-GCM** bilan shifrlanadi, shifrlash kaliti `.env`'da, API javoblarida chiqmaydi
- Query builder SQL'ni faqat SQLAlchemy Core orqali yasaydi, qiymatlar parametr sifatida bog'lanadi (SQL injection himoyasi)

## Ilova

- Har bir endpoint rol va kolleksiya ruxsatini **backend'da** tekshiradi. Frontend'dagi yashirish himoya hisoblanmaydi
- Fayl yuklashda kengaytma va MIME turi tekshiriladi, fayl nomi tozalanadi, fayllar web root'dan tashqarida saqlanadi
- Excel makroslari (`.xlsm`) qabul qilinmaydi
- CORS faqat ilovaning o'z domeni uchun ochiq
- Xavfsizlik header'lari: `Content-Security-Policy`, `X-Frame-Options: DENY`, `Strict-Transport-Security`
- Audit log yoziladi: login, manba qo'shish/o'zgartirish/o'chirish, rol o'zgarishi, fayl yuklash va o'chirish, eksport

## Infratuzilma

- HTTPS nginx orqali (mijozning sertifikati yoki self-signed)
- Postgres va Redis tashqi portlarga ochilmaydi, faqat Docker ichki tarmog'ida ishlaydi
- Barcha sirlar `.env`'da, repoga tushmaydi

---

[← Oldingi: API endpointlar](10-api-endpoints.md) · [Mundarija](README.md) · [Keyingi: Nofunksional talablar →](12-non-functional.md)
