#!/bin/sh
# Let's Encrypt sertifikatini oladi va har 12 soatda yangilashni tekshiradi.
# Tekshiruv webroot orqali: nginx /.well-known/acme-challenge/ ni /var/www/certbot dan beradi.
# nginx yangi sertifikatni o'zi sezadi va reload qiladi (deploy/nginx/start.sh).

set -eu

: "${DOMAIN:?DOMAIN deploy/.env da berilishi kerak}"
WEBROOT=/var/www/certbot

if [ -n "${CERTBOT_EMAIL:-}" ]; then
    email_args="--email $CERTBOT_EMAIL --no-eff-email"
else
    email_args="--register-unsafely-without-email"
fi

staging_args=""
if [ "${CERTBOT_STAGING:-0}" = "1" ]; then
    staging_args="--staging"
fi

if [ ! -f "/etc/letsencrypt/live/$DOMAIN/fullchain.pem" ]; then
    # Let's Encrypt muvaffaqiyatsiz urinishlarni cheklaydi, shuning uchun oraliq 10 daqiqa
    # shellcheck disable=SC2086
    until certbot certonly --webroot -w "$WEBROOT" -d "$DOMAIN" \
        --agree-tos --non-interactive $email_args $staging_args; do
        echo "certbot: sertifikat olinmadi. DNS ($DOMAIN -> server IP) va 80-portni tekshiring. 10 daqiqadan keyin qayta urinaman."
        sleep 600
    done
fi

while :; do
    certbot renew --webroot -w "$WEBROOT" --quiet || echo "certbot: yangilashda xato, 12 soatdan keyin qayta urinaman."
    sleep 43200
done
