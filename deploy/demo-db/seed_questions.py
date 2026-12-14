"""Demo baza (deploy/demo-db) uchun tayyor savollar va dashboardlarni yaratadi.

Hammasi oddiy API orqali o'tadi (tekshiruvlar, ruxsatlar, audit), parol kerak emas: skript
birinchi faol Admin nomidan ishlaydi. Qayta ishga tushirilsa, borlarini o'tkazib yuboradi.

Serverda (api konteyneri ichida):
    docker compose -p smaug -f deploy/docker-compose.yml exec -T api python - < deploy/demo-db/seed_questions.py

Sozlash (ixtiyoriy, muhit o'zgaruvchilari): SEED_ADMIN_EMAIL, DEMO_HOST (demo-db), DEMO_PORT (5432).
"""

import os
import sys
import time
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy import select

import app.db.models  # noqa: F401  (FK'lar uchun barcha modellar)
from app.core import database
from app.core.security import create_token
from app.main import app
from app.users.models import Role, User

API = "/api/v1"
SOURCE_NAME = "Demo mebel"
COLLECTION_NAME = "Demo: Mebel do'koni"
SOM = {"suffix": " so'm", "compact": True}

# ---------------------------------------------------------------- Savollar
#
# viz_settings qisqa yozuvi (frontend_settings() uni frontend formatiga o'giradi):
#   x: X o'qi ustuni, y: son ustunlari, series: seriya (stacked_bar, ko'p chiziqli line),
#   horizontal: gorizontal bar, donut, format: son formati, pivot: {rows, columns, values},
#   hidden: yashirin ustunlar, conditional: jadvalda qiymat <= N bo'lsa ajratish.
# Builder savollarda "table" jadval nomi (sxema.jadval), SQL savollarda "sql".

Q: list[dict[str, Any]] = [
    # ---- KPI
    {
        "key": "kpi_revenue_year",
        "name": "Tushum (bu yil)",
        "description": "Bekor qilingan va qaytarilganlarsiz, chegirma hisobga olingan.",
        "table": "public.sales_daily",
        "spec": {
            "aggregations": [{"func": "sum", "column": "revenue"}],
            "filters": [{"column": "day", "op": "this_year"}],
        },
        "viz_type": "kpi",
        "viz_settings": {"y": ["sum_revenue"], "format": SOM},
    },
    {
        "key": "kpi_orders",
        "name": "Buyurtmalar soni",
        "table": "public.sales_daily",
        "spec": {"aggregations": [{"func": "sum", "column": "orders"}]},
        "viz_type": "kpi",
        "viz_settings": {"y": ["sum_orders"]},
    },
    {
        "key": "kpi_avg_check",
        "name": "O'rtacha chek",
        "sql": """
            SELECT round(avg(p.amount)) AS ortacha_chek
            FROM payments p
            WHERE NOT p.is_refund
        """,
        "viz_type": "kpi",
        "viz_settings": {"y": ["ortacha_chek"], "format": SOM},
    },
    {
        "key": "kpi_customers",
        "name": "Mijozlar soni",
        "table": "public.customers",
        "spec": {"aggregations": [{"func": "count"}]},
        "viz_type": "kpi",
        "viz_settings": {"y": ["count"]},
    },
    # ---- Line / area: vaqt bo'yicha
    {
        "key": "line_revenue_month",
        "name": "Oylik tushum",
        "table": "public.sales_daily",
        "spec": {
            "aggregations": [{"func": "sum", "column": "revenue"}],
            "group_by": [{"column": "day", "step": "month"}],
            "order_by": [{"by": "day"}],
        },
        "viz_type": "line",
        "viz_settings": {"x": "day", "y": ["sum_revenue"], "format": SOM},
    },
    {
        "key": "area_orders_daily",
        "name": "Kunlik buyurtmalar (oxirgi 90 kun)",
        "table": "public.sales_daily",
        "spec": {
            "aggregations": [{"func": "sum", "column": "orders"}],
            "filters": [{"column": "day", "op": "last_days", "value": 90}],
            "group_by": [{"column": "day", "step": "day"}],
            "order_by": [{"by": "day"}],
        },
        "viz_type": "area",
        "viz_settings": {"x": "day", "y": ["sum_orders"]},
    },
    {
        "key": "line_revenue_profit",
        "name": "Tushum va yalpi foyda (oylik)",
        "description": "Ikki chiziq: tushum va foyda (tushum - tannarx).",
        "sql": """
            SELECT date_trunc('month', o.ordered_at)::date AS oy,
                   sum(i.quantity * i.unit_price) AS tushum,
                   sum(i.quantity * (i.unit_price - p.cost)) AS foyda
            FROM orders o
            JOIN order_items i ON i.order_id = o.id
            JOIN products p ON p.id = i.product_id
            WHERE o.status = 'Yetkazildi'
            GROUP BY 1
            ORDER BY 1
        """,
        "viz_type": "line",
        "viz_settings": {"x": "oy", "y": ["tushum", "foyda"], "format": SOM},
    },
    {
        "key": "line_year_over_year",
        "name": "Yillar solishtiruvi (oyma-oy tushum)",
        "description": "Har bir yil alohida chiziq: X oy raqami, seriya yil.",
        "sql": """
            SELECT extract(month FROM day)::int AS oy,
                   extract(year FROM day)::int::text AS yil,
                   sum(revenue) AS tushum
            FROM sales_daily
            GROUP BY 1, 2
            ORDER BY 1, 2
        """,
        "viz_type": "line",
        "viz_settings": {"x": "oy", "y": ["tushum"], "series": "yil", "format": SOM},
    },
    {
        "key": "line_avg_check",
        "name": "O'rtacha chek (oylik)",
        "sql": """
            SELECT date_trunc('month', paid_at)::date AS oy, round(avg(amount)) AS ortacha_chek
            FROM payments
            WHERE NOT is_refund
            GROUP BY 1
            ORDER BY 1
        """,
        "viz_type": "line",
        "viz_settings": {"x": "oy", "y": ["ortacha_chek"], "format": SOM},
    },
    {
        "key": "line_return_rate",
        "name": "Qaytarish va bekor qilish ulushi, % (oylik)",
        "sql": """
            SELECT date_trunc('month', ordered_at)::date AS oy,
                   round(100.0 * count(*) FILTER (WHERE status = 'Qaytarildi') / count(*), 1) AS qaytarildi_foiz,
                   round(100.0 * count(*) FILTER (WHERE status = 'Bekor qilindi') / count(*), 1) AS bekor_foiz
            FROM orders
            GROUP BY 1
            ORDER BY 1
        """,
        "viz_type": "line",
        "viz_settings": {"x": "oy", "y": ["qaytarildi_foiz", "bekor_foiz"], "format": {"suffix": "%"}},
    },
    {
        "key": "line_new_customers",
        "name": "Yangi mijozlar (oylik)",
        "table": "public.customers",
        "spec": {
            "aggregations": [{"func": "count"}],
            "group_by": [{"column": "registered_at", "step": "month"}],
            "order_by": [{"by": "registered_at"}],
        },
        "viz_type": "line",
        "viz_settings": {"x": "registered_at", "y": ["count"]},
    },
    # ---- Bar: kategoriyalarni solishtirish
    {
        "key": "bar_region_revenue",
        "name": "Hududlar bo'yicha tushum",
        "table": "public.sales_daily",
        "spec": {
            "aggregations": [{"func": "sum", "column": "revenue"}],
            "group_by": [{"column": "region"}],
            "order_by": [{"by": "sum_revenue", "direction": "desc"}],
        },
        "viz_type": "bar",
        "viz_settings": {"x": "region", "y": ["sum_revenue"], "format": SOM},
    },
    {
        "key": "bar_branch_orders",
        "name": "Top 10 filial (buyurtmalar soni)",
        "table": "public.sales_daily",
        "spec": {
            "aggregations": [{"func": "sum", "column": "orders"}],
            "group_by": [{"column": "branch"}],
            "order_by": [{"by": "sum_orders", "direction": "desc"}],
            "limit": 10,
        },
        "viz_type": "bar",
        "viz_settings": {"x": "branch", "y": ["sum_orders"], "horizontal": True},
    },
    {
        "key": "bar_category_profit",
        "name": "Kategoriyalar bo'yicha tushum va foyda",
        "table": "public.product_sales",
        "spec": {
            "aggregations": [{"func": "sum", "column": "revenue"}, {"func": "sum", "column": "gross_profit"}],
            "group_by": [{"column": "category"}],
            "order_by": [{"by": "sum_revenue", "direction": "desc"}],
        },
        "viz_type": "bar",
        "viz_settings": {"x": "category", "y": ["sum_revenue", "sum_gross_profit"], "format": SOM},
    },
    {
        "key": "bar_top_products",
        "name": "Top 10 mahsulot (tushum)",
        "table": "public.product_sales",
        "spec": {
            "aggregations": [{"func": "sum", "column": "revenue"}],
            "group_by": [{"column": "product"}],
            "order_by": [{"by": "sum_revenue", "direction": "desc"}],
            "limit": 10,
        },
        "viz_type": "bar",
        "viz_settings": {"x": "product", "y": ["sum_revenue"], "horizontal": True, "format": SOM},
    },
    {
        "key": "bar_channels",
        "name": "Savdo kanallari (buyurtmalar)",
        "table": "public.orders",
        "spec": {
            "aggregations": [{"func": "count"}],
            "group_by": [{"column": "channel"}],
            "order_by": [{"by": "count", "direction": "desc"}],
        },
        "viz_type": "bar",
        "viz_settings": {"x": "channel", "y": ["count"]},
    },
    {
        "key": "bar_weekday",
        "name": "Hafta kunlari bo'yicha savdo",
        "sql": """
            SELECT extract(isodow FROM o.ordered_at)::int AS kun_raqami,
                   (ARRAY['Dushanba', 'Seshanba', 'Chorshanba', 'Payshanba', 'Juma', 'Shanba', 'Yakshanba'])
                       [extract(isodow FROM o.ordered_at)::int] AS hafta_kuni,
                   count(*) AS buyurtmalar
            FROM orders o
            WHERE o.status <> 'Bekor qilindi'
            GROUP BY 1, 2
            ORDER BY 1
        """,
        "viz_type": "bar",
        "viz_settings": {"x": "hafta_kuni", "y": ["buyurtmalar"], "hidden": ["kun_raqami"]},
    },
    {
        "key": "bar_salary",
        "name": "Lavozimlar bo'yicha o'rtacha maosh",
        "description": "Faqat ishlayotgan xodimlar.",
        "table": "hr.employees",
        "spec": {
            "aggregations": [{"func": "avg", "column": "salary"}, {"func": "count"}],
            "filters": [{"column": "fired_date", "op": "is_null"}],
            "group_by": [{"column": "position"}],
            "order_by": [{"by": "avg_salary", "direction": "desc"}],
        },
        "viz_type": "bar",
        "viz_settings": {"x": "position", "y": ["avg_salary"], "horizontal": True, "format": SOM},
    },
    {
        "key": "bar_age_groups",
        "name": "Mijozlar yosh guruhlari",
        "sql": """
            SELECT CASE WHEN age < 25 THEN '1. 25 gacha'
                        WHEN age < 35 THEN '2. 25-34'
                        WHEN age < 45 THEN '3. 35-44'
                        WHEN age < 55 THEN '4. 45-54'
                        ELSE '5. 55+' END AS yosh,
                   count(*) AS mijozlar
            FROM (SELECT extract(year FROM age(current_date, birth_date)) AS age
                  FROM customers WHERE birth_date IS NOT NULL) c
            GROUP BY 1
            ORDER BY 1
        """,
        "viz_type": "bar",
        "viz_settings": {"x": "yosh", "y": ["mijozlar"]},
    },
    {
        "key": "bar_marketing",
        "name": "Marketing: bitta sotuv narxi (kanal bo'yicha)",
        "sql": """
            SELECT channel AS kanal,
                   sum(budget) AS byudjet,
                   sum(sales) AS sotuvlar,
                   round(sum(budget) / nullif(sum(sales), 0)) AS bitta_sotuv_narxi
            FROM marketing.campaigns
            GROUP BY 1
            ORDER BY 4
        """,
        "viz_type": "bar",
        "viz_settings": {"x": "kanal", "y": ["bitta_sotuv_narxi"], "format": SOM},
    },
    # ---- Stacked bar: qismlar yig'indisi
    {
        "key": "stacked_region_channel",
        "name": "Hududlar bo'yicha tushum (kanallar kesimida)",
        "sql": """
            SELECT r.name AS hudud, o.channel AS kanal, sum(i.quantity * i.unit_price) AS tushum
            FROM orders o
            JOIN order_items i ON i.order_id = o.id
            JOIN branches b ON b.id = o.branch_id
            JOIN regions r ON r.id = b.region_id
            WHERE o.status = 'Yetkazildi'
            GROUP BY 1, 2
            ORDER BY 1, 2
        """,
        "viz_type": "stacked_bar",
        "viz_settings": {"x": "hudud", "y": ["tushum"], "series": "kanal", "format": SOM},
    },
    {
        "key": "stacked_status_month",
        "name": "Oylik buyurtmalar (statuslar bo'yicha)",
        "table": "public.orders",
        "spec": {
            "aggregations": [{"func": "count"}],
            "group_by": [{"column": "ordered_at", "step": "month"}, {"column": "status"}],
            "order_by": [{"by": "ordered_at"}],
        },
        "viz_type": "stacked_bar",
        "viz_settings": {"x": "ordered_at", "y": ["count"], "series": "status"},
    },
    # ---- Pie: butunning qismlari (7 tagacha bo'lak)
    {
        "key": "pie_status",
        "name": "Buyurtma statuslari",
        "table": "public.orders",
        "spec": {"aggregations": [{"func": "count"}], "group_by": [{"column": "status"}]},
        "viz_type": "pie",
        "viz_settings": {"x": "status", "y": ["count"], "donut": True},
    },
    {
        "key": "pie_payment",
        "name": "To'lov turlari",
        "table": "public.orders",
        "spec": {"aggregations": [{"func": "count"}], "group_by": [{"column": "payment_method"}]},
        "viz_type": "pie",
        "viz_settings": {"x": "payment_method", "y": ["count"]},
    },
    {
        "key": "pie_segment",
        "name": "Mijoz segmentlari",
        "table": "public.customers",
        "spec": {"aggregations": [{"func": "count"}], "group_by": [{"column": "segment"}]},
        "viz_type": "pie",
        "viz_settings": {"x": "segment", "y": ["count"], "donut": True},
    },
    {
        "key": "pie_material",
        "name": "Material bo'yicha tushum ulushi",
        "table": "public.product_sales",
        "spec": {"aggregations": [{"func": "sum", "column": "revenue"}], "group_by": [{"column": "material"}]},
        "viz_type": "pie",
        "viz_settings": {"x": "material", "y": ["sum_revenue"], "format": SOM},
    },
    # ---- Pivot va jadvallar
    {
        "key": "pivot_region_category",
        "name": "Hudud x kategoriya tushumi (pivot)",
        "sql": """
            SELECT r.name AS hudud, c.name AS kategoriya, sum(i.quantity * i.unit_price) AS tushum
            FROM orders o
            JOIN order_items i ON i.order_id = o.id
            JOIN products p ON p.id = i.product_id
            JOIN categories c ON c.id = p.category_id
            JOIN branches b ON b.id = o.branch_id
            JOIN regions r ON r.id = b.region_id
            WHERE o.status = 'Yetkazildi'
            GROUP BY 1, 2
        """,
        "viz_type": "pivot",
        "viz_settings": {"pivot": {"rows": "hudud", "columns": "kategoriya", "values": "tushum"}, "format": SOM},
    },
    {
        "key": "table_low_stock",
        "name": "Tugayotgan tovarlar (qoldiq 3 tadan kam)",
        "sql": """
            SELECT b.name AS filial, p.sku, p.name AS mahsulot, s.quantity AS qoldiq, s.updated_at AS yangilangan
            FROM stock s
            JOIN branches b ON b.id = s.branch_id
            JOIN products p ON p.id = s.product_id
            WHERE s.quantity < 3 AND p.is_active
            ORDER BY s.quantity, b.name
        """,
        "viz_type": "table",
        "viz_settings": {"conditional": [{"column": "qoldiq", "op": "eq", "value": 0, "color": "red"}]},
    },
    {
        "key": "table_campaigns",
        "name": "Marketing kampaniyalari",
        "table": "marketing.campaigns",
        "spec": {
            "columns": ["name", "channel", "started_on", "ended_on", "budget", "leads", "sales"],
            "order_by": [{"by": "started_on", "direction": "desc"}],
        },
        "viz_type": "table",
        "viz_settings": {"format": {"budget": SOM}},
    },
    {
        "key": "table_vip",
        "name": "Eng ko'p xarid qilgan 20 mijoz",
        "sql": """
            SELECT c.full_name AS mijoz, c.segment, r.name AS hudud,
                   count(DISTINCT o.id) AS buyurtmalar, sum(p.amount) AS jami_tolov
            FROM customers c
            JOIN regions r ON r.id = c.region_id
            JOIN orders o ON o.customer_id = c.id
            JOIN payments p ON p.order_id = o.id
            GROUP BY 1, 2, 3
            ORDER BY 5 DESC
            LIMIT 20
        """,
        "viz_type": "table",
        "viz_settings": {"format": {"jami_tolov": SOM}},
    },
]

# ---------------------------------------------------------------- Dashboardlar
# Kartalar: (savol kaliti, x, y, w, h). Matn karta: ("# Sarlavha", x, y, w, h).
# Global filtrlar sales_daily ustidagi builder savollarga ulanadi (day, region).

SALES_FILTERS = [
    {"id": "sana", "name": "Sana", "type": "date", "default": {"op": "last_months", "value": 12}},
    {"id": "hudud", "name": "Hudud", "type": "category"},
]
SALES_MAPPING = {"sana": "day", "hudud": "region"}

DASHBOARDS: list[dict[str, Any]] = [
    {
        "name": "Savdo paneli",
        "description": "Asosiy ko'rsatkichlar. Sana va hudud filtrlari sales_daily asosidagi kartalarga ta'sir qiladi.",
        "filters": SALES_FILTERS,
        "refresh_interval": 15,
        "cards": [
            (
                "## Savdo paneli\nTushum chegirma hisobga olingan, bekor qilingan va qaytarilgan buyurtmalarsiz.",
                0,
                0,
                12,
                2,
            ),
            ("kpi_revenue_year", 0, 2, 3, 3),
            ("kpi_orders", 3, 2, 3, 3),
            ("kpi_avg_check", 6, 2, 3, 3),
            ("kpi_customers", 9, 2, 3, 3),
            ("line_revenue_month", 0, 5, 8, 8),
            ("bar_region_revenue", 8, 5, 4, 8),
            ("area_orders_daily", 0, 13, 6, 7),
            ("bar_branch_orders", 6, 13, 6, 7),
            ("stacked_region_channel", 0, 20, 12, 8),
        ],
    },
    {
        "name": "Mahsulotlar va mijozlar",
        "filters": [],
        "refresh_interval": 0,
        "cards": [
            ("bar_category_profit", 0, 0, 8, 8),
            ("pie_material", 8, 0, 4, 8),
            ("bar_top_products", 0, 8, 6, 8),
            ("pie_segment", 6, 8, 3, 8),
            ("pie_payment", 9, 8, 3, 8),
            ("line_new_customers", 0, 16, 6, 7),
            ("bar_age_groups", 6, 16, 6, 7),
            ("pivot_region_category", 0, 23, 12, 9),
            ("table_vip", 0, 32, 6, 9),
            ("table_low_stock", 6, 32, 6, 9),
        ],
    },
    {
        "name": "Trendlar va operatsiyalar",
        "filters": [],
        "refresh_interval": 0,
        "cards": [
            ("line_revenue_profit", 0, 0, 12, 8),
            ("line_year_over_year", 0, 8, 6, 8),
            ("line_avg_check", 6, 8, 6, 8),
            ("stacked_status_month", 0, 16, 8, 8),
            ("pie_status", 8, 16, 4, 8),
            ("line_return_rate", 0, 24, 6, 7),
            ("bar_weekday", 6, 24, 6, 7),
            ("bar_channels", 0, 31, 4, 7),
            ("bar_salary", 4, 31, 4, 7),
            ("bar_marketing", 8, 31, 4, 7),
            ("table_campaigns", 0, 38, 12, 8),
        ],
    },
]


# ---------------------------------------------------------------- Ishga tushirish


def frontend_settings(viz_type: str, short: dict[str, Any]) -> dict[str, Any]:
    """Qisqa yozuvni frontend formatiga o'giradi (smaug-front: version 1, variant, mapping, format, table)."""
    variant = {
        "bar": "horizontal" if short.get("horizontal") else "vertical",
        "pie": "donut" if short.get("donut") else "pie",
    }
    mapping: dict[str, Any] = {"measures": [{"name": n} for n in short.get("y", [])]}
    if "x" in short:
        mapping["x"] = {"name": short["x"]}
    if "series" in short:
        mapping["series"] = {"name": short["series"]}
    if "pivot" in short:
        pivot = short["pivot"]
        mapping = {
            "x": {"name": pivot["rows"]},
            "pivotColumn": {"name": pivot["columns"]},
            "measures": [{"name": pivot["values"]}],
        }
    fmt = short.get("format", {})
    is_money = fmt.get("suffix") == SOM["suffix"] or any(v == SOM for v in fmt.values())
    format_ = {
        "decimals": 1 if fmt.get("suffix") == "%" else 0,
        "compact": bool(fmt.get("compact")),
        "suffix": SOM["suffix"] if is_money else fmt.get("suffix", ""),
    }
    table = [{"field": {"name": n}, "hidden": True} for n in short.get("hidden", [])]
    for rule in short.get("conditional", []):
        table.append({"field": {"name": rule["column"]}, "rule": {"operator": "lte", "value": rule["value"]}})
    return {
        "version": 1,
        "variant": variant.get(viz_type, viz_type),
        "mapping": mapping,
        "display": {
            "legend": len(mapping["measures"]) > 1 or "series" in mapping,
            "legendPosition": "bottom",
            "percentages": viz_type == "pie",
        },
        "format": format_,
        "table": table,
    }


def ok(resp: Any, what: str) -> Any:
    if resp.status_code >= 400:
        sys.exit(f"XATO ({what}): {resp.status_code} {resp.text}")
    return resp.json() if resp.content else None


def admin_user() -> User:
    with database.SessionLocal() as db:
        query = select(User).where(User.role == Role.ADMIN, User.is_active.is_(True)).order_by(User.created_at)
        email = os.environ.get("SEED_ADMIN_EMAIL")
        if email:
            query = query.where(User.email == email.lower())
        user = db.scalar(query.limit(1))
    if user is None:
        sys.exit("Faol Admin topilmadi: avval /setup orqali Admin yarating")
    return user


def ensure_source(c: TestClient) -> str:
    for ds in ok(c.get(f"{API}/data-sources"), "manbalar"):
        if ds["name"] == SOURCE_NAME:
            print(f"Manba bor: {SOURCE_NAME}")
            return str(ds["id"])
    body = {
        "name": SOURCE_NAME,
        "engine": "postgres",
        "host": os.environ.get("DEMO_HOST", "demo-db"),
        "port": int(os.environ.get("DEMO_PORT", "5432")),
        "database": "demo",
        "username": "postgres",
        "password": "1",
    }
    ds = ok(c.post(f"{API}/data-sources", json=body), "manba yaratish")
    print(f"Manba yaratildi: {SOURCE_NAME}")
    return str(ds["id"])


def wait_synced(c: TestClient, ds_id: str) -> dict[str, dict[str, Any]]:
    """Sxema sinxronlanguncha kutadi va {"sxema.jadval": jadval} qaytaradi."""
    for _ in range(120):
        tree = ok(c.get(f"{API}/data-sources/{ds_id}/schema"), "sxema")
        if tree["sync_status"] == "failed":
            sys.exit("Sxema sinxronlashda xato: demo-db ishlayaptimi?")
        tables = {f"{s['name']}.{t['name']}": t for s in tree["schemas"] for t in s["tables"]}
        if tree["sync_status"] == "ok" and "public.sales_daily" in tables:
            return tables
        time.sleep(2)
    sys.exit("Sxema 4 daqiqada sinxronlanmadi")


def ensure_collection(c: TestClient) -> tuple[str, dict[str, Any]]:
    for col in ok(c.get(f"{API}/collections"), "kolleksiyalar"):
        if col["name"] == COLLECTION_NAME and col["parent_id"] is None and not col["is_personal"]:
            return str(col["id"]), ok(c.get(f"{API}/collections/{col['id']}"), "kolleksiya")
    col = ok(c.post(f"{API}/collections", json={"name": COLLECTION_NAME}), "kolleksiya yaratish")
    print(f"Kolleksiya yaratildi: {COLLECTION_NAME}")
    return str(col["id"]), {"questions": [], "dashboards": []}


def main() -> None:
    user = admin_user()
    token = create_token(user.id, "access", user.token_version)
    c = TestClient(app, base_url="http://localhost", client=("127.0.0.1", 50000))
    c.headers["Authorization"] = f"Bearer {token}"
    print(f"Admin: {user.email}")

    ds_id = ensure_source(c)
    tables = wait_synced(c, ds_id)
    col_id, items = ensure_collection(c)
    existing = {q["name"]: str(q["id"]) for q in items["questions"]}

    ids: dict[str, str] = {}
    updated = 0
    for q in Q:
        settings = frontend_settings(q["viz_type"], q["viz_settings"])
        if q["name"] in existing:
            # Mavjud savol: faqat grafik sozlamasi yangilanadi (eski formatdagilar tuzaladi)
            ids[q["key"]] = existing[q["name"]]
            body_patch = {"viz_type": q["viz_type"], "viz_settings": settings}
            ok(c.patch(f"{API}/questions/{ids[q['key']]}", json=body_patch), q["name"])
            updated += 1
            continue
        body: dict[str, Any] = {
            "name": q["name"],
            "description": q.get("description"),
            "data_source_id": ds_id,
            "collection_id": col_id,
            "viz_type": q["viz_type"],
            "viz_settings": settings,
        }
        if "sql" in q:
            body |= {"mode": "sql", "sql": " ".join(q["sql"].split())}
        else:
            body |= {"mode": "builder", "query_spec": {"source": {"table_id": tables[q["table"]]["id"]}, **q["spec"]}}
        created = ok(c.post(f"{API}/questions", json=body), q["name"])
        ids[q["key"]] = str(created["id"])
        # Bir marta bajariladi: natija ustunlari saqlanadi (SQL savolga dashboard filtri ulash uchun kerak)
        result = ok(c.post(f"{API}/questions/{created['id']}/results", json={}), q["name"])
        print(f"  + {q['viz_type']:<12} {q['name']}  ({result['row_count']} qator)")

    have = {d["name"] for d in items["dashboards"]}
    for d in DASHBOARDS:
        if d["name"] in have:
            print(f"Dashboard bor: {d['name']}")
            continue
        cards = []
        for key, x, y, w, h in d["cards"]:
            layout = {"x": x, "y": y, "w": w, "h": h}
            if key in ids:
                mapping = SALES_MAPPING if d["filters"] and Q_BY_KEY[key].get("table") == "public.sales_daily" else {}
                cards.append(
                    {"card_type": "viz", "question_id": ids[key], "layout": layout, "filter_mappings": mapping}
                )
            else:
                cards.append({"card_type": "text", "text": key, "layout": layout})
        body = {
            "name": d["name"],
            "description": d.get("description"),
            "collection_id": col_id,
            "filters": d["filters"],
            "refresh_interval": d["refresh_interval"],
            "cards": cards,
        }
        dash = ok(c.post(f"{API}/dashboards", json=body), d["name"])
        for card in dash["cards"]:
            if card["card_type"] == "viz":
                ok(c.post(f"{API}/dashboards/{dash['id']}/cards/{card['id']}/results", json={}), d["name"])
        print(f"Dashboard yaratildi: {d['name']} ({len(cards)} karta)")

    if updated:
        print(f"Grafik sozlamasi yangilandi: {updated} ta savol")
    print(f"\nTayyor: {len(Q)} savol, {len(DASHBOARDS)} dashboard. Kolleksiya: {COLLECTION_NAME}")


Q_BY_KEY = {q["key"]: q for q in Q}

if __name__ == "__main__":
    main()
