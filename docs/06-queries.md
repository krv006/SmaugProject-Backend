# 06 · So'rovlar: SQL muharriri va vizual query builder

[← Oldingi: Fayl yuklash](05-file-upload.md) · [Mundarija](README.md) · [Keyingi: Vizualizatsiya →](07-visualization-dashboards.md)

---

So'rov yaratishning ikki yo'li bor: SQL bilmaydiganlar uchun **vizual query builder** va analitiklar uchun **SQL muharriri**. Ikkalasi ham saqlanadigan **"So'rov" (Question)** obyektini yaratadi, unga keyin vizualizatsiya ulanadi.

```mermaid
flowchart LR
    B[Query builder<br/>query_spec JSON] -->|SQLAlchemy Core| SQL[SQL]
    E[SQL muharriri] --> SQL
    SQL --> V{sqlglot<br/>validator}
    V -->|faqat SELECT| X[Bajarish<br/>limit + timeout]
    V -->|boshqa buyruq| R[QUERY_NOT_ALLOWED]
    X --> C[(Redis kesh)]
    X --> L[(query_executions)]
```

## Vizual query builder

Oqim Metabase'dagi kabi ketma-ket bloklardan iborat ([manba](https://www.metabase.com/docs/latest/getting-started/ask-a-question)):

1. **Ma'lumot:** manba va jadval (yoki yuklangan fayl, yoki saqlangan so'rov) tanlanadi.
2. **Filtr:** ustun + operator + qiymat. Filtrlar `AND` bilan birlashadi, MVP'da `OR` guruhi bitta daraja.
3. **Agregatsiya:** `count`, `count distinct`, `sum`, `avg`, `min`, `max`, `median`. Bir nechta agregat bir vaqtda bo'lishi mumkin.
4. **Guruhlash:** bir yoki ikkita ustun. Sana ustunlari uchun qadam tanlanadi: kun, hafta, oy, chorak, yil.
5. **Saralash va limit:** istalgan ustun yoki agregat bo'yicha, limit 1–10 000.
6. **Natija:** "Bajarish" bosilganda natija jadval yoki avtomatik tanlangan grafikda chiqadi.

### Filtr operatorlari

| Ustun turi | Operatorlar |
|---|---|
| Son | `=`, `≠`, `>`, `<`, oraliq, bo'sh |
| Matn | teng, ichida bor, bilan boshlanadi, ro'yxatda |
| Sana | oxirgi N kun/oy, bu oy, bu yil, oraliq |

### Texnik talab

- Builder holati JSON (`query_spec`) sifatida saqlanadi.
- Backend uni **SQLAlchemy Core** orqali manbaning dialektiga mos SQL'ga kompilyatsiya qiladi.
- "SQL'ni ko'rish" tugmasi hosil bo'lgan SQL'ni ko'rsatadi va uni SQL muharririga o'tkazadi (teskari yo'nalishda emas).

## SQL muharriri

- **Monaco Editor:** sintaksis rang berish, jadval va ustun nomlarini avto-to'ldirish (sinxronlangan sxemadan), `Ctrl+Enter` bilan bajarish
- Chap panelda sxema daraxti, ustunni bosish uni kursor joyiga qo'yadi
- Faqat belgilangan qismni bajarish
- Natija pastda jadvalda, bajarilish vaqti va qatorlar soni bilan
- Uzoq so'rovni **"To'xtatish"** tugmasi
- So'rovlar tarixi (foydalanuvchi bo'yicha oxirgi 100 ta)

## Bajarilish qoidalari (ikkala yo'l uchun)

| Qoida | Tafsilot |
|---|---|
| **Faqat o'qish** | SQL `sqlglot` bilan tahlil qilinadi. `SELECT` va `WITH ... SELECT` dan boshqa har qanday buyruq (`INSERT`, `UPDATE`, `DELETE`, `DROP`, `ALTER`, `CREATE`, `EXEC`, `GRANT`) rad etiladi. Bu read-only baza foydalanuvchisiga qo'shimcha himoya, uning o'rnini bosmaydi |
| **Bitta buyruq** | `;` bilan bir nechta buyruq yuborish taqiqlanadi |
| **Qatorlar limiti** | Natijaga avtomatik limit qo'shiladi (manba sozlamasi, standart 10 000) |
| **Timeout** | Manba sozlamasidagi vaqtdan oshsa, so'rov bazada bekor qilinadi |
| **Kesh** | Bir xil SQL + manba natijasi Redis'da saqlanadi (standart 10 daqiqa, vizualizatsiya bo'yicha sozlanadi) |
| **Log** | Har bir so'rov `query_executions` jadvaliga yoziladi: kim, qachon, qaysi manba, davomiyligi, qatorlar soni, xato |

---

[← Oldingi: Fayl yuklash](05-file-upload.md) · [Mundarija](README.md) · [Keyingi: Vizualizatsiya →](07-visualization-dashboards.md)
