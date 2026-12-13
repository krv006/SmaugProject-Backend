#!/usr/bin/env bash
# Zaxira nusxa: metadata bazasi (pg_dump) va storage (yuklangan fayllar, DuckDB jadvallari).
# Kunlik cron uchun (install.sh o'rnatadi: /etc/cron.d/smaug-backup) yoki qo'lda: make backup.
#
#   deploy/backup.sh [--dir PAPKA] [--keep-days N]
#
# Standart: <loyiha>/backups, 14 kundan eski zaxiralar o'chiriladi (0: o'chirilmaydi).
# Tiklash (deploy/README.md, "Zaxiradan tiklash"):
#   gunzip -c db_X.sql.gz | docker compose ... exec -T postgres sh -c 'psql -U "$POSTGRES_USER" "$POSTGRES_DB"'

set -euo pipefail

DEPLOY_DIR="$(cd "$(dirname "$0")" && pwd)"
ROOT_DIR="$(dirname "$DEPLOY_DIR")"
BACKUP_DIR="$ROOT_DIR/backups"
KEEP_DAYS=14

while [ $# -gt 0 ]; do
    case "$1" in
        --dir) BACKUP_DIR="$2"; shift 2 ;;
        --keep-days) KEEP_DAYS="$2"; shift 2 ;;
        -h|--help) sed -n '2,10p' "$0"; exit 0 ;;
        *) echo "Noma'lum parametr: $1" >&2; exit 2 ;;
    esac
done
case "$KEEP_DAYS" in ''|*[!0-9]*) echo "--keep-days son bo'lishi kerak" >&2; exit 2 ;; esac

compose() { docker compose --project-directory "$DEPLOY_DIR" -f "$DEPLOY_DIR/docker-compose.yml" "$@"; }

stamp="$(date +%Y%m%d_%H%M%S)"
mkdir -p "$BACKUP_DIR"
chmod 700 "$BACKUP_DIR"
umask 077

db_file="$BACKUP_DIR/db_$stamp.sql.gz"
storage_file="$BACKUP_DIR/storage_$stamp.tar.gz"

# Yarim yozilgan fayl zaxira bo'lib qolmasin
trap 'rm -f "$db_file.part" "$storage_file.part"' EXIT

compose exec -T postgres sh -c 'pg_dump -U "$POSTGRES_USER" "$POSTGRES_DB"' | gzip > "$db_file.part"
mv "$db_file.part" "$db_file"
compose exec -T api tar -czf - -C /srv storage > "$storage_file.part"
mv "$storage_file.part" "$storage_file"

echo "$(date '+%F %T') Zaxira tayyor: $db_file ($(du -h "$db_file" | cut -f1)), $storage_file ($(du -h "$storage_file" | cut -f1))"

if [ "$KEEP_DAYS" -gt 0 ]; then
    find "$BACKUP_DIR" -maxdepth 1 -type f \( -name 'db_*.sql.gz' -o -name 'storage_*.tar.gz' \) \
        -mtime +"$KEEP_DAYS" -print -delete | sed 's/^/Eski zaxira o'"'"'chirildi: /'
fi
