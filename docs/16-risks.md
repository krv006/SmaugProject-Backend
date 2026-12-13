# 16 · Xavflar va ochiq savollar

[← Oldingi: Qabul qilish mezonlari](15-acceptance-criteria.md) · [Mundarija](README.md)

---

> [!WARNING]
> Eng katta xavf texnik emas: real mijoz ma'lumotisiz qurilgan MVP noto'g'ri narsani optimallashtiradi.

## Xavflar

| Xavf | Ta'siri | Choralar |
|---|---|---|
| Birinchi mijoz yo'q | Funksiyalar taxmin asosida quriladi | 3-haftaga qadar bitta mijozdan anonimlashtirilgan namunaviy ma'lumot olish |
| Mijoz bazasi ichki tarmoqda | Bulutdagi demo unga ulana olmaydi | MVP faqat on-prem; demo uchun mijozning Excel eksporti |
| Iflos Excel fayllari | Import xatolari, ishonch yo'qoladi | 20 ta real fayl to'plami bilan testlash, aniq xato xabarlari |
| MSSQL drayveri va kodirovka | Kirill/lotin matnlari buziladi | Docker image'da ODBC 18, `NVARCHAR` bilan test |
| Og'ir so'rov mijozning ishlab turgan bazasini sekinlashtiradi | Mijoz IT'si tizimni o'chiradi | Timeout, pool limiti, kesh; replika bazaga ulanish tavsiyasi |
| Bitta dasturchi, parallel boshqa ishlar | Muddat 2 barobar cho'ziladi | Scope'ni qat'iy ushlash, har hafta demo |
| Litsenziyalar | Tijoriy sotishda cheklov | Faqat MIT/Apache/BSD kutubxonalar; AGPL va ELv2 ishlatilmaydi |

## Ochiq savollar

- [ ] Birinchi pilot mijoz kim va uning ma'lumoti qaysi bazada?
- [ ] 1C integratsiyasi MVP'ga kerakmi yoki Excel eksporti yetarlimi?
- [ ] Mahsulot nomi va brend
- [ ] Narx modeli: litsenziya + o'rnatish + oylik qo'llab-quvvatlash, qaysi nisbatda?
- [ ] Shartnoma qaysi yuridik shakl orqali tuziladi?

---

[← Oldingi: Qabul qilish mezonlari](15-acceptance-criteria.md) · [Mundarija](README.md)
