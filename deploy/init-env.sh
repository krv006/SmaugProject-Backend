#!/bin/sh
# deploy/.env faylini deploy/.env.example dan yaratadi va bo'sh sirlarni generatsiya qiladi:
#   SECRET_KEY, ENCRYPTION_KEY, POSTGRES_PASSWORD
# Mavjud .env faylga tegmaydi (sirlar tasodifan almashib ketmasligi uchun).
#
# Ishlatish: sh deploy/init-env.sh   (yoki: make env)

set -eu

DIR="$(cd "$(dirname "$0")" && pwd)"
ENV_FILE="$DIR/.env"
EXAMPLE="$DIR/.env.example"
PYTHON="${PYTHON:-python3}"

if [ -f "$ENV_FILE" ]; then
    echo "deploy/.env allaqachon mavjud, o'zgartirilmadi."
    exit 0
fi

secret_key="$("$PYTHON" -c 'import secrets; print(secrets.token_urlsafe(48))')"
encryption_key="$("$PYTHON" -c 'import base64, os; print(base64.b64encode(os.urandom(32)).decode())')"
db_password="$("$PYTHON" -c 'import secrets; print(secrets.token_urlsafe(24))')"

# Faqat bo'sh qiymatlar to'ldiriladi. Generatsiya qilingan qiymatlarda "|" va "&" yo'q.
sed \
    -e "s|^SECRET_KEY=\$|SECRET_KEY=$secret_key|" \
    -e "s|^ENCRYPTION_KEY=\$|ENCRYPTION_KEY=$encryption_key|" \
    -e "s|^POSTGRES_PASSWORD=\$|POSTGRES_PASSWORD=$db_password|" \
    "$EXAMPLE" > "$ENV_FILE"
chmod 600 "$ENV_FILE"

echo "deploy/.env yaratildi (SECRET_KEY, ENCRYPTION_KEY, POSTGRES_PASSWORD generatsiya qilindi)."
echo "CORS_ORIGINS va boshqa sozlamalarni tekshirib chiqing."
