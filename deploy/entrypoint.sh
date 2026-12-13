#!/bin/sh
set -e

# Migratsiyalarni faqat api bajaradi (TZ: ishga tushishda avtomatik).
# worker va scheduler RUN_MIGRATIONS=0 bilan ishga tushadi, aks holda bir vaqtda bir nechta
# konteyner migratsiya qilishga urinadi.
if [ "${RUN_MIGRATIONS:-1}" = "1" ]; then
    alembic upgrade head
fi

exec "$@"
