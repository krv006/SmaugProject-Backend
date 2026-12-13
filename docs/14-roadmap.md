# 14 · Bosqichlar va reja

[← Oldingi: Joylashtirish](13-deployment.md) · [Mundarija](README.md) · [Keyingi: Qabul qilish mezonlari →](15-acceptance-criteria.md)

---

MVP bitta to'liq vaqtli dasturchi uchun **8 haftaga** rejalashtirilgan. Ish boshqa loyihalar bilan parallel ketsa, muddat taxminan **2 barobar** uzayadi.

## 8 hafta, 4 bosqich

Har bosqich ishlaydigan demo bilan tugaydi.

```mermaid
flowchart LR
    P1["Poydevor<br/>1–2-hafta"] --> P2["Ma'lumot<br/>3–4-hafta"] --> P3["So'rovlar<br/>5–6-hafta"] --> P4["Dashboard<br/>7–8-hafta"]
    P1 -.- D1(["Demo: login ishlaydi"])
    P2 -.- D2(["Demo: baza va fayl"])
    P3 -.- D3(["Demo: grafik saqlanadi"])
    P4 -.- D4(["Pilot mijozga demo"])
    style P4 stroke-width:3px
```

| Bosqich | Haftalar | Ishlar | Demo |
|---|---|---|---|
| **1. Poydevor** | 1–2 | Repo, Docker Compose · Auth va rollar · Metadata DB, Alembic · Frontend karkas, i18n | Login ishlaydi |
| **2. Ma'lumot** | 3–4 | 3 ta SQL ulanish · Sxema sync, data browser · Fayl yuklash, DuckDB · Excel tozalash | Baza va fayl ulanadi |
| **3. So'rovlar** | 5–6 | SQL muharriri · Validator, limitlar · Query builder · MVP grafik turlari | Grafik saqlanadi |
| **4. Dashboard** | 7–8 | Grid va filtrlar · Kolleksiya ruxsati · Eksport CSV/XLSX · Testlar, o'rnatish | **Pilot mijozga demo** |

## Qoidalar

- Har bosqich oxirida **staging serverda** ishlaydigan demo bo'ladi.
- Keyingi bosqich demo qabul qilingandan keyin boshlanadi.
- **5-haftaga qadar** pilot mijozning namunaviy ma'lumoti qo'lda bo'lishi kerak.

---

[← Oldingi: Joylashtirish](13-deployment.md) · [Mundarija](README.md) · [Keyingi: Qabul qilish mezonlari →](15-acceptance-criteria.md)
