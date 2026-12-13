#!/bin/sh
# nginx konteynerining ishga tushirish skripti.
# 1. 80-port konfiguratsiyasini yozadi (ACME tekshiruvi + HTTPS'ga yo'naltirish).
# 2. Sertifikat bo'lsa, 443-port konfiguratsiyasini yoqadi.
# 3. Fonda har daqiqada sertifikatni tekshiradi: yangi chiqsa yoki yangilansa, nginx reload.
#    Shuning uchun birinchi "docker compose up" da hech narsani qo'lda qilish shart emas.

set -eu

: "${DOMAIN:?DOMAIN deploy/.env da berilishi kerak}"

TEMPLATES=/etc/nginx/smaug
CONF_DIR=/etc/nginx/conf.d
CERT="/etc/letsencrypt/live/$DOMAIN/fullchain.pem"

rm -f "$CONF_DIR"/*.conf
envsubst '${DOMAIN}' < "$TEMPLATES/http.conf.template" > "$CONF_DIR/http.conf"

cert_state() {
    # Yangilanganda live/ dagi symlink archive/ dagi yangi faylga o'tadi
    if [ -f "$CERT" ]; then readlink -f "$CERT"; else echo none; fi
}

apply_ssl() {
    if [ -f "$CERT" ]; then
        envsubst '${DOMAIN}' < "$TEMPLATES/https.conf.template" > "$CONF_DIR/https.conf"
    else
        rm -f "$CONF_DIR/https.conf"
        echo "nginx: $DOMAIN uchun sertifikat hali yo'q, faqat 80-port ishlaydi (certbot olishini kutyapmiz)."
    fi
}

apply_ssl
state="$(cert_state)"

(
    while sleep 60; do
        new="$(cert_state)"
        if [ "$new" != "$state" ]; then
            apply_ssl
            if nginx -t -q; then
                nginx -s reload
                echo "nginx: sertifikat o'zgardi, konfiguratsiya qayta yuklandi."
                state="$new"
            fi
        fi
    done
) &

exec nginx -g 'daemon off;'
