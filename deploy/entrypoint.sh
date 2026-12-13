#!/bin/sh
set -e

# Ishga tushishda migratsiyalar avtomatik bajariladi (TZ: Joylashtirish)
alembic upgrade head

exec "$@"
