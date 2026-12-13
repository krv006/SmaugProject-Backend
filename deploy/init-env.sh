#!/bin/sh
# deploy/.env faylini deploy/.env.example dan yaratadi va bo'sh sirlarni generatsiya qiladi:
#   SECRET_KEY, ENCRYPTION_KEY, POSTGRES_PASSWORD
# Mavjud .env faylga tegmaydi (sirlar tasodifan almashib ketmasligi uchun).
# Python talab qilinmaydi: sirlar /dev/urandom dan olinadi.
#
# Ishlatish: sh deploy/init-env.sh   (yoki: make env, yoki install.sh o'zi chaqiradi)

set -eu

DIR="$(cd "$(dirname "$0")" && pwd)"
ENV_FILE="$DIR/.env"
EXAMPLE="$DIR/.env.example"

if [ -f "$ENV_FILE" ]; then
    echo "deploy/.env allaqachon mavjud, o'zgartirilmadi."
    exit 0
fi

# URL-safe base64 (A-Z a-z 0-9 - _): DATABASE_URL ichida ham xavfsiz
urlsafe() { head -c "$1" /dev/urandom | base64 | tr '+/' '-_' | tr -d '=\n'; }

secret_key="$(urlsafe 48)"
# AES-256-GCM kaliti: aynan 32 bayt, oddiy base64
encryption_key="$(head -c 32 /dev/urandom | base64 | tr -d '\n')"
db_password="$(urlsafe 24)"

# Faqat bo'sh qiymatlar to'ldiriladi. Generatsiya qilingan qiymatlarda "|" va "&" yo'q.
umask 077
sed \
    -e "s|^SECRET_KEY=\$|SECRET_KEY=$secret_key|" \
    -e "s|^ENCRYPTION_KEY=\$|ENCRYPTION_KEY=$encryption_key|" \
    -e "s|^POSTGRES_PASSWORD=\$|POSTGRES_PASSWORD=$db_password|" \
    "$EXAMPLE" > "$ENV_FILE"
chmod 600 "$ENV_FILE"

echo "deploy/.env yaratildi (SECRET_KEY, ENCRYPTION_KEY, POSTGRES_PASSWORD generatsiya qilindi)."
echo "DOMAIN, CERTBOT_EMAIL va CORS_ORIGINS ni tekshirib chiqing."
