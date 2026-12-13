# 07 · Vizualizatsiya va dashboardlar

[← Oldingi: So'rovlar](06-queries.md) · [Mundarija](README.md) · [Keyingi: Arxitektura →](08-architecture.md)

---

Har bir saqlangan so'rov **bitta vizualizatsiyaga** ega bo'ladi, dashboard esa shu vizualizatsiyalardan yig'iladi. Grafiklar **Apache ECharts** bilan chiziladi.

## Grafik turlari

| Tur | Qachon ishlatiladi | Talab qilinadigan maydonlar |
|---|---|---|
| Jadval | Har doim, standart ko'rinish | — |
| KPI raqam | Bitta qiymat (jami savdo) | 1 son; ixtiyoriy: oldingi davr bilan solishtirish % |
| Bar (vertikal / gorizontal) | Kategoriyalarni solishtirish | X: kategoriya, Y: 1+ son |
| Stacked bar | Qismlar yig'indisi kategoriya bo'yicha | X, Y, seriya ustuni |
| Line | Vaqt bo'yicha o'zgarish | X: sana, Y: 1+ son |
| Area | Vaqt bo'yicha hajm | X: sana, Y: son |
| Pie / donut | Butunning qismlari, 7 tagacha bo'lak | Kategoriya, son |
| Pivot jadval | Ikki o'lchovli jamlanma | Qator, ustun, qiymat |

## Grafikni avtomatik tanlash

Natija kelganda tizim standart turni tanlaydi, foydalanuvchi uni o'zgartira oladi:

```mermaid
flowchart TD
    R[So'rov natijasi] --> A{1 qator va<br/>1 son ustun?}
    A -->|ha| KPI[KPI raqam]
    A -->|yo'q| B{Sana bo'yicha<br/>guruhlangan?}
    B -->|ha| LINE[Line]
    B -->|yo'q| C{Kategoriya bo'yicha<br/>guruhlangan?}
    C -->|ha| BAR[Bar]
    C -->|yo'q| TABLE[Jadval]
```

## Sozlamalar paneli

- X/Y o'qlariga ustunlarni biriktirish, seriya bo'yicha ajratish
- O'q nomlari, legenda (ko'rsatish/yashirish, joyi)
- Son formati: ming ajratgich, kasr soni, prefiks/suffiks (so'm, $, %), qisqartirish (1,2 mln)
- Ranglar: standart palitra, seriyaga qo'lda rang
- Jadval uchun: ustunlar tartibi, yashirish, shartli rang (qiymat > X bo'lsa qizil)

## Dashboard

| Xususiyat | Tavsif |
|---|---|
| Layout | 12 ustunli grid (`react-grid-layout`). Kartalarni sudrab joylashtirish va o'lchamini o'zgartirish mumkin |
| Karta turlari | Vizualizatsiya, matn/sarlavha bloki (markdown) |
| Global filtrlar | Sana oralig'i, kategoriya (dropdown, keshlangan qiymatlardan), son oralig'i. Har bir filtr qaysi kartalarning qaysi ustuniga ulanishini muharrir tanlaydi |
| Ulashish | Filtr holati URL'da saqlanadi, havolani ulashganda filtrlar ham o'tadi |
| Avto-yangilanish | o'chirilgan / 1 / 5 / 15 / 60 daqiqa |
| Rejimlar | Ko'rish va tahrirlash. Tahrirlash faqat `edit` ruxsati borlarga |
| Yuklanish | Har bir karta alohida va parallel yuklanadi, xato bo'lsa faqat o'sha karta xato ko'rsatadi |
| Eksport | Karta natijasini CSV yoki XLSX'ga yuklab olish. PDF — MVP'dan keyin |

## Kolleksiyalar

So'rovlar va dashboardlar kolleksiyalarda (papkalarda) saqlanadi. Har bir foydalanuvchida **shaxsiy kolleksiya** bor. Qidiruv nomi bo'yicha ishlaydi.

---

[← Oldingi: So'rovlar](06-queries.md) · [Mundarija](README.md) · [Keyingi: Arxitektura →](08-architecture.md)
