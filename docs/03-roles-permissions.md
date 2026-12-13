# 03 · Foydalanuvchilar, rollar va ruxsatlar

[← Oldingi: MVP doirasi](02-scope.md) · [Mundarija](README.md) · [Keyingi: SQL manbalari →](04-data-sources.md)

---

Tizimda **uchta global rol** bor, kontentga kirish esa **kolleksiyalar** (papkalar) orqali boshqariladi. Bu model Metabase'dagi kolleksiya ruxsatlariga o'xshaydi va MVP uchun yetarli.

## Rollar matritsasi

| Harakat | Admin | Analyst | Viewer |
|---|:---:|:---:|:---:|
| Ma'lumot manbasi qo'shish, tahrirlash, o'chirish | ✅ | ❌ | ❌ |
| Fayl yuklash | ✅ | ✅ | ❌ |
| SQL muharririda so'rov yozish | ✅ | ✅ ¹ | ❌ |
| Vizual query builder | ✅ | ✅ | ❌ |
| Vizualizatsiya va dashboard yaratish | ✅ | ✅ | ❌ |
| Dashboard ko'rish va filtrlash | ✅ | ✅ | ✅ ² |
| Foydalanuvchi va rollarni boshqarish | ✅ | ❌ | ❌ |
| Tizim sozlamalari, audit log | ✅ | ❌ | ❌ |

¹ Faqat ruxsat berilgan manbalarda.
² Faqat ruxsat berilgan kolleksiyada.

## Kolleksiya ruxsatlari

- Har bir kolleksiya uchun guruhga `view` yoki `edit` beriladi.
- So'rov, vizualizatsiya va dashboard bitta kolleksiyaga tegishli bo'ladi.

## Ma'lumot manbasi ruxsatlari

Admin har bir guruhga manba bo'yicha quyidagi darajalardan birini beradi:

| Daraja | Ma'nosi |
|---|---|
| `none` | Manbaga kirish yo'q |
| `query_builder` | Faqat vizual query builder |
| `sql` | Query builder + SQL muharriri |

Viewer manbaga to'g'ridan-to'g'ri kirmaydi, faqat saqlangan vizualizatsiyalar natijasini ko'radi.

## Birinchi ishga tushirish

O'rnatishdan keyin birinchi ochilishda **setup sahifasi** chiqadi va birinchi Admin yaratiladi.

---

[← Oldingi: MVP doirasi](02-scope.md) · [Mundarija](README.md) · [Keyingi: SQL manbalari →](04-data-sources.md)
