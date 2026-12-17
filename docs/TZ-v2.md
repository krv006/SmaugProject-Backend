# TZ v2: Interaktiv dashboard — cross-filter, drill-down, drillthrough, RLS va Oracle

> **Sana:** 2026-12-17 · **Muallif:** Kamron Rustamov · **Asl hujjat:** [claude.ai artifact](https://claude.ai/artifact/Gru4kawWiLtsFdsvrzkmNv)

[← Mundarija](README.md) · Bu TZ'ning 2-qismi. 1-qism (MVP): [TZ.md](TZ.md)

## Kirish

v2 dashboardni statik grafiklar to’plamidan interaktiv tahlil vositasiga aylantiradi. Foydalanuvchi 12 viloyatdan bittasini tanlaganda yoki xaritada viloyatni bosganda, dashboarddagi barcha kartalar shu viloyatga moslashadi. Undan keyin u tumanga tushadi (drill-down) yoki filial bo’yicha batafsil sahifaga o’tadi (drillthrough).

Bu hujjat v1 TZ’ning (SQL, fayllar va vizualizatsiya) davomi. v1’dagi stack, metadata modeli va xavfsizlik qoidalari o’z kuchida qoladi, bu yerda faqat qo’shimchalar yoziladi.

**Beshta yangi imkoniyat:**

1. **Bog’liq filtrlar.** Viloyat tanlansa, tuman filtri faqat shu viloyat tumanlarini ko’rsatadi.
2. **Cross-filtering.** Bitta grafikdagi ustun, bo’lak yoki qatorni bosish butun dashboardni filtrlaydi.
3. **Drill-down.** Grafik ichida ierarxiya bo’yicha pastga tushish: viloyat → tuman → filial, yil → oy → kun.
4. **Drillthrough.** Nuqtani o’ng tugma bilan bosib, kontekst saqlangan holda boshqa batafsil dashboardga o’tish.
5. **Row-level security (RLS).** Viloyat menejeri tizimga kirganda faqat o’z viloyati ma’lumotini ko’radi, filtrni olib tashlab ham boshqasini ko’ra olmaydi.

Qo’shimcha ravishda **Oracle Database** ma’lumot manbasi sifatida qo’shiladi.

**Asosiy misol (butun hujjat bo’ylab):** bank yoki distribyutor kompaniyaning “Savdo bo’yicha umumiy” dashboardi. Unda O’zbekiston viloyatlari kesimida KPI’lar, xarita yoki bar grafik, oylar bo’yicha line grafik va filiallar jadvali bor.

## Power BI va Metabase qanday qiladi

Power BI’da vizualni bosish sukut bo’yicha sahifadagi boshqa vizuallarni filtrlaydi, dizayner esa har bir juftlik uchun bu xatti-harakatni o’zgartira oladi. Metabase’da xuddi shu natijaga kartaning “click behavior” sozlamasi orqali dashboard filtrini yangilash bilan erishiladi. v2 Power BI’ning foydalanuvchi tajribasini va Metabase’ning soddaroq texnik modelini birlashtiradi.

| Imkoniyat | Power BI | Metabase | Bizning yechim |
|---|---|---|---|
| Cross-filtering | Nuqtani tanlash sukut bo’yicha sahifadagi boshqa vizuallarni cross-filter yoki cross-highlight qiladi ([manba](https://learn.microsoft.com/en-us/power-bi/explore-reports/end-user-interactions)) | Karta bosilganda dashboard filtri yangilanadi, ya’ni “navigation question” ([manba](https://www.metabase.com/docs/latest/dashboards/interactive)) | Bosish vaqtinchalik “tanlov filtri” yaratadi. U slicer’lardan alohida ko’rinadi, lekin bir xil SQL WHERE’ga aylanadi |
| O’zaro ta’sirni sozlash | Edit interactions: har bir manba → maqsad juftligi uchun Filter, Highlight yoki None ([manba](https://learn.microsoft.com/en-us/power-bi/create-reports/service-reports-visual-interactions)) | Har bir karta uchun qaysi filtrni yangilashini tanlash | Juftlik bo’yicha matritsa: `filter` yoki `none`. Highlight v3’ga qoldiriladi |
| Bog’liq filtrlar | Slicer’lar bir-birini avtomatik toraytiradi | Linked filters ([manba](https://www.metabase.com/releases/2020-10-23-Metabase-0-37.md)) | Filtr qiymatlari boshqa faol filtrlar hisobga olingan holda so’raladi |
| Drill-down | Ierarxiya bo’yicha: bitta nuqtaga tushish, butun vizualni keyingi darajaga o’tkazish yoki Expand ([manba](https://learn.microsoft.com/en-us/power-bi/explore-reports/end-user-drill)) | Drill-through menyusi, zoom | Bitta nuqtaga tushish va “Keyingi daraja”. Expand v3’da |
| Drillthrough | Alohida maqsad sahifa, kontekst filtri bilan, avtomatik “Back” tugmasi ([manba](https://learn.microsoft.com/en-us/power-bi/create-reports/desktop-drillthrough)) | Boshqa dashboard yoki URL’ga parametr bilan o’tish | Boshqa dashboardga o’tish, maydon xaritasi va “Orqaga” tugmasi bilan |
| Dinamik RLS | Rol filtrida `USERPRINCIPALNAME()` orqali kirgan foydalanuvchi emaili bilan solishtirish ([manba](https://learn.microsoft.com/power-bi/admin/service-admin-rls)) | Sandboxing va user attributes (pullik versiyada) | Foydalanuvchi atributlari (`region_code`) va manba darajasida majburiy WHERE |

**Biz uchun asosiy saboqlar:**

- **Drill-down va cross-filter bitta bosishda to’qnashadi.** Power BI’da drill rejimi o’chiq bo’lsa, nuqtani bosish drill qilmaydi, balki boshqa vizuallarni cross-filter qiladi ([manba](https://learn.microsoft.com/en-us/power-bi/explore-reports/end-user-drill)). Biz ham bosish uchun aniq qoida o’rnatamiz: chap bosish cross-filter, drill esa alohida ikonka yoki kontekst menyu orqali.
- **Drillthrough maqsadi o’zi alohida sahifa.** U boshqa sahifalardan kontekst bilan ochiladi va avtomatik “Orqaga” tugmasiga ega bo’ladi.
- **Dinamik RLS bitta rol bilan ishlaydi, har viloyatga alohida rol kerak emas.** Microsoft o’zi ham ko’p hollarda statik rollardan ko’ra `USERPRINCIPALNAME()` asosidagi dinamik qoidalarni tavsiya qiladi ([manba](https://learn.microsoft.com/en-gb/training/modules/enforce-semantic-model-security/2-row-level-security)).

## Doira

v2 to’rtta interaktivlik imkoniyatini, RLS’ni va Oracle’ni qo’shadi. Highlight, bookmark va AI v3’ga qoldiriladi.

| Imkoniyat | v2 ichida | v3 yoki keyin |
|---|---|---|
| Dashboard filtrlari | Bir yoki bir nechta qiymat, sana oralig’i, son oralig’i, matn qidiruvi, bog’liq (kaskad) filtrlar, “Hammasini tozalash” | Nisbiy sana presetlari (masalan “o’tgan yilning shu davri”), saqlangan filtr to’plamlari |
| Cross-filtering | Bar, pie, line (nuqta), jadval qatori, KPI’dan tashqari barcha kartalar; Ctrl+bosish bilan ko’p tanlov; juftlik bo’yicha o’zaro ta’sir matritsasi | Cross-highlight, oraliq tanlash (brush), xarita poligonlari |
| Drill-down | Ta’riflangan ierarxiyalar: geografik va sana; bitta nuqtaga tushish, keyingi darajaga o’tish, yuqoriga chiqish, “breadcrumb” | Expand (bir nechta darajani bir vaqtda ko’rsatish), pivot jadvalda drill |
| Drillthrough | Dashboarddan dashboardga, maydon xaritasi bilan, “Orqaga” tugmasi, kontekst menyu | Boshqa tizimga URL orqali o’tish, tugma-karta |
| RLS | Foydalanuvchi atributlari, manba bo’yicha qoidalar, “Foydalanuvchi sifatida ko’rish” rejimi | Ustun darajasidagi xavfsizlik (CLS), qoidalarni guruhlarga biriktirish |
| Oracle | Oracle 12.1+, thin rejim, servis nomi yoki SID, sxema sinxronizatsiyasi | Thick rejim, Oracle Wallet, TCPS |
| Xarita | O’zbekiston viloyatlari choropleth xaritasi (GeoJSON) | Tumanlar xaritasi, nuqtali xarita |

## Filtr konteksti qanday oqadi

Dashboard filtrlari, cross-filter tanlovlari va drill yo’li har bir karta uchun alohida birlashtiriladi. Keyin ular maydonlar katalogi orqali aniq ustunlarga aylantiriladi va eng oxirida RLS qo’shiladi.

```mermaid
flowchart LR
    F["Dashboard filtrlari<br>Viloyat = Samarqand"] --> E
    S["Cross-filter tanlovlari<br>boshqa kartalarda bosilgan"] --> E
    D["Drill yo'li<br>faqat shu kartaning o'zi"] --> E
    E["1. Effektiv filtrlar<br>o'zaro ta'sir matritsasi bo'yicha"] --> M["2. Maydonlar katalogi<br>Viloyat → region_code ustuni"]
    M --> R["3. RLS (majburiy, oxirgi)<br>region_code IN (user.region)"]
    R --> C["Kesh (Redis)<br>kalitda SQL + RLS qiymati"]
    C -- "keshda bo'lmasa" --> B["Manba baza<br>parametrli WHERE bilan"]
```

RLS kesh kalitidan oldin qo’shilgani uchun bir foydalanuvchining keshlangan natijasi boshqasiga hech qachon tushmaydi. Quyidagi bo’limlar oqimning har bir qismini batafsil yoritadi.

## Dashboard filtrlari va bog’liq filtrlar

Dashboard filtri bitta “maydon”ga (masalan `Viloyat`) ega bo’ladi va har bir kartaning mos ustuniga ulanadi. Viloyat tanlanganda unga ulangan barcha kartalar qayta so’raladi, tuman filtri esa faqat shu viloyat tumanlarini ko’rsatadi.

### Filtr turlari

| Tur | UI | SQL’dagi ko’rinishi |
|---|---|---|
| Kategoriya | Dropdown, qidiruv, bitta yoki ko’p tanlov, “Hammasi” | `col IN (:v1, :v2)` |
| Sana oralig’i | Kalendar + presetlar: bugun, kecha, oxirgi 7/30 kun, bu oy, o’tgan oy, bu chorak, bu yil, o’tgan yil | `col >= :from AND col < :to` |
| Son oralig’i | Ikki maydon: min va max | `col BETWEEN :min AND :max` |
| Matn | “ichida bor” qidiruvi | `LOWER(col) LIKE :q` |
| Mantiqiy | Ha / Yo’q / Hammasi | `col = :b` |

### Filtrni kartalarga ulash (mapping)

1. Muharrir filtr yaratadi: nomi, turi, standart qiymati, majburiy yoki yo’qligi.
2. Har bir karta uchun filtr qaysi ustunga ulanishini tanlaydi. Tizim bir xil nomdagi yoki bir xil semantik turdagi ustunlarni avtomatik taklif qiladi.
3. Karta ulanmagan bo’lsa, filtr unga ta’sir qilmaydi. Kartaning burchagida “Bu kartaga 2 ta filtr ta’sir qilmaydi” degan ikonka ko’rinadi.
4. SQL rejimidagi kartalar uchun filtr SQL ichidagi teg orqali ulanadi: `WHERE 1=1 [[AND region_code = {{viloyat}}]]`. Filtr bo’sh bo’lsa, qavs ichidagi qism olib tashlanadi. Qiymat har doim parametr sifatida bog’lanadi, matnga qo’shilmaydi.

### Bog’liq (kaskad) filtrlar

- Filtr sozlamasida “Quyidagi filtrlar bilan cheklash” ro’yxati bo’ladi. Masalan `Tuman` filtri `Viloyat` bilan cheklanadi.
- Tuman dropdown’i ochilganda backend `SELECT DISTINCT tuman FROM ... WHERE viloyat IN (...)` so’rovini yuboradi va natijani 1000 ta qiymatgacha qaytaradi.
- Ota-filtr o’zgarsa va bola-filtrdagi tanlangan qiymat endi mos kelmasa, bola-filtr avtomatik tozalanadi va foydalanuvchiga qisqa xabar ko’rsatiladi.
- Bog’lanish faqat bir yo’nalishda bo’ladi. Aylana bog’lanish (A → B → A) saqlashda rad etiladi.
- Cheklash uchun ikki ustun bir jadvalda bo’lishi yoki muharrir ko’rsatgan “lookup” so’rovi orqali bog’lanishi shart.

### Filtrlar paneli UX

- Filtrlar dashboard tepasida bir qatorda turadi. 5 tadan ko’p bo’lsa, “Ko’proq filtrlar” tugmasi chiqadi.
- Faol filtrlar soni nishon (badge) bilan ko’rsatiladi. “Hammasini tozalash” tugmasi bor.
- Filtrni o’zgartirish 300 ms debounce bilan qo’llanadi. Ko’p tanlovli dropdown’da esa “Qo’llash” tugmasi bosilgandagina qo’llanadi.
- Standart qiymat (masalan “Bu yil”) dashboard ochilganda avtomatik qo’llanadi.

## Cross-filtering

Grafikdagi elementni bosish dashboardga vaqtinchalik “tanlov filtri” qo’shadi. U bosilgan kartadan boshqa barcha ulangan kartalarni filtrlaydi. Masalan, “Viloyatlar bo’yicha savdo” bar grafigida Samarqand bosilsa, KPI’lar, oylik line grafik va filiallar jadvali faqat Samarqand bo’yicha ko’rsatiladi.

### Xatti-harakat qoidalari

1. **Chap bosish** elementni tanlaydi va tanlov filtrini qo’llaydi. Shu elementni qayta bosish tanlovni bekor qiladi.
2. **Ctrl (Mac’da Cmd) + bosish** tanlovga yana element qo’shadi. Bir maydon ichidagi qiymatlar OR bilan birlashadi: `viloyat IN ('Samarqand', 'Buxoro')`.
3. **Manba kartaning o’zi filtrlanmaydi.** Unda tanlangan element to’liq rangda qoladi, qolganlari 35% shaffoflikda ko’rinadi. Bu foydalanuvchiga solishtirish imkonini beradi.
4. **Turli kartalardagi tanlovlar AND bilan birlashadi.** Masalan, bar’da viloyat va pie’da mahsulot toifasi tanlansa, ikkalasi ham qo’llanadi. Bitta kartada bir vaqtda faqat bitta tanlov to’plami bo’ladi.
5. **Dashboard filtri bilan munosabat.** Agar `Viloyat` dashboard filtri ham mavjud bo’lsa, kartani bosish yangi tanlov yaratmaydi, balki shu dashboard filtrining qiymatini o’rnatadi (Metabase modeli). Natijada filtr paneli va grafik doim bir xil holatni ko’rsatadi.
6. **Bo’sh joyni bosish** yoki `Esc` shu kartadagi tanlovni bekor qiladi.
7. Tanlov filtrlari panelda alohida “chip” bo’lib ko’rinadi: `Viloyat: Samarqand ×` va ularning qaysi kartadan kelgani ko’rsatiladi.

### Qaysi kartalar manba bo’la oladi

| Karta turi | Bosiladigan element | Hosil bo’ladigan filtr |
|---|---|---|
| Bar / stacked bar | Ustun yoki segment | X o’qi qiymati; segmentda X + seriya |
| Pie / donut | Bo’lak | Kategoriya qiymati |
| Line / area | Nuqta | Sana bo’lagi (masalan oy: `>= 2026-03-01 AND < 2026-04-01`) |
| Jadval | Qator yoki katak | Qatorning kategoriya ustunlari |
| Pivot | Qator yoki ustun sarlavhasi | Shu o’lchov qiymati |
| Xarita | Viloyat poligoni | Viloyat kodi |
| KPI raqam | — | Manba bo’la olmaydi, faqat maqsad |

### O’zaro ta’sir matritsasi (Edit interactions)

- Muharrir “O’zaro ta’sirlarni tahrirlash” rejimini yoqadi va manba kartani tanlaydi. Qolgan har bir kartada ikkita ikonka chiqadi: **Filtrlash** va **Ta’sir yo’q**.
- Sukut bo’yicha barcha juftliklar `filter`. Muharrir masalan “Jami (barcha viloyatlar)” KPI’sini `none` qilib qo’yishi mumkin, shunda u hech qachon tanlovga bog’lanmaydi.
- Kartada “Cross-filter manbai bo’lish” sozlamasi alohida o’chirilishi mumkin.
- Matritsa `dashboards.interactions` JSON maydonida saqlanadi: `{"<manba_karta_id>": {"<maqsad_karta_id>": "none"}}`. Faqat sukutdan farq qiladigan juftliklar yoziladi.

### Maydonlar mos kelmasa

Manba kartaning ustuni maqsad kartada bo’lmasligi mumkin (masalan bar `region_name` bo’yicha, jadval esa `region_code` bo’yicha). Bunday holatda:

1. Tizim avval semantik maydon bo’yicha moslaydi (v2’da yangi tushuncha: “Maydon” katalogi, pastda).
2. Mos kelmasa, maqsad karta o’zgarmaydi va burchagida “Tanlov bu kartaga ta’sir qilmaydi” ikonkasi chiqadi.

**Maydonlar katalogi (semantic fields):** Admin bir nechta jadvaldagi ustunlarni bitta mantiqiy maydonga birlashtiradi. Masalan `Viloyat` = `sales.region_code`, `branches.region_id`, `geo.viloyat_kodi`. Cross-filter, dashboard filtri, drill va RLS shu katalog orqali ishlaydi. Bu Power BI’dagi model munosabatlarining (relationships) soddalashtirilgan o’rinbosari.

## Drill-down

Drill-down grafikning o’zini ierarxiyaning keyingi darajasiga o’tkazadi: viloyatlar bar grafigida Samarqand ichiga tushilsa, xuddi shu grafik Samarqand tumanlarini ko’rsatadi. Cross-filter’dan farqi shuki, u boshqa kartalarni emas, kartaning o’zini o’zgartiradi.

### Ierarxiyalar

Admin maydonlar katalogida ierarxiyalarni ta’riflaydi:

| Ierarxiya | Darajalar | Izoh |
|---|---|---|
| Geografiya | Viloyat → Tuman/shahar → Filial | 12 viloyat, Qoraqalpog’iston Respublikasi va Toshkent shahri alohida qiymat bo’lishi mumkin; bu ma’lumotdagi kodlarga bog’liq |
| Sana (avtomatik) | Yil → Chorak → Oy → Kun | Har bir sana ustuni uchun avtomatik yaratiladi |
| Mahsulot | Toifa → Kichik toifa → Mahsulot | Ixtiyoriy, mijoz ma’lumotiga qarab |

### Boshqaruv elementlari (karta sarlavhasida)

- **↓ Drill rejimi:** yoqilganda nuqtani bosish cross-filter emas, drill qiladi. O’chirilganda bosish cross-filter qiladi (Power BI’dagi kabi).
- **⇊ Keyingi daraja:** butun grafikni keyingi darajaga o’tkazadi, masalan barcha viloyatlar o’rniga barcha tumanlar.
- **↑ Yuqoriga:** bir daraja yuqoriga qaytadi.
- **Breadcrumb:** `O'zbekiston › Samarqand › Urgut tumani`. Istalgan bo’lakni bosib o’sha darajaga qaytish mumkin.
- **Kontekst menyu (o’ng tugma):** “Pastga tushish”, “Yuqoriga chiqish”, “Batafsil ko’rish (drillthrough)”, “Tanlovni bekor qilish”.

### Texnik ishlash

1. Karta `drill_state` saqlaydi: `{"hierarchy": "geo", "level": 1, "path": [{"field": "viloyat", "value": "SAM"}]}`.
2. Backend so’rovni qayta yasaydi: GROUP BY joriy daraja ustuniga almashtiriladi, yo’ldagi har bir qiymat WHERE’ga qo’shiladi.
3. Drill faqat query builder kartalarida avtomatik ishlaydi. SQL kartalarida muharrir har bir daraja uchun shablon parametrini (`{{drill_level}}`, `{{drill_value}}`) qo’lda ishlatishi kerak, aks holda drill o’chiq bo’ladi.
4. **Drill qilingan karta boshqa kartalarni filtrlamaydi.** Drill holati faqat shu kartaga tegishli. Agar foydalanuvchi boshqa kartalarni ham shu viloyatga moslashni xohlasa, cross-filter qiladi.
5. Drill holati URL’da saqlanadi va sahifa yangilanganda tiklanadi. Dashboard yopilganda saqlanmaydi.
6. Eng pastki darajada “Pastga tushish” o’chiriladi va o’rniga “Batafsil ko’rish (drillthrough)” taklif qilinadi.

## Drillthrough

Drillthrough foydalanuvchini umumiy dashboarddan batafsil dashboardga olib o’tadi va tanlangan kontekstni o’zi bilan olib boradi. Masalan, filiallar jadvalida “Samarqand filiali №3” qatoridagi o’ng tugma → “Batafsil ko’rish › Filial kartasi” bosiladi. “Filial kartasi” dashboardi shu filial bo’yicha filtrlangan holda ochiladi.

### Maqsad dashboardni sozlash

1. Muharrir dashboard sozlamalarida **“Drillthrough maqsadi”** turini yoqadi.
2. **Drillthrough maydonlari**ni tanlaydi, masalan `Filial` (majburiy) va `Sana` (ixtiyoriy). Har bir maydon maqsad dashboardning filtriga ulanadi.
3. **“Barcha filtrlarni olib o’tish”** sozlamasini tanlaydi. Yoqilgan bo’lsa, manba dashboarddagi barcha faol filtrlar (sana oralig’i, mahsulot toifasi) ham mos maydon bo’lsa o’tkaziladi. O’chirilgan bo’lsa, faqat drillthrough maydonlari o’tadi.
4. Maqsad dashboard to’g’ridan-to’g’ri ochilsa (kontekstsiz), majburiy maydon bo’sh bo’ladi va “Filialni tanlang” bo’sh holat ekrani ko’rsatiladi.

### Foydalanuvchi uchun oqim

1. Manba kartadagi nuqta, ustun yoki qatorda o’ng tugma bosiladi (mobil qurilmada uzoq bosish).
2. Kontekst menyuda “Batafsil ko’rish” ostida faqat mos maqsadlar ro’yxati chiqadi. Mos maqsad degani: uning barcha majburiy maydonlari bosilgan nuqtada mavjud.
3. Maqsad dashboard shu oynada ochiladi. Tepada kontekst paneli bo’ladi: `← Orqaga: Savdo bo'yicha umumiy | Filial: Samarqand №3 | Davr: 2026`.
4. **“Orqaga”** tugmasi manba dashboardni avvalgi filtrlari, tanlovlari va drill holati bilan qaytaradi. Brauzerning orqaga tugmasi ham xuddi shunday ishlaydi.
5. Maqsad dashboardda ham drillthrough bo’lishi mumkin (zanjir). Breadcrumb maksimal 5 darajagacha.

### Ruxsatlar va cheklovlar

- Foydalanuvchida maqsad dashboardni ko’rish ruxsati bo’lmasa, u menyuda umuman ko’rinmaydi.
- RLS maqsad dashboardda ham qo’llanadi. URL’ga boshqa viloyat filialini qo’lda yozish hech narsa bermaydi, faqat bo’sh natija qaytadi.
- Kontekst URL parametrlari orqali uzatiladi: `/d/<target_id>?filial=SAM-03&period=2026-01-01~2026-12-31&from=<source_id>`. Shuning uchun havolani nusxalab boshqa foydalanuvchiga yuborish mumkin.

### Drill-down va drillthrough farqi (UI matnlari uchun)

|  | Drill-down | Drillthrough |
|---|---|---|
| Nima o’zgaradi | Kartaning o’zi, keyingi darajaga | Boshqa dashboard ochiladi |
| Kontekst | Faqat shu kartada | Maqsad dashboardning filtrlariga o’tadi |
| Sozlash | Ierarxiya ta’riflanadi | Maqsad dashboard va maydonlar belgilanadi |
| Qaytish | ↑ Yuqoriga yoki breadcrumb | ← Orqaga tugmasi |

## Row-level security (RLS)

RLS har bir so’rovga foydalanuvchiga bog’liq majburiy WHERE shartini qo’shadi. Samarqand viloyati menejeri tizimga kirganda barcha dashboardlar avtomatik faqat Samarqand bo’yicha ko’rinadi. Filtrni o’zgartirish, URL’ni tahrirlash yoki drillthrough uni chetlab o’ta olmaydi.

### Model: foydalanuvchi atributlari + qoidalar

1. **Foydalanuvchi atributlari.** Admin foydalanuvchiga kalit-qiymat juftliklarini beradi: `region_code = SAM`, `branch_ids = [SAM-01, SAM-03]`. Atribut bir nechta qiymatga ega bo’lishi mumkin. Atributlar guruhdan ham meros qilib olinadi.
2. **RLS qoidasi** maydonlar katalogidagi maydonga biriktiriladi: `Viloyat IN {{user.region_code}}`. Qoida shu maydon ulangan har bir jadvalga, barcha manbalarda qo’llanadi.
3. **Qoidaga kim bo’ysunadi.** Qoida guruhlarga biriktiriladi, masalan “Viloyat menejerlari”. Admin va “Barcha ma’lumot” guruhi a’zolari qoidadan ozod.
4. **Atribut yo’q bo’lsa,** qoida `1 = 0` ga aylanadi va foydalanuvchi hech narsa ko’rmaydi. Xavfsiz sukut: ochiq emas, yopiq.

Bu Power BI’dagi dinamik RLS’ning o’rinbosari. U yerda bitta rol `USERPRINCIPALNAME()` orqali foydalanuvchi emailini xavfsizlik jadvali bilan solishtiradi. Bizda email o’rniga atribut ishlatiladi, chunki ko’p mijozlarda foydalanuvchi bazasi alohida bo’ladi.

### Qo’llanish nuqtasi

- RLS backend’da, so’rov kompilyatsiyasining **eng oxirgi** bosqichida qo’shiladi. Query builder kartalari uchun jadvalga qo’shimcha WHERE sifatida, SQL kartalari uchun esa foydalanuvchi SQL’i subquery’ga o’raladi: `SELECT * FROM (<user_sql>) t WHERE t.region_code IN (:rls_1)`.
- **SQL kartasida RLS maydoni natijada bo’lmasa,** so’rov bajarilmaydi va `RLS_FIELD_MISSING` xatosi qaytadi. RLS ostidagi foydalanuvchilarga SQL muharriri umuman berilmaydi, ular faqat tayyor kartalarni ko’radi.
- Filtr dropdown’larining qiymatlari ham RLS bilan so’raladi. Samarqand menejeri viloyat ro’yxatida faqat Samarqandni ko’radi.
- Fayl manbalarida (DuckDB) ham xuddi shu qoida ishlaydi.
- **Kesh kaliti** RLS qiymatlarini o’z ichiga oladi. Bir foydalanuvchining keshlangan natijasi boshqasiga hech qachon berilmaydi.

### Admin uchun vositalar

- **“Foydalanuvchi sifatida ko’rish”**: Admin dashboardni tanlangan foydalanuvchi ko’zi bilan ochadi. Ekranda sariq banner turadi, harakat audit logga yoziladi.
- Foydalanuvchi profilida unga ta’sir qiluvchi barcha qoidalar ro’yxati ko’rinadi.
- RLS qoidasini yaratish, o’zgartirish yoki o’chirish audit logga yoziladi.

### Muhim cheklov

RLS faqat ilova ichidagi himoya. Mijoz bazasidagi read-only foydalanuvchi baribir barcha viloyatlarni o’qiy oladi. Bank kabi qat’iy talabli mijozlar uchun qo’shimcha variant sifatida Oracle VPD yoki PostgreSQL RLS’dan foydalanish v3’da ko’rib chiqiladi.

## Oracle Database ulanishi

Oracle `python-oracledb` drayverining thin rejimi orqali ulanadi. Bu rejim Oracle Client kutubxonalarini talab qilmaydi va Oracle 12.1 va undan yangi versiyalarga to’g’ridan-to’g’ri ulanadi ([manba](https://python-oracledb.readthedocs.io/en/latest/user_guide/introduction.html)). SQLAlchemy 2 bu drayverni to’g’ridan-to’g’ri qo’llab-quvvatlaydi ([manba](https://python-oracledb.readthedocs.io/en/latest/user_guide/appendix_d.html)), shuning uchun Docker image’ga qo’shimcha narsa o’rnatish shart emas.

### Ulanish formasi

| Maydon | Izoh |
|---|---|
| Host, port | Sukut bo’yicha 1521 |
| Ulanish turi | **Service name** (tavsiya etiladi) yoki **SID** (eski tizimlar uchun) |
| Service name / SID | Masalan `ORCLPDB1` |
| Foydalanuvchi, parol | Faqat o’qish huquqli foydalanuvchi |
| Sxemalar | Sinxronlanadigan sxemalar ro’yxati (masalan `SALES, DWH`). Bo’sh bo’lsa, faqat foydalanuvchining o’z sxemasi |
| Kengaytirilgan | To’liq Easy Connect yoki TNS satri, `call_timeout` (ms), pool hajmi |

SQLAlchemy URL: `oracle+oracledb://user:pass@host:1521/?service_name=ORCLPDB1`.

### Oracle’ga xos talablar

1. **Qatorlar limiti.** Oracle 12c+ uchun `FETCH FIRST :n ROWS ONLY` ishlatiladi. sqlglot `oracle` dialekti limitni shu shaklga o’tkazadi.
2. **Timeout va bekor qilish.** Ulanishga `call_timeout` o’rnatiladi. “To’xtatish” tugmasi `connection.cancel()` ni chaqiradi.
3. **Sxema sinxronizatsiyasi** `ALL_TABLES`, `ALL_VIEWS`, `ALL_TAB_COLUMNS`, `ALL_CONSTRAINTS`, `ALL_CONS_COLUMNS` view’lari orqali, faqat tanlangan sxemalar bo’yicha. `SYS`, `SYSTEM` va boshqa tizim sxemalari doim chiqarib tashlanadi.
4. **Identifikatorlar.** Oracle qo’shtirnoqsiz nomlarni katta harfga o’tkazadi. Query builder nomlarni lug’atdagi aniq ko’rinishida qo’shtirnoq ichida yozadi.
5. **Ma’lumot turlari:**

| Oracle turi | Semantik tur | Eslatma |
|---|---|---|
| `NUMBER(p,0)` | son (butun) |  |
| `NUMBER`, `NUMBER(p,s)`, `BINARY_DOUBLE` | son (kasr) | Python’da `Decimal`, JSON’ga satr sifatida, aniqlik yo’qolmaydi |
| `VARCHAR2`, `NVARCHAR2`, `CHAR` | matn | `CHAR` oxiridagi bo’shliqlar kesiladi |
| `DATE` | sana-vaqt | Oracle `DATE` vaqtni ham saqlaydi |
| `TIMESTAMP`, `TIMESTAMP WITH TIME ZONE` | sana-vaqt | Natija `Asia/Tashkent`ga o’tkaziladi |
| `CLOB`, `NCLOB` | matn (uzun) | Preview’da 1000 belgigacha kesiladi, guruhlash va filtrlashda ishlatilmaydi |
| `BLOB`, `RAW`, `LONG` | qo’llab-quvvatlanmaydi | Ro’yxatda ko’rinadi, lekin tanlab bo’lmaydi |

1. **Bo’sh satr.** Oracle’da bo’sh satr `NULL` hisoblanadi. “Bo’sh” filtri `IS NULL` ga aylanadi.
2. **Sana bo’laklari** (drill uchun): `TRUNC(col, 'YYYY')`, `TRUNC(col, 'Q')`, `TRUNC(col, 'MM')`, `TRUNC(col)`.
3. **Kodirovka.** Thin rejim UTF-8 bilan ishlaydi. Kirill va lotin matnlari `NVARCHAR2` va `VARCHAR2` (AL32UTF8 bazada) bilan test qilinadi.

### Read-only foydalanuvchi uchun skript (mijozga beriladi)

```sql
CREATE USER bi_reader IDENTIFIED BY "<parol>";
GRANT CREATE SESSION TO bi_reader;
-- har bir kerakli jadval yoki view uchun:
GRANT SELECT ON sales.orders TO bi_reader;
GRANT SELECT ON sales.branches TO bi_reader;
```

`SELECT ANY TABLE` huquqini berish tavsiya etilmaydi. Tizim ulanish tekshiruvida USER_TAB_PRIVS va `SESSION_PRIVS` ni o’qib, `INSERT`, `UPDATE`, `DELETE` yoki `ANY` huquqlari bo’lsa ogohlantiradi.

### Thin rejimning cheklovlari

Oracle Wallet, Kerberos yoki 12.1 dan eski versiya kerak bo’lsa, thick rejim va Instant Client talab qilinadi. Bu v2’ga kirmaydi va mijoz bilan alohida kelishiladi.

## Metadata bazasi o’zgarishlari

v2 beshta yangi jadval qo’shadi va to’rtta mavjud jadvalni kengaytiradi. Barcha o’zgarishlar Alembic migratsiyasi orqali, v1 ma’lumotlarini buzmasdan qo’llanadi.

### Yangi jadvallar

| Jadval | Asosiy maydonlar | Vazifasi |
|---|---|---|
| `semantic_fields` | org_id, name (`Viloyat`), type (`category`/`date`/`number`), display_format, lookup_question_id | Maydonlar katalogi |
| `semantic_field_columns` | semantic_field_id, db_column_id, transform (masalan `UPPER`) | Maydonni jadval ustunlariga bog’lash |
| `hierarchies` | org_id, name (`Geografiya`), levels (JSONB: tartiblangan semantic_field_id ro’yxati) | Drill ierarxiyalari |
| `user_attributes` | user_id yoki group_id, key (`region_code`), values (JSONB massiv) | RLS uchun atributlar |
| `rls_policies` | org_id, name, semantic_field_id, attribute_key, operator (`in`/`eq`), applies_to_group_ids, exempt_group_ids, is_active | RLS qoidalari |

### Kengaytirilgan jadvallar

| Jadval | Yangi maydonlar |
|---|---|
| `data_sources` | `engine` ga `oracle` qiymati; `options` ichida `service_name`, `sid`, `dsn`, `call_timeout_ms` |
| `dashboards` | `filters` (JSONB, kengaytirildi: `depends_on`, `semantic_field_id`, `default`), `interactions` (JSONB: o’zaro ta’sir matritsasi), `is_drillthrough_target` (bool), `drillthrough_fields` (JSONB: semantic_field_id, majburiylik), `pass_all_filters` (bool) |
| `dashboard_cards` | `filter_mappings` (semantic_field_id → ustun yoki SQL teg), `cross_filter_source` (bool), `drill_hierarchy_id`, `drill_enabled` (bool) |
| `questions` | `sql_template_tags` (JSONB: SQL’dagi `{{...}}` teglari va turlari) |

### Saqlanmaydigan holat

Cross-filter tanlovlari va drill holati bazada **saqlanmaydi**. Ular faqat brauzerda va URL’da yashaydi. Bu Looker yondashuviga o’xshaydi: u yerda ham cross-filtrlar dashboardda saqlanmaydi, lekin havola orqali ulashiladi ([manba](https://docs.cloud.google.com/looker/docs/cross-filtering-dashboards?authuser=0)).

## API o’zgarishlari

Asosiy o’zgarish: karta natijasini so’raganda frontend endi butun filtr kontekstini yuboradi, backend esa uni har bir karta uchun alohida hisoblaydi. Boshqa endpointlar shu kontekstni ishlatadi.

### Filtr konteksti (so’rov tanasi)

```json
{
  "dashboard_id": "d-123",
  "card_id": "c-7",
  "filters": [
    {"field": "viloyat", "op": "in", "values": ["SAM"]},
    {"field": "sana", "op": "between", "values": ["2026-01-01", "2026-12-31"]}
  ],
  "selections": [
    {"source_card_id": "c-2", "field": "mahsulot_toifasi", "values": ["Ichimliklar"]}
  ],
  "drill": {"hierarchy": "geo", "path": [{"field": "viloyat", "value": "SAM"}]}
}
```

Backend tartibi: dashboard filtrlari → o’zaro ta’sir matritsasi bo’yicha qo’llanadigan tanlovlar (kartaning o’z tanlovi bundan mustasno) → drill yo’li → **RLS (oxirgi, majburiy)**. Har bir maydon `semantic_field_columns` orqali kartadagi aniq ustunga aylantiriladi.

### Yangi va o’zgargan endpointlar

| Metod | Yo’l | Vazifasi | Rol |
|---|---|---|---|
| POST | `/dashboards/{id}/cards/{card_id}/results` | Filtr konteksti bilan karta natijasi | Ko’rish ruxsati |
| POST | `/dashboards/{id}/filters/{filter_id}/values` | Bog’liq filtr qiymatlari, boshqa faol filtrlar va RLS hisobga olingan holda; `q` qidiruv parametri | Ko’rish ruxsati |
| PATCH | `/dashboards/{id}/interactions` | O’zaro ta’sir matritsasini saqlash | Tahrirlash ruxsati |
| GET | `/dashboards/{id}/drillthrough-targets?card_id=&fields=` | Shu nuqtadan o’tish mumkin bo’lgan maqsad dashboardlar | Ko’rish ruxsati |
| GET, POST, PATCH, DELETE | `/semantic-fields` | Maydonlar katalogi va ularning ustunlari | Admin |
| GET, POST, PATCH, DELETE | `/hierarchies` | Ierarxiyalar | Admin |
| GET, PUT | `/users/{id}/attributes`, `/groups/{id}/attributes` | RLS atributlari | Admin |
| GET, POST, PATCH, DELETE | `/rls-policies` | RLS qoidalari | Admin |
| GET | `/users/{id}/effective-rls` | Foydalanuvchiga ta’sir qiluvchi qoidalar va yakuniy shartlar | Admin |
| POST | `/impersonate/{user_id}` | “Foydalanuvchi sifatida ko’rish” sessiyasi, 30 daqiqa | Admin |
| POST | `/data-sources/test` | `engine: "oracle"` qo’shildi | Admin |

### Yangi xato kodlari

`RLS_FIELD_MISSING`, `RLS_NO_ATTRIBUTE` (ogohlantirish sifatida), `FILTER_FIELD_NOT_MAPPED`, `DRILL_NOT_SUPPORTED`, `DRILLTHROUGH_TARGET_FORBIDDEN`, `ORACLE_THICK_MODE_REQUIRED`.

## Frontend: holat boshqaruvi, URL va UX

Dashboardning interaktiv holati bitta joyda, Zustand store’da saqlanadi va URL bilan sinxronlanadi. Har bir karta shu holatdan o’z so’rov kalitini hosil qiladi. TanStack Query kalit o’zgarganda faqat ta’sirlangan kartalarni qayta so’raydi.

### Holat tuzilishi

```ts
type DashboardState = {
  filters: Record<FilterId, FilterValue>;          // dashboard filtrlari
  selections: Record<CardId, Selection>;           // cross-filter tanlovlari
  drill: Record<CardId, DrillState>;               // har kartaning drill yo'li
  drillthroughStack: { dashboardId: string; url: string }[]; // "Orqaga" uchun
};
```

- Karta uchun so’rov kaliti: `['card', cardId, effectiveFilters(cardId)]`. `effectiveFilters` dashboard filtrlarini, o’zaro ta’sir matritsasi bo’yicha boshqa kartalarning tanlovlarini va kartaning o’z drill holatini birlashtiradi. Kartaning o’z tanlovi kalitga kirmaydi, shuning uchun manba karta qayta so’ralmaydi.
- Tanlovga ta’sir qilmaydigan kartalarning kaliti o’zgarmaydi va ular tarmoqqa so’rov yubormaydi.

### URL formati

`/d/<id>?f.viloyat=SAM,BUX&f.sana=2026-01-01~2026-12-31&s.c2.toifa=Ichimliklar&d.c5=geo:SAM`

- `f.` — dashboard filtrlari, `s.<card>.` — tanlovlar, `d.<card>` — drill yo’li.
- Har bir o’zgarish `history.replaceState` bilan yoziladi. Drillthrough esa `pushState` bilan yoziladi, shuning uchun brauzerning “Orqaga” tugmasi to’g’ri ishlaydi.
- URL 2000 belgidan oshsa, holat qisqa kod bilan saqlanadi (`?state=abc123`). Bu kod Redis’da 30 kun turadi.

### ECharts integratsiyasi

- `chart.on('click', ...)` hodisasi bosilgan elementning qiymatini maydonlar katalogi bo’yicha tanlovga aylantiradi.
- Tanlanmagan elementlar `itemStyle.opacity = 0.35` bilan xira ko’rsatiladi.
- Kontekst menyu `contextmenu` hodisasi orqali o’zimizning React menyuda ochiladi. Brauzerning standart menyusi bloklanadi.
- Viloyatlar xaritasi ECharts `map` seriyasi va O’zbekiston viloyatlari GeoJSON fayli bilan chiziladi. GeoJSON litsenziyasi ochiq (ODbL yoki shunga o’xshash) bo’lishi tekshiriladi.

### UX qoidalari

- Yuklanayotgan karta eski natijani 50% xiralikda ko’rsatib turadi va ustida spinner bo’ladi. Bo’sh joy sakrab ketmaydi.
- Har bir kartada “Bu kartaga nima ta’sir qilyapti” tooltip’i bor: faol filtrlar, tanlovlar, drill yo’li va RLS mavjudligi (qiymati emas).
- Klaviatura: `Esc` — kartadagi tanlovni bekor qilish, `Alt+↑` — drill yuqoriga, `Alt+←` — drillthrough’dan orqaga.
- Mobil qurilmada: bosish = tanlov, uzoq bosish = kontekst menyu.
- Barcha yangi matnlar uz, ru, en tillarida bo’ladi.

## Unumdorlik va kesh

Interaktivlik so’rovlar sonini ko’paytiradi: 10 kartali dashboardda bitta bosish 9 ta yangi so’rov degani. Shuning uchun maqsad shunday: bosishdan keyin barcha kartalar 1,5 soniyada yangilanishi kerak (kesh yo’q holatda, 1 mln qatorli jadvalda).

| Chora | Tafsilot |
|---|---|
| Kesh kaliti | `hash(sql + parametrlar + rls_qiymatlari + manba_id)`. RLS qiymati kalitda bo’lgani uchun natija foydalanuvchilar orasida aralashmaydi |
| Kesh TTL | Kartaning sozlamasi bo’yicha (standart 10 daqiqa). Bir xil filtr kombinatsiyasiga qaytish darhol javob beradi |
| Parallel so’rovlar | Frontend bir vaqtda maksimal 6 ta karta so’rovini yuboradi, qolganlari navbatda turadi |
| Bekor qilish | Foydalanuvchi tez-tez bossa, eski so’rovlar `AbortController` bilan frontend’da va bazada (`cancel`) bekor qilinadi |
| Debounce | Filtr o’zgarishlari 300 ms, cross-filter bosishlari esa darhol qo’llanadi |
| Filtr qiymatlari | Bog’liq filtr qiymatlari 5 daqiqa keshlanadi, kalitda ota-filtr qiymatlari va RLS bor |
| Manba bazaga bosim | Manba bo’yicha ulanishlar pool’i (standart 5) chegara bo’lib qoladi. Pool to’lsa, so’rov navbatda kutadi, xato bermaydi |
| Indeks tavsiyasi | Admin panelida “Ko’p filtrlanadigan ustunlar” hisoboti: qaysi ustunlar bo’yicha ko’p filtrlanishi. Bu mijoz DBA’siga indeks qo’yish uchun beriladi |

**Oldindan agregatsiya (v3):** og’ir dashboardlar uchun DuckDB’ga kunlik agregat jadvallar tayyorlash. v2’ga kirmaydi, lekin kesh qatlami bunga tayyor holda yoziladi.

## Qabul qilish mezonlari

v2 quyidagi 14 ta ssenariy staging muhitida test ma’lumotlari bilan bajarilganda qabul qilinadi. Test ma’lumotlari: 14 hududiy birlik (12 viloyat, Qoraqalpog’iston, Toshkent shahri), 200 tuman, 500 filial, 1 mln savdo qatori.

**Filtrlar**

- Viloyat filtrida Samarqand tanlansa, unga ulangan 8 ta kartaning hammasi 1,5 soniyada yangilanadi
- Tuman filtri faqat Samarqand tumanlarini ko’rsatadi. Viloyat Buxoroga almashtirilsa, oldin tanlangan Samarqand tumani avtomatik tozalanadi
- SQL kartasidagi `[[AND region_code = {{viloyat}}]]` filtr bo’sh bo’lganda olib tashlanadi, `'; DROP` kabi qiymat SQL’ga matn bo’lib tushmaydi

**Cross-filtering**

- Bar grafikda Samarqand bosilsa, boshqa kartalar filtrlanadi, bar’ning o’zida esa boshqa viloyatlar xira bo’lib qoladi
- Ctrl+bosish bilan Samarqand va Buxoro tanlansa, `IN` sharti bilan ikkalasi ko’rsatiladi. Qayta bosish tanlovni bekor qiladi
- O’zaro ta’sir matritsasida `none` qilingan “Jami” KPI’si tanlovdan keyin ham o’zgarmaydi va qayta so’ralmaydi
- `Viloyat` dashboard filtri bo’lsa, bar’ni bosish filtr panelidagi qiymatni o’zgartiradi

**Drill-down va drillthrough**

- Drill rejimida Samarqand bosilsa, grafik Samarqand tumanlarini ko’rsatadi, breadcrumb’da `O'zbekiston › Samarqand` paydo bo’ladi, boshqa kartalar o’zgarmaydi
- Filiallar jadvalida o’ng tugma → “Batafsil ko’rish › Filial kartasi” maqsad dashboardni shu filial va joriy sana oralig’i bilan ochadi. “Orqaga” barcha avvalgi holatni tiklaydi
- Ruxsati yo’q maqsad dashboard kontekst menyuda ko’rinmaydi

**RLS**

- `region_code = SAM` atributli foydalanuvchi barcha dashboardlarda faqat Samarqandni ko’radi, viloyat filtrida faqat Samarqand bor
- Shu foydalanuvchi URL’ga `f.viloyat=BUX` yozsa, bo’sh natija oladi, Buxoro ma’lumoti hech qayerda ko’rinmaydi (API javoblari ham tekshiriladi)
- Atributi bo’lmagan menejer hech qanday qator ko’rmaydi, admin esa “Foydalanuvchi sifatida ko’rish” orqali buni tasdiqlaydi

**Oracle**

- Oracle 19c test bazasi service name orqali ulanadi, `SALES` sxemasi sinxronlanadi, `NUMBER`, `DATE`, `NVARCHAR2` (kirill matn bilan) to’g’ri ko’rsatiladi, yuqoridagi barcha filtr, drill va RLS ssenariylari Oracle manbasida ham o’tadi

## Reja

v2 bitta to’liq vaqtli dasturchi uchun taxminan 10 hafta oladi. Maydonlar katalogi birinchi turadi, chunki filtr, cross-filter, drill va RLS hammasi unga tayanadi.

| Bosqich | Hafta | Ishlar | Demo |
|---|---|---|---|
| 1. Maydonlar | 1–2 | Maydon katalogi, filtr mapping, SQL teglari, kaskad filtrlar | Viloyat filtri |
| 2. Cross-filter | 3–4 | ECharts bosish, ko'p tanlov, matritsa UI, URL holati | Bosib filtrlash |
| 3. Drill | 5–6 | Ierarxiyalar, breadcrumb, drillthrough, "Orqaga" va kontekst | Filial kartasi |
| 4. RLS | 7–8 | Atributlar, qoidalar, SQL o'rash, "Foydalanuvchi sifatida ko'rish" | Xavfsizlik testi |
| 5. Oracle, xarita | 9–10 | Oracle thin, tur xaritasi, viloyat xaritasi, yuklama testi | Pilot demo |

Har bosqich ishlaydigan demo bilan tugaydi.

RLS rejada 4-bosqichda turibdi, lekin uning qo’llanish nuqtasi (so’rov kompilyatsiyasining oxirgi qadami) 1-bosqichdayoq bo’sh interfeys sifatida qo’yiladi. Shunda keyingi kodni qayta yozish kerak bo’lmaydi. Bank pilotida Oracle birinchi kerak bo’lsa, 5-bosqichni 1-bosqichdan keyinga ko’chirish mumkin.

## Xavflar va ochiq savollar

Eng katta texnik xavf: maydonlar katalogi. Agar mijoz jadvallarida viloyat kodlari bir xil bo’lmasa (bir joyda `SAM`, boshqasida `14`, uchinchisida `Samarqand vil.`), cross-filter va RLS jimgina noto’g’ri natija beradi.

| Xavf | Ta’siri | Choralar |
|---|---|---|
| Turli jadvallarda viloyat kodlari mos emas | Filtr ba’zi kartalarda bo’sh natija beradi | Maydonlar katalogida `transform` va kodlar mos lug’ati (mapping jadvali); “Mos kelmagan qiymatlar” hisoboti |
| RLS SQL kartalarida chetlab o’tilishi | Ma’lumot sizib chiqishi | RLS ostidagilarga SQL muharriri yo’q; subquery o’rash; RLS uchun alohida avtotestlar to’plami |
| Bitta bosishda ko’p so’rov | Mijoz bazasiga yuklama | Kesh, pool limiti, bekor qilish, matritsada keraksiz bog’lanishlarni o’chirish |
| Drill va cross-filter bosishi chalkash | Foydalanuvchi adashadi | Aniq qoida: bosish = cross-filter, drill = alohida rejim; foydalanuvchi testi 3 kishi bilan |
| Oracle thin rejimi yetmasligi | Bankda ulanib bo’lmaydi | Birinchi uchrashuvda Oracle versiyasi, autentifikatsiya va Wallet bor-yo’qligini so’rash |
| Viloyatlar GeoJSON litsenziyasi va aniqligi | Xarita noto’g’ri yoki litsenziyasiz | Ochiq litsenziyali manbani tekshirish; xarita bo’lmasa bar grafik bilan ishlash |

**Ochiq savollar:**

- Pilot mijozda viloyatlar qanday kodlangan va qaysi jadvallarda?
- RLS faqat viloyat bo’yicha kerakmi yoki filial va mahsulot bo’yicha ham?
- RLS ilova darajasida yetarlimi yoki mijoz (bank) baza darajasidagi himoyani ham talab qiladimi (Oracle VPD)?
- Drillthrough uchun qaysi batafsil dashboardlar birinchi navbatda kerak: filial kartasi, mijoz kartasi, mahsulot kartasi?
- Oracle versiyasi va ulanish usuli (service name, SID, TNS, Wallet)?

## Manbalar

- [How visuals cross-filter each other in a Power BI report](https://learn.microsoft.com/en-us/power-bi/explore-reports/end-user-interactions) — Microsoft Learn
- [Change how visuals interact in a Power BI report](https://learn.microsoft.com/en-us/power-bi/create-reports/service-reports-visual-interactions) — Microsoft Learn
- [Drill mode in the Power BI service](https://learn.microsoft.com/en-us/power-bi/explore-reports/end-user-drill) — Microsoft Learn
- [Set up drillthrough in Power BI reports](https://learn.microsoft.com/en-us/power-bi/create-reports/desktop-drillthrough) — Microsoft Learn
- [Row-level security (RLS) with Power BI](https://learn.microsoft.com/power-bi/admin/service-admin-rls) — Microsoft Learn
- [Implement row-level security](https://learn.microsoft.com/en-gb/training/modules/enforce-semantic-model-security/2-row-level-security) — Microsoft Learn
- [Dashboard interactivity](https://www.metabase.com/docs/latest/dashboards/interactive) — Metabase
- [Metabase 0.37: cross-filtering va linked filters](https://www.metabase.com/releases/2020-10-23-Metabase-0-37.md) — Metabase
- [Cross-filtering dashboards](https://docs.cloud.google.com/looker/docs/cross-filtering-dashboards?authuser=0) — Looker
- [Introduction to python-oracledb](https://python-oracledb.readthedocs.io/en/latest/user_guide/introduction.html) — Oracle
- [python-oracledb: SQLAlchemy bilan ulanish](https://python-oracledb.readthedocs.io/en/latest/user_guide/appendix_d.html) — Oracle
