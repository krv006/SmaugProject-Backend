# 09 · Metadata bazasi modeli

[← Oldingi: Arxitektura](08-architecture.md) · [Mundarija](README.md) · [Keyingi: API endpointlar →](10-api-endpoints.md)

---

Ilovaning o'z ma'lumotlari **PostgreSQL**'da saqlanadi, migratsiyalar **Alembic** bilan boshqariladi.

- Har bir jadvalda `id` (UUID), `created_at`, `updated_at` bor.
- Kelajakdagi multi-tenant uchun asosiy jadvallarda `org_id` birinchi kundanoq turadi.

## Jadvallar

| Jadval | Asosiy maydonlar | Vazifasi |
|---|---|---|
| `organizations` | name, settings (JSONB) | Tashkilot. MVP'da bitta yozuv |
| `users` | org_id, email, password_hash, full_name, role (admin/analyst/viewer), locale, is_active, last_login_at | Foydalanuvchilar |
| `groups`, `group_members` | name; group_id, user_id | Ruxsat guruhlari |
| `data_sources` | org_id, name, engine (postgres/mysql/mssql/files), host, port, database, username, secret_encrypted, options (JSONB: ssl, ssh, timeout, max_rows, schemas), sync_status, last_synced_at | Ulanishlar |
| `datasource_permissions` | data_source_id, group_id, level (none/query_builder/sql) | Manba ruxsatlari |
| `db_tables` | data_source_id, schema, name, type (table/view), row_estimate, is_active | Sinxronlangan jadvallar |
| `db_columns` | table_id, name, db_type, semantic_type, is_pk, fk_column_id, position, stats (JSONB), cached_values (JSONB) | Ustunlar va statistika |
| `uploaded_files` | data_source_id, table_id, original_name, storage_path, size_bytes, file_type, sheet, import_options (JSONB), status, row_count, warnings (JSONB), uploaded_by | Yuklangan fayllar |
| `collections`, `collection_permissions` | name, parent_id, owner_id; collection_id, group_id, level (view/edit) | Papkalar va ruxsatlar |
| `questions` | collection_id, name, description, data_source_id, mode (builder/sql), query_spec (JSONB), sql_text, viz_type, viz_settings (JSONB), cache_ttl, created_by | Saqlangan so'rov + vizualizatsiya |
| `dashboards` | collection_id, name, description, filters (JSONB), refresh_interval, created_by | Dashboardlar |
| `dashboard_cards` | dashboard_id, question_id (null bo'lishi mumkin), card_type (viz/text), text, layout (JSONB: x, y, w, h), filter_mappings (JSONB) | Dashboard kartalari |
| `query_executions` | user_id, data_source_id, question_id, sql_hash, status, duration_ms, row_count, error, started_at | So'rovlar logi |
| `jobs` | type (sync/scan/import), target_id, status, progress, error, started_at, finished_at | Background vazifalar holati |
| `audit_log` | user_id, action, entity_type, entity_id, details (JSONB), ip | Muhim harakatlar logi |

## Bog'lanishlar (ER diagramma)

```mermaid
erDiagram
    organizations ||--o{ users : has
    organizations ||--o{ data_sources : has
    groups ||--o{ group_members : has
    users ||--o{ group_members : in
    data_sources ||--o{ datasource_permissions : grants
    groups ||--o{ datasource_permissions : gets
    data_sources ||--o{ db_tables : syncs
    db_tables ||--o{ db_columns : has
    data_sources ||--o{ uploaded_files : stores
    collections ||--o{ collection_permissions : grants
    groups ||--o{ collection_permissions : gets
    collections ||--o{ questions : contains
    collections ||--o{ dashboards : contains
    dashboards ||--o{ dashboard_cards : has
    questions ||--o{ dashboard_cards : shown_in
    questions ||--o{ query_executions : logs
    users ||--o{ audit_log : writes
```

## Indekslar

| Jadval | Indeks |
|---|---|
| `questions` | `collection_id` |
| `dashboard_cards` | `dashboard_id` |
| `db_columns` | `table_id` |
| `query_executions` | `started_at` |
| `audit_log` | `created_at` |

---

[← Oldingi: Arxitektura](08-architecture.md) · [Mundarija](README.md) · [Keyingi: API endpointlar →](10-api-endpoints.md)
