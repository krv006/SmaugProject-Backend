# 05 · Fayl yuklash (Excel, CSV)

[← Oldingi: SQL manbalari](04-data-sources.md) · [Mundarija](README.md) · [Keyingi: So'rovlar →](06-queries.md)

---

Yuklangan har bir fayl **DuckDB jadvaliga** aylanadi va oddiy SQL manba kabi ishlatiladi: query builder, SQL muharriri va grafiklar unda bir xil ishlaydi. Barcha fayllar bitta ichki **"Yuklangan fayllar"** manbasida turadi.

## Yuklash oqimi

```mermaid
flowchart LR
    U[1-qadam: Yuklash] --> S[2-qadam: Varaq tanlash]
    S --> P[3-qadam: Preview va sozlash]
    P --> I[4-qadam: Import<br/>background job]
    I --> R[5-qadam: Natija]
    R --> Q[Query builder]
```

1. **Yuklash.** Drag-and-drop yoki fayl tanlash. Qabul qilinadi: `.csv`, `.tsv`, `.xlsx`, `.xls`. Maksimal hajm **200 MB** (sozlanadi). Katta fayl bo'laklab (chunked) yuklanadi, progress bar ko'rsatiladi.
2. **Varaq tanlash.** Excel'da bir nechta varaq bo'lsa, ro'yxat chiqadi. Har bir tanlangan varaq alohida jadval bo'ladi.
3. **Preview va sozlash.** Birinchi 100 qator ko'rsatiladi. Foydalanuvchi quyidagilarni o'zgartira oladi:
   - sarlavha qatori raqami (standart 1) va o'tkazib yuboriladigan qatorlar soni;
   - CSV uchun ajratgich (`,` `;` `\t` `|`, avtomatik aniqlanadi) va kodirovka (UTF-8, CP1251, avtomatik aniqlanadi);
   - har bir ustunning nomi va turi: son, matn, sana, sana-vaqt, mantiqiy;
   - sana formati (`DD.MM.YYYY`, `YYYY-MM-DD`, `MM/DD/YYYY`);
   - ustunni import qilmaslik.
4. **Import.** Background job faylni DuckDB jadvaliga yozadi. Turga mos kelmagan qiymatlar `NULL` bo'ladi va hisobotda "X ta qiymat o'qilmadi" deb ko'rsatiladi.
5. **Natija.** Jadval nomi, qatorlar soni, ustunlar va ogohlantirishlar ko'rsatiladi. **"So'rov yaratish"** tugmasi darhol query builder'ni ochadi.

## Tozalash qoidalari (avtomatik)

| Holat | Qoida |
|---|---|
| Ustun nomlari | `snake_case`'ga o'tkaziladi, takrorlanganlariga `_2` qo'shiladi, bo'shlariga `column_N` nomi beriladi |
| Bo'sh qatorlar va ustunlar | Butunlay bo'shlari o'chiriladi |
| Birlashtirilgan (merged) kataklar | Yuqoridagi qiymat bilan to'ldiriladi |
| Excel formulalari | Formula emas, hisoblangan qiymat olinadi |
| Sonlar | Bo'shliq va vergul ajratgichlar (`1 250 000,50`) to'g'ri o'qiladi |
| Excel seriya sanalari | `45291` kabi qiymatlar sanaga aylantiriladi |

## Faylni yangilash

| Rejim | Xatti-harakati |
|---|---|
| **Almashtirish** (replace) | Yangi fayl eski jadvalni to'liq almashtiradi. Ustunlar mos kelsa, unga bog'langan grafiklar ishlashda davom etadi |
| **Qo'shish** (append) | Yangi qatorlar oxiriga qo'shiladi. Ustunlar tarkibi mos kelishi shart |

Ustunlar mos kelmasa, farq ko'rsatiladi va import to'xtatiladi.

## Saqlash

| Nima | Qayerda |
|---|---|
| Asl fayl | `storage/uploads/{dataset_id}/` |
| DuckDB fayli | `storage/duckdb/files.duckdb` |

Jadval o'chirilsa, asl fayl ham o'chiriladi, bog'langan vizualizatsiyalar **"manba topilmadi"** holatiga o'tadi.

> [!NOTE]
> DuckDB bitta jarayonda yozishni qo'llab-quvvatlaydi. Shuning uchun importlarni **faqat worker** bajaradi, API esa faylni **read-only** rejimda ochadi.

---

[← Oldingi: SQL manbalari](04-data-sources.md) · [Mundarija](README.md) · [Keyingi: So'rovlar →](06-queries.md)
