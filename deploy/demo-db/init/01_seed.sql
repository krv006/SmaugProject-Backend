-- Namunaviy "mebel do'koni" bazasi: BI'ni sinash uchun.
-- Ma'lumotlar tasodifiy, lekin har safar bir xil (setseed).
-- Sxemalar: public (savdo), hr (xodimlar), marketing (kampaniyalar).

SELECT setseed(0.42);

-- ------------------------------------------------------------ Ma'lumotnomalar

CREATE TABLE regions (
    id          serial PRIMARY KEY,
    name        text NOT NULL UNIQUE,
    population  integer NOT NULL
);

INSERT INTO regions (name, population) VALUES
    ('Toshkent shahri', 3040000), ('Toshkent viloyati', 3000000), ('Samarqand', 4100000),
    ('Farg''ona', 3900000), ('Andijon', 3300000), ('Namangan', 3000000),
    ('Buxoro', 1990000), ('Qashqadaryo', 3500000), ('Surxondaryo', 2800000),
    ('Xorazm', 1950000), ('Navoiy', 1050000), ('Jizzax', 1450000),
    ('Sirdaryo', 900000), ('Qoraqalpog''iston', 1990000);

CREATE TABLE branches (
    id          serial PRIMARY KEY,
    name        text NOT NULL,
    region_id   integer NOT NULL REFERENCES regions(id),
    opened_at   date NOT NULL,
    area_m2     numeric(8, 1) NOT NULL,
    is_active   boolean NOT NULL DEFAULT true
);

INSERT INTO branches (name, region_id, opened_at, area_m2, is_active)
SELECT
    r.name || ' filiali' || CASE WHEN n = 2 THEN ' 2' ELSE '' END,
    r.id,
    date '2018-01-01' + (random() * 2200)::int,
    round((200 + random() * 1300)::numeric, 1),
    random() > 0.08
FROM regions r
CROSS JOIN generate_series(1, 2) n
WHERE n = 1 OR r.population > 3000000;

CREATE TABLE categories (
    id      serial PRIMARY KEY,
    name    text NOT NULL UNIQUE
);

INSERT INTO categories (name) VALUES
    ('Divanlar'), ('Kreslolar'), ('Stollar'), ('Stullar'), ('Shkaflar'),
    ('Karavotlar'), ('Oshxona mebeli'), ('Ofis mebeli'), ('Bolalar mebeli'), ('Aksessuarlar');

CREATE TABLE products (
    id           serial PRIMARY KEY,
    sku          text NOT NULL UNIQUE,
    name         text NOT NULL,
    category_id  integer NOT NULL REFERENCES categories(id),
    material     text NOT NULL,
    color        text NOT NULL,
    price        numeric(14, 2) NOT NULL,
    cost         numeric(14, 2) NOT NULL,
    weight_kg    numeric(6, 2),
    is_active    boolean NOT NULL DEFAULT true,
    created_at   timestamptz NOT NULL
);

INSERT INTO products (sku, name, category_id, material, color, price, cost, weight_kg, is_active, created_at)
SELECT
    'SM-' || lpad(g::text, 5, '0'),
    c.name || ' "' || (ARRAY['Lux', 'Comfort', 'Classic', 'Modern', 'Nova', 'Prestige', 'Smart', 'Royal',
                             'Eko', 'Mini', 'Grand', 'Loft'])[1 + (g % 12)] || ' ' || (100 + g) || '"',
    c.id,
    (ARRAY['Yog''och', 'LDSP', 'MDF', 'Metall', 'Teri', 'Mato', 'Shisha'])[1 + floor(random() * 7)::int],
    (ARRAY['Oq', 'Qora', 'Jigarrang', 'Kulrang', 'Bej', 'Yong''oq', 'Yashil', 'Ko''k'])[1 + floor(random() * 8)::int],
    p.price,
    round(p.price * (0.45 + random() * 0.25)::numeric, -3),
    CASE WHEN random() < 0.1 THEN NULL ELSE round((2 + random() * 120)::numeric, 2) END,
    random() > 0.07,
    timestamptz '2022-01-01' + random() * interval '1400 days'
FROM generate_series(1, 150) g
JOIN categories c ON c.id = 1 + (g % 10)
CROSS JOIN LATERAL (
    SELECT round((CASE c.name
        WHEN 'Divanlar' THEN 4000000 + random() * 18000000
        WHEN 'Karavotlar' THEN 3000000 + random() * 12000000
        WHEN 'Shkaflar' THEN 2500000 + random() * 14000000
        WHEN 'Oshxona mebeli' THEN 6000000 + random() * 30000000
        WHEN 'Aksessuarlar' THEN 80000 + random() * 900000
        WHEN 'Stullar' THEN 300000 + random() * 2200000
        ELSE 800000 + random() * 7000000 END)::numeric, -3) AS price
) p;

-- ------------------------------------------------------------ Mijozlar

CREATE TABLE customers (
    id          serial PRIMARY KEY,
    full_name   text NOT NULL,
    gender      char(1) NOT NULL,
    birth_date  date,
    phone       text NOT NULL,
    email       text,
    region_id   integer NOT NULL REFERENCES regions(id),
    segment     text NOT NULL,
    registered_at timestamptz NOT NULL
);

INSERT INTO customers (full_name, gender, birth_date, phone, email, region_id, segment, registered_at)
SELECT
    CASE WHEN gender = 'M'
        THEN (ARRAY['Aziz', 'Bekzod', 'Jasur', 'Sardor', 'Otabek', 'Sherzod', 'Rustam', 'Ulug''bek', 'Doston',
                    'Javohir', 'Akmal', 'Farrux', 'Islom', 'Shoxrux', 'Bobur'])[1 + floor(random() * 15)::int]
             || ' ' || last || 'ov'
        ELSE (ARRAY['Madina', 'Dilnoza', 'Gulnora', 'Nilufar', 'Shahnoza', 'Malika', 'Zarina', 'Feruza',
                    'Sevara', 'Nodira', 'Kamola', 'Mohira', 'Durdona', 'Laylo', 'Aziza'])[1 + floor(random() * 15)::int]
             || ' ' || last || 'ova'
    END,
    gender,
    CASE WHEN random() < 0.12 THEN NULL ELSE date '1960-01-01' + (random() * 16000)::int END,
    '+998 ' || (ARRAY['90', '91', '93', '94', '95', '97', '98', '99', '33', '88'])[1 + floor(random() * 10)::int]
        || ' ' || lpad((floor(random() * 1000))::text, 3, '0')
        || '-' || lpad((floor(random() * 100))::text, 2, '0')
        || '-' || lpad((floor(random() * 100))::text, 2, '0'),
    CASE WHEN random() < 0.4 THEN NULL ELSE 'client' || g || '@example.uz' END,
    -- Toshkent va yirik viloyatlarda mijoz ko'proq
    (ARRAY[1, 1, 1, 1, 2, 2, 3, 3, 4, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14])[1 + floor(random() * 20)::int],
    (ARRAY['Oddiy', 'Oddiy', 'Oddiy', 'Doimiy', 'Doimiy', 'VIP', 'Korporativ'])[1 + floor(random() * 7)::int],
    timestamptz '2023-01-01' + random() * interval '1440 days'
FROM generate_series(1, 3000) g
CROSS JOIN LATERAL (
    SELECT CASE WHEN random() < 0.55 THEN 'M' ELSE 'F' END AS gender,
           (ARRAY['Karim', 'Rahim', 'Tursun', 'Yusup', 'Aliyev', 'Nazar', 'Sobir', 'Ergash', 'Hamid', 'Qodir',
                  'Mirzo', 'Toshpulat', 'Abdulla', 'Ismoil', 'Saidmurod'])[1 + floor(random() * 15)::int] AS last
    WHERE g > 0
) x;

UPDATE customers SET full_name = replace(replace(full_name, 'Aliyevov', 'Aliyev'), 'Aliyevova', 'Aliyeva');

-- ------------------------------------------------------------ Xodimlar (hr sxemasi)

CREATE SCHEMA hr;

CREATE TABLE hr.employees (
    id          serial PRIMARY KEY,
    full_name   text NOT NULL,
    position    text NOT NULL,
    branch_id   integer REFERENCES branches(id),
    salary      numeric(12, 2) NOT NULL,
    hire_date   date NOT NULL,
    fired_date  date,
    is_manager  boolean NOT NULL DEFAULT false
);

INSERT INTO hr.employees (full_name, position, branch_id, salary, hire_date, fired_date, is_manager)
SELECT
    (ARRAY['Anvar', 'Botir', 'Gayrat', 'Hasan', 'Husan', 'Kamron', 'Lochin', 'Mansur', 'Nodir', 'Oybek',
           'Diyora', 'Gulbahor', 'Hilola', 'Iroda', 'Muxlisa', 'Ozoda', 'Rayhona', 'Sitora'])[1 + floor(random() * 18)::int]
        || ' ' || (ARRAY['Rasulov', 'Sodiqov', 'Umarov', 'Valiyev', 'Xolmatov', 'Yo''ldoshev', 'Zokirov',
                         'Murodov'])[1 + floor(random() * 8)::int],
    pos,
    CASE WHEN pos IN ('Direktor', 'Buxgalter', 'Marketolog') THEN NULL
         ELSE (SELECT id FROM branches ORDER BY random() + g * 0 LIMIT 1) END,
    round((CASE pos WHEN 'Direktor' THEN 25000000 WHEN 'Filial menejeri' THEN 12000000
                    WHEN 'Buxgalter' THEN 9000000 WHEN 'Marketolog' THEN 8500000
                    WHEN 'Sotuvchi' THEN 4500000 WHEN 'Yig''uvchi usta' THEN 5500000
                    ELSE 4000000 END * (0.85 + random() * 0.4))::numeric, -3),
    hire,
    CASE WHEN random() < 0.15 THEN hire + (60 + random() * 700)::int END,
    pos IN ('Direktor', 'Filial menejeri')
FROM generate_series(1, 180) g
CROSS JOIN LATERAL (
    SELECT CASE WHEN g = 1 THEN 'Direktor'
                WHEN g <= 21 THEN 'Filial menejeri'
                WHEN g <= 25 THEN 'Buxgalter'
                WHEN g <= 28 THEN 'Marketolog'
                ELSE (ARRAY['Sotuvchi', 'Sotuvchi', 'Sotuvchi', 'Yig''uvchi usta', 'Haydovchi',
                            'Omborchi'])[1 + floor(random() * 6)::int] END AS pos,
           date '2018-03-01' + (random() * 3000)::int AS hire
) x;

-- ------------------------------------------------------------ Buyurtmalar

CREATE TABLE orders (
    id              serial PRIMARY KEY,
    order_number    text NOT NULL UNIQUE,
    customer_id     integer NOT NULL REFERENCES customers(id),
    branch_id       integer NOT NULL REFERENCES branches(id),
    seller_id       integer REFERENCES hr.employees(id),
    ordered_at      timestamptz NOT NULL,
    delivered_at    timestamptz,
    status          text NOT NULL,
    channel         text NOT NULL,
    payment_method  text NOT NULL,
    discount_pct    numeric(5, 2) NOT NULL DEFAULT 0,
    delivery_fee    numeric(12, 2) NOT NULL DEFAULT 0,
    comment         text
);

-- 2024-01-01 dan bugungacha, dam olish kunlari va dekabrda savdo ko'proq
INSERT INTO orders (order_number, customer_id, branch_id, seller_id, ordered_at, delivered_at, status, channel,
                    payment_method, discount_pct, delivery_fee, comment)
SELECT
    'ORD-' || to_char(t, 'YYMM') || '-' || lpad(g::text, 6, '0'),
    1 + floor(random() * 3000)::int,
    b.id,
    CASE WHEN ch = 'Do''kon' THEN (SELECT e.id FROM hr.employees e WHERE e.branch_id = b.id
                                   AND e.position = 'Sotuvchi' ORDER BY random() LIMIT 1) END,
    t,
    CASE WHEN st IN ('Yetkazildi', 'Qaytarildi') THEN t + (1 + random() * 14) * interval '1 day' END,
    st,
    ch,
    (ARRAY['Naqd', 'Plastik karta', 'Click', 'Payme', 'Bo''lib to''lash', 'Bank o''tkazmasi'])[1 + floor(random() * 6)::int],
    (ARRAY[0, 0, 0, 0, 5, 10, 15, 20])[1 + floor(random() * 8)::int],
    CASE WHEN random() < 0.6 THEN 0 ELSE (ARRAY[50000, 100000, 150000, 250000])[1 + floor(random() * 4)::int] END,
    CASE WHEN random() < 0.05 THEN (ARRAY['Shoshilinch', 'Qo''ng''iroq qilib keyin olib keling',
                                          '3-qavat, lift yo''q', 'Yig''ib berish kerak'])[1 + floor(random() * 4)::int] END
FROM (
    SELECT g, t,
           (ARRAY['Yetkazildi', 'Yetkazildi', 'Yetkazildi', 'Yetkazildi', 'Yetkazildi', 'Yetkazildi',
                  'Jarayonda', 'Yangi', 'Bekor qilindi', 'Qaytarildi'])[1 + floor(random() * 10)::int] AS st,
           (ARRAY['Do''kon', 'Do''kon', 'Do''kon', 'Sayt', 'Telegram bot', 'Instagram', 'Telefon'])[1 + floor(random() * 7)::int] AS ch,
           (ARRAY[1, 1, 1, 2, 2, 3, 3, 4, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20])[1 + floor(random() * 25)::int] AS bpick
    FROM (
        SELECT g,
               timestamptz '2024-01-01 09:00' + random() * (timestamptz '2026-12-13 21:00' - timestamptz '2024-01-01 09:00') AS t
        FROM generate_series(1, 25000) g
    ) s
    -- mavsumiylik: dekabr va dam olish kunlarida ko'proq
    WHERE random() < CASE WHEN extract(month FROM t) IN (12, 3) THEN 1.0
                          WHEN extract(isodow FROM t) IN (6, 7) THEN 0.95
                          WHEN extract(month FROM t) IN (6, 7) THEN 0.6 ELSE 0.8 END
) o
JOIN branches b ON b.id = 1 + ((o.bpick - 1) % (SELECT count(*) FROM branches));

-- Statuslar vaqtga mos: eng yangi buyurtmalar hali yetkazilmagan
UPDATE orders SET status = 'Yangi', delivered_at = NULL WHERE ordered_at > timestamptz '2026-12-11';
UPDATE orders SET status = 'Jarayonda', delivered_at = NULL
WHERE ordered_at BETWEEN timestamptz '2026-12-01' AND timestamptz '2026-12-11' AND status = 'Yetkazildi' AND random() < 0.6;
UPDATE orders SET status = 'Yetkazildi', delivered_at = ordered_at + interval '5 days'
WHERE ordered_at < timestamptz '2026-10-01' AND status IN ('Yangi', 'Jarayonda');

CREATE TABLE order_items (
    id          serial PRIMARY KEY,
    order_id    integer NOT NULL REFERENCES orders(id) ON DELETE CASCADE,
    product_id  integer NOT NULL REFERENCES products(id),
    quantity    integer NOT NULL CHECK (quantity > 0),
    unit_price  numeric(14, 2) NOT NULL
);

INSERT INTO order_items (order_id, product_id, quantity, unit_price)
SELECT o.id, p.id, q, p.price
FROM orders o
CROSS JOIN LATERAL generate_series(1, 1 + floor(random() * 3.5)::int + (o.id * 0)) n
CROSS JOIN LATERAL (
    SELECT id, price FROM products WHERE n > 0 AND o.id > 0 ORDER BY random() LIMIT 1
) p
CROSS JOIN LATERAL (
    SELECT CASE WHEN p.price < 1000000 THEN 1 + floor(random() * 6)::int
                WHEN random() < 0.85 THEN 1 ELSE 2 END AS q
) qq;

CREATE TABLE payments (
    id          serial PRIMARY KEY,
    order_id    integer NOT NULL REFERENCES orders(id),
    paid_at     timestamptz NOT NULL,
    amount      numeric(14, 2) NOT NULL,
    method      text NOT NULL,
    is_refund   boolean NOT NULL DEFAULT false
);

INSERT INTO payments (order_id, paid_at, amount, method, is_refund)
SELECT o.id, o.ordered_at + interval '10 minutes',
       round(s.total * (1 - o.discount_pct / 100) + o.delivery_fee, -2), o.payment_method, false
FROM orders o
JOIN (SELECT order_id, sum(quantity * unit_price) AS total FROM order_items GROUP BY order_id) s ON s.order_id = o.id
WHERE o.status <> 'Bekor qilindi';

INSERT INTO payments (order_id, paid_at, amount, method, is_refund)
SELECT p.order_id, o.delivered_at + interval '3 days', -p.amount, p.method, true
FROM payments p JOIN orders o ON o.id = p.order_id
WHERE o.status = 'Qaytarildi';

-- ------------------------------------------------------------ Ombor

CREATE TABLE stock (
    branch_id   integer NOT NULL REFERENCES branches(id),
    product_id  integer NOT NULL REFERENCES products(id),
    quantity    integer NOT NULL,
    updated_at  timestamptz NOT NULL,
    PRIMARY KEY (branch_id, product_id)
);

INSERT INTO stock (branch_id, product_id, quantity, updated_at)
SELECT b.id, p.id, floor(random() * 40)::int, timestamptz '2026-12-01' + random() * interval '12 days'
FROM branches b CROSS JOIN products p
WHERE random() < 0.6;

-- ------------------------------------------------------------ Marketing

CREATE SCHEMA marketing;

CREATE TABLE marketing.campaigns (
    id          serial PRIMARY KEY,
    name        text NOT NULL,
    channel     text NOT NULL,
    started_on  date NOT NULL,
    ended_on    date,
    budget      numeric(14, 2) NOT NULL,
    leads       integer NOT NULL,
    sales       integer NOT NULL
);

INSERT INTO marketing.campaigns (name, channel, started_on, ended_on, budget, leads, sales)
SELECT
    (ARRAY['Navro''z chegirmasi', 'Yangi yil aksiyasi', 'Qora juma', 'Yozgi sotuv', 'Maktabga tayyorgarlik',
           'To''y mavsumi', 'Ramazon aksiyasi', 'Ofis jihozlash'])[1 + (g % 8)] || ' ' || (2024 + g / 12),
    ch,
    d,
    CASE WHEN d + 30 < date '2026-12-13' THEN d + (14 + random() * 30)::int END,
    b,
    l,
    round(l * (0.05 + random() * 0.2))::int
FROM generate_series(0, 35) g
CROSS JOIN LATERAL (
    SELECT (ARRAY['Instagram', 'Telegram', 'YouTube', 'Billboard', 'TV', 'Google Ads'])[1 + floor(random() * 6)::int] AS ch,
           date '2024-01-10' + (g * 30 + random() * 10)::int AS d,
           round((5000000 + random() * 95000000)::numeric, -5) AS b
) x
CROSS JOIN LATERAL (SELECT round(b / (40000 + random() * 160000))::int AS l) y;

-- ------------------------------------------------------------ View'lar

CREATE VIEW sales_daily AS
SELECT
    o.ordered_at::date                                   AS day,
    r.name                                               AS region,
    b.name                                               AS branch,
    count(DISTINCT o.id)                                 AS orders,
    sum(i.quantity)                                      AS items,
    sum(i.quantity * i.unit_price * (1 - o.discount_pct / 100)) AS revenue
FROM orders o
JOIN order_items i ON i.order_id = o.id
JOIN branches b ON b.id = o.branch_id
JOIN regions r ON r.id = b.region_id
WHERE o.status NOT IN ('Bekor qilindi', 'Qaytarildi')
GROUP BY 1, 2, 3;

CREATE VIEW product_sales AS
SELECT
    p.sku, p.name AS product, c.name AS category, p.material, p.color,
    sum(i.quantity)                                   AS sold_qty,
    sum(i.quantity * i.unit_price)                    AS revenue,
    sum(i.quantity * (i.unit_price - p.cost))         AS gross_profit
FROM order_items i
JOIN orders o ON o.id = i.order_id AND o.status = 'Yetkazildi'
JOIN products p ON p.id = i.product_id
JOIN categories c ON c.id = p.category_id
GROUP BY 1, 2, 3, 4, 5;

COMMENT ON TABLE orders IS 'Buyurtmalar (2024-yildan)';
COMMENT ON TABLE customers IS 'Mijozlar';
COMMENT ON COLUMN orders.discount_pct IS 'Chegirma, foizda';

-- Statistika (BI ustun profili uchun)
ANALYZE;
