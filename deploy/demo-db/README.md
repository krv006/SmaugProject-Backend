# Demo baza: savollar va grafiklar qo'llanmasi

Sinov uchun "mebel do'koni" bazasi (`demo-db`) va unga tayyor 30 ta savol + 3 ta dashboard.

## Serverda ishga tushirish

```bash
cd /var/www/smaug_backend && git pull
docker compose -f deploy/demo-db/docker-compose.yml up -d          # 1. demo baza
docker compose -p smaug -f deploy/docker-compose.yml exec -T api \
    python - < deploy/demo-db/seed_questions.py                    # 2. manba, savollar, dashboardlar
```

Skript birinchi faol Admin nomidan ishlaydi (boshqasi kerak bo'lsa: `exec -e SEED_ADMIN_EMAIL=... -T api`). Qayta ishga tushirilsa, borlarini o'tkazib yuboradi. Natija: **"Demo: Mebel do'koni"** kolleksiyasi, ichida savollar va dashboardlar. Kolleksiya umumiy: boshqa guruhlarga `PUT /collections/{id}/permissions` bilan `view` bering.

## Jadvallar va ulardan nima chiqadi

| Jadval | Asosiy ustunlar | Nima qilsa bo'ladi |
|---|---|---|
| `sales_daily` (view) | `day`, `region`, `branch`, `orders`, `items`, `revenue` | **Eng qulay manba.** Vaqt bo'yicha line/area, hudud yoki filial bo'yicha bar, KPI. Join kerak emas, builder'da ishlaydi |
| `product_sales` (view) | `product`, `category`, `material`, `color`, `sold_qty`, `revenue`, `gross_profit` | Mahsulot va kategoriya bo'yicha bar, material bo'yicha pie |
| `orders` | `ordered_at`, `status`, `channel`, `payment_method`, `discount_pct` | Statuslar, kanallar, to'lov turlari: pie/bar; oylik soni: line/stacked |
| `order_items` | `order_id`, `product_id`, `quantity`, `unit_price` | Faqat SQL'da join bilan: tushum, foyda |
| `payments` | `paid_at`, `amount`, `method`, `is_refund` | O'rtacha chek (KPI, line) |
| `customers` | `registered_at`, `segment`, `gender`, `birth_date`, `region_id` | Segment pie, yangi mijozlar line, yosh guruhlari bar |
| `products`, `categories` | `price`, `cost`, `material`, `color` | Narx/tannarx tahlili, jadval |
| `regions`, `branches` | `name`, `population`, `area_m2` | Join orqali hudud kesimi |
| `stock` | `branch_id`, `product_id`, `quantity` | Kam qoldiq jadvali |
| `hr.employees` | `position`, `salary`, `hire_date`, `fired_date` | Lavozim bo'yicha maosh bar, xodimlar soni |
| `marketing.campaigns` | `channel`, `budget`, `leads`, `sales`, `started_on` | Kanal samaradorligi bar, kampaniyalar jadvali |

Ma'lumot 2024-01-01 dan bugungacha; dekabr, mart va dam olish kunlarida savdo ko'proq (grafikda mavsumiylik ko'rinadi).

## Qaysi grafik qachon

| Grafik | Natija shakli | Misol |
|---|---|---|
| **KPI** | 1 qator, 1 son | Jami tushum, buyurtmalar soni |
| **Line** | X: sana (oy/kun), Y: 1+ son | Oylik tushum; tushum va foyda (2 chiziq) |
| **Area** | X: sana, Y: son | Kunlik buyurtmalar |
| **Bar** | X: kategoriya, Y: 1+ son | Hududlar bo'yicha tushum; top 10 (gorizontal) |
| **Stacked bar** | X, seriya, son (uzun format) | Hudud × kanal; oy × status |
| **Pie** | Kategoriya (7 tagacha), son | Statuslar, to'lov turlari |
| **Pivot** | Qator, ustun, qiymat | Hudud × kategoriya |
| **Table** | Istalgan | Tugayotgan tovarlar, top mijozlar |

## Builder'da qo'lda qilish (SQL'siz)

**Line: oylik tushum.** Manba `Demo mebel` → jadval `sales_daily` → Summarize: `Sum of revenue` → Group by: `day`, qadam `month` → Sort: `day` ↑ → Bajarish (avtomatik line tanlanadi).

**Bar: hududlar bo'yicha tushum.** `sales_daily` → `Sum of revenue` → Group by `region` → Sort `sum_revenue` ↓ → Bar.

**Stacked bar: oylik statuslar.** `orders` → `Count` → Group by `ordered_at` (month) va `status` → Stacked bar, seriya `status`.

**KPI: bu yilgi tushum.** `sales_daily` → Filter `day` = this year → `Sum of revenue` → KPI.

Agregat ustuni nomi `func_ustun` ko'rinishida bo'ladi: `sum_revenue`, `avg_salary`, `count`.

## Tayyor savollar (seed_questions.py)

| Grafik | Savol | Turi | Manba |
|---|---|---|---|
| KPI | Tushum (bu yil) | builder | `sales_daily` |
| KPI | Buyurtmalar soni | builder | `sales_daily` |
| KPI | O'rtacha chek | SQL | `payments` |
| KPI | Mijozlar soni | builder | `customers` |
| Line | Oylik tushum | builder | `sales_daily` |
| Area | Kunlik buyurtmalar (oxirgi 90 kun) | builder | `sales_daily` |
| Line | Tushum va yalpi foyda (oylik), 2 chiziq | SQL | `orders` + `order_items` + `products` |
| Line | Yillar solishtiruvi (seriya: yil) | SQL | `sales_daily` |
| Line | O'rtacha chek (oylik) | SQL | `payments` |
| Line | Qaytarish va bekor qilish ulushi, % | SQL | `orders` |
| Line | Yangi mijozlar (oylik) | builder | `customers` |
| Bar | Hududlar bo'yicha tushum | builder | `sales_daily` |
| Bar | Top 10 filial (gorizontal) | builder | `sales_daily` |
| Bar | Kategoriyalar: tushum va foyda (2 ustun) | builder | `product_sales` |
| Bar | Top 10 mahsulot (gorizontal) | builder | `product_sales` |
| Bar | Savdo kanallari | builder | `orders` |
| Bar | Hafta kunlari bo'yicha savdo | SQL | `orders` |
| Bar | Lavozimlar bo'yicha o'rtacha maosh | builder | `hr.employees` |
| Bar | Mijozlar yosh guruhlari | SQL | `customers` |
| Bar | Marketing: bitta sotuv narxi | SQL | `marketing.campaigns` |
| Stacked bar | Hududlar bo'yicha tushum (kanallar kesimida) | SQL | 4 jadval join |
| Stacked bar | Oylik buyurtmalar (statuslar bo'yicha) | builder | `orders` |
| Pie | Buyurtma statuslari, to'lov turlari, mijoz segmentlari, material ulushi | builder | `orders`, `customers`, `product_sales` |
| Pivot | Hudud x kategoriya tushumi | SQL | 6 jadval join |
| Table | Tugayotgan tovarlar, marketing kampaniyalari, top 20 mijoz | SQL / builder | `stock`, `campaigns`, `customers` |

## Dashboardlar

| Dashboard | Kartalar | Filtrlar |
|---|---|---|
| **Savdo paneli** | Sarlavha, 4 KPI, oylik tushum, hududlar, kunlik buyurtmalar, top filiallar, hudud × kanal | **Sana** (standart: oxirgi 12 oy) va **Hudud**: `sales_daily` asosidagi kartalarga ulangan. Avto-yangilanish 15 daqiqa |
| **Mahsulotlar va mijozlar** | Kategoriyalar, material, top mahsulotlar, segment, to'lov turlari, yangi mijozlar, yosh, pivot, top mijozlar, kam qoldiq | Yo'q |
| **Trendlar va operatsiyalar** | Tushum va foyda, yillar solishtiruvi, o'rtacha chek, statuslar, qaytarishlar, hafta kunlari, kanallar, maosh, marketing | Yo'q |

## viz_settings (frontend formati)

Backend `viz_settings` ni talqin qilmaydi, uni frontend (smaug-front) o'z sxemasi bilan tekshiradi. Sxemaga mos kelmasa, frontend grafik o'rniga jadval ko'rsatadi ("Saved visualization settings are invalid"). Seed skript qisqa yozuvni `frontend_settings()` bilan shu formatga o'giradi:

```json
{
  "version": 1,
  "variant": "stacked_bar",
  "mapping": {
    "x": {"name": "hudud"},
    "measures": [{"name": "tushum"}],
    "series": {"name": "kanal"}
  },
  "display": {"legend": true, "legendPosition": "bottom", "percentages": false},
  "format": {"decimals": 0, "compact": true, "suffix": " so'm"},
  "table": []
}
```

| Maydon | Qiymatlar |
|---|---|
| `variant` | `table`, `kpi`, `vertical`/`horizontal` (`viz_type: bar`), `stacked_bar`, `line`, `area`, `pie`/`donut` (`viz_type: pie`), `pivot`. `viz_type` ga mos bo'lishi shart |
| `mapping` | `x`, `measures` (16 tagacha), `series`, `pivotColumn`, `comparison`: har biri `{"name": "ustun"}` |
| `format` | `decimals` (0–12), `style` (`decimal`/`percent`), `compact`, `prefix`, `suffix`, `date` (`short`/`medium`/`iso`) |
| `table` | `[{"field": {"name"}, "hidden", "label", "align", "rule": {"operator": "gte"/"lte", "value"}}]` |

Avvalgi versiya bilan yaratilgan savollar skript qayta ishga tushirilganda shu formatga yangilanadi.
