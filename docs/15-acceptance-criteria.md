# 15 · Qabul qilish mezonlari

[← Oldingi: Bosqichlar va reja](14-roadmap.md) · [Mundarija](README.md) · [Keyingi: Xavflar →](16-risks.md)

---

MVP quyidagi **10 ta ssenariy** toza serverda, staging muhitida xatosiz bajarilganda qabul qilingan hisoblanadi.

| № | Soha | Ssenariy |
|---|---|---|
| 1 | O'rnatish | Toza Ubuntu serverda `install.sh` + `docker compose up` **15 daqiqada** ishlaydigan tizimni beradi, setup sahifasida birinchi Admin yaratiladi |
| 2 | Manbalar | Admin PostgreSQL, MySQL va MSSQL test bazalarini ulaydi, "Ulanishni tekshirish" noto'g'ri parolda aniq xato ko'rsatadi |
| 3 | Manbalar | Yozish huquqi bor foydalanuvchi bilan ulanganda read-only ogohlantirishi chiqadi |
| 4 | Sinxronizatsiya | Sinxronizatsiyadan keyin data browser'da jadvallar, ustunlar va 100 qatorli preview ko'rinadi |
| 5 | Fayllar | CP1251 kodirovkali, `;` ajratgichli CSV va 3 varaqli, birlashtirilgan katakli XLSX to'g'ri import qilinadi |
| 6 | Query builder | Analyst "oylar bo'yicha savdo summasi, oxirgi 12 oy" so'rovini SQL yozmasdan yaratadi va line grafik avtomatik tanlanadi |
| 7 | Xavfsizlik | SQL muharririda `DELETE`, `DROP` va `SELECT 1; DROP TABLE x` rad etiladi, `QUERY_NOT_ALLOWED` xatosi chiqadi |
| 8 | Dashboard | 6 ta kartali dashboard yaratiladi, sana va kategoriya filtri barcha mos kartalarga ta'sir qiladi, filtrli havola boshqa foydalanuvchida bir xil natija beradi |
| 9 | Ruxsatlar | Viewer faqat ruxsat berilgan kolleksiyadagi dashboardni ko'radi, boshqa kolleksiya va SQL muharririga API orqali ham kira olmaydi (`403`) |
| 10 | Lokalizatsiya | Interfeys o'zbek, rus va ingliz tillarida to'liq tarjima qilingan, tarjimasiz kalit qolmagan |

## Tekshiruv ro'yxati

- [ ] 1 · O'rnatish 15 daqiqada
- [ ] 2 · Uchta baza ulanadi, xato matni aniq
- [ ] 3 · Read-only ogohlantirishi
- [ ] 4 · Data browser va preview
- [ ] 5 · CP1251 CSV va murakkab XLSX importi
- [ ] 6 · SQL'siz so'rov va avtomatik line grafik
- [ ] 7 · `QUERY_NOT_ALLOWED` himoyasi
- [ ] 8 · Dashboard filtrlari va ulashiladigan havola
- [ ] 9 · Viewer uchun `403`
- [ ] 10 · To'liq tarjima (uz / ru / en)

---

[← Oldingi: Bosqichlar va reja](14-roadmap.md) · [Mundarija](README.md) · [Keyingi: Xavflar →](16-risks.md)
