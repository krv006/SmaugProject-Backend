#!/usr/bin/env bash
# SmaugProject o'rnatuvchisi: toza Linux serverda bitta buyruq bilan ishlaydigan tizim.
#
#   sudo deploy/install.sh --domain bi.company.uz --email admin@company.uz
#
# Nima qiladi:
#   1. Serverni tekshiradi: Docker 24+, docker compose, 80/443 portlar, CPU/RAM/disk (TZ talablari).
#   2. deploy/.env yaratadi va sirlarni generatsiya qiladi (mavjud .env va sirlarga tegmaydi).
#   3. HTTPS sertifikatini sozlaydi: Let's Encrypt, o'z-o'zidan imzolangan yoki tashkilot sertifikati.
#   4. Image'larni yig'adi (yoki offline arxivdan yuklaydi) va hamma servislarni ishga tushiradi.
#   5. Kunlik zaxira nusxa uchun cron qo'shadi.
#   6. API sog'lom bo'lishini kutadi va setup (birinchi Admin) manzilini chiqaradi.
#
# Qayta ishga tushirish xavfsiz: sirlar saqlanadi, faqat berilgan parametrlar o'zgaradi.
#
# Parametrlar:
#   --domain NOM           Domen (yoki ichki tarmoqda IP manzil, faqat self-signed/custom bilan)
#   --email EMAIL          Let's Encrypt xabarlari uchun (ixtiyoriy)
#   --cert-mode REJIM      letsencrypt (standart) | self-signed | custom
#   --cert FAYL --key FAYL custom rejim: tashkilot sertifikati (fullchain PEM) va kaliti
#   --staging              Let's Encrypt sinov sertifikati (limitlarga tushmaydi, brauzer ishonmaydi)
#   --images ARXIV         Internetsiz o'rnatish: --export-images bilan tayyorlangan arxivdan image'lar
#   --export-images ARXIV  Internetli mashinada: image'larni yig'ib arxivga saqlash va chiqish
#   --no-backup-cron       Kunlik zaxira cron'ini o'rnatmaslik
#   --install-docker       Docker yo'q bo'lsa, get.docker.com orqali o'rnatish (internet kerak)
#   -y, --yes              Savol bermaslik (CI, avtomatik o'rnatish)
#   -h, --help             Shu yordam

set -euo pipefail

DEPLOY_DIR="$(cd "$(dirname "$0")" && pwd)"
ROOT_DIR="$(dirname "$DEPLOY_DIR")"
ENV_FILE="$DEPLOY_DIR/.env"
API_IMAGE="smaug-api:latest"
MIN_DOCKER=24
STARTED_AT="$(date +%s)"

DOMAIN_ARG=""
EMAIL_ARG=""
CERT_MODE_ARG=""
CERT_FILE=""
KEY_FILE=""
STAGING=""
IMAGES_ARCHIVE=""
EXPORT_ARCHIVE=""
BACKUP_CRON=1
INSTALL_DOCKER=0
ASSUME_YES=0

# ---------------------------------------------------------------- Yordamchilar

if [ -t 1 ]; then
    C_BOLD=$'\033[1m' C_GREEN=$'\033[32m' C_YELLOW=$'\033[33m' C_RED=$'\033[31m' C_RESET=$'\033[0m'
else
    C_BOLD="" C_GREEN="" C_YELLOW="" C_RED="" C_RESET=""
fi

step() { printf '\n%s==> %s%s\n' "$C_BOLD" "$*" "$C_RESET"; }
ok() { printf '  %s✓%s %s\n' "$C_GREEN" "$C_RESET" "$*"; }
warn() { printf '  %s!%s %s\n' "$C_YELLOW" "$C_RESET" "$*" >&2; }
die() { printf '\n%sXato:%s %s\n' "$C_RED" "$C_RESET" "$*" >&2; exit 1; }

usage() { sed -n '2,/^$/p' "$0" | sed 's/^# \{0,1\}//'; }

compose() { docker compose --project-directory "$DEPLOY_DIR" -f "$DEPLOY_DIR/docker-compose.yml" "$@"; }

env_get() { [ -f "$ENV_FILE" ] && sed -n "s/^$1=//p" "$ENV_FILE" | tail -n 1 || true; }

# .env dagi KEY qiymatini almashtiradi (bo'lmasa qo'shadi). Qiymat oldindan tekshirilgan bo'ladi.
env_set() {
    local key="$1" value="$2" tmp
    tmp="$(mktemp "$DEPLOY_DIR/.env.XXXXXX")"
    awk -v k="$key" -v v="$value" '
        BEGIN { done = 0 }
        index($0, k "=") == 1 { if (!done) { print k "=" v; done = 1 }; next }
        { print }
        END { if (!done) print k "=" v }
    ' "$ENV_FILE" > "$tmp"
    chmod 600 "$tmp"
    mv "$tmp" "$ENV_FILE"
}

ask() {
    # ask "Savol" "standart qiymat" -> javob (bo'sh bo'lsa standart)
    local prompt="$1" default="${2:-}" answer
    if [ "$ASSUME_YES" = 1 ] || [ ! -t 0 ]; then
        printf '%s' "$default"
        return
    fi
    if [ -n "$default" ]; then
        read -r -p "  $prompt [$default]: " answer
    else
        read -r -p "  $prompt: " answer
    fi
    printf '%s' "${answer:-$default}"
}

is_ip() { [[ "$1" =~ ^[0-9]{1,3}(\.[0-9]{1,3}){3}$ ]]; }
valid_domain() {
    is_ip "$1" || [[ "$1" =~ ^([A-Za-z0-9]([A-Za-z0-9-]{0,61}[A-Za-z0-9])?\.)+[A-Za-z]{2,63}$ ]] || [ "$1" = "localhost" ]
}
valid_email() { [[ "$1" =~ ^[^[:space:]@\"\'\`\$\\]+@[^[:space:]@\"\'\`\$\\]+\.[A-Za-z]{2,}$ ]]; }

# ---------------------------------------------------------------- Parametrlar

while [ $# -gt 0 ]; do
    case "$1" in
        --domain) DOMAIN_ARG="${2:-}"; shift 2 ;;
        --email) EMAIL_ARG="${2:-}"; shift 2 ;;
        --cert-mode) CERT_MODE_ARG="${2:-}"; shift 2 ;;
        --cert) CERT_FILE="${2:-}"; shift 2 ;;
        --key) KEY_FILE="${2:-}"; shift 2 ;;
        --staging) STAGING=1; shift ;;
        --images) IMAGES_ARCHIVE="${2:-}"; shift 2 ;;
        --export-images) EXPORT_ARCHIVE="${2:-}"; shift 2 ;;
        --no-backup-cron) BACKUP_CRON=0; shift ;;
        --install-docker) INSTALL_DOCKER=1; shift ;;
        -y|--yes) ASSUME_YES=1; shift ;;
        -h|--help) usage; exit 0 ;;
        *) usage >&2; die "Noma'lum parametr: $1" ;;
    esac
done

case "${CERT_MODE_ARG:-letsencrypt}" in
    letsencrypt|self-signed|custom) ;;
    *) die "--cert-mode: letsencrypt, self-signed yoki custom" ;;
esac
if [ "$CERT_MODE_ARG" = custom ] && { [ -z "$CERT_FILE" ] || [ -z "$KEY_FILE" ]; }; then
    die "--cert-mode custom uchun --cert va --key kerak"
fi
if [ -n "$CERT_FILE$KEY_FILE" ] && [ "${CERT_MODE_ARG:-custom}" != custom ]; then
    die "--cert va --key faqat --cert-mode custom bilan"
fi
[ -n "$CERT_FILE$KEY_FILE" ] && CERT_MODE_ARG=custom
if [ -n "$DOMAIN_ARG" ] && ! valid_domain "$DOMAIN_ARG"; then die "Domen noto'g'ri: $DOMAIN_ARG"; fi
if [ -n "$EMAIL_ARG" ] && ! valid_email "$EMAIL_ARG"; then die "Email noto'g'ri: $EMAIL_ARG"; fi

# ---------------------------------------------------------------- 1. Server

check_docker() {
    step "Docker"
    if ! command -v docker >/dev/null 2>&1; then
        if [ "$INSTALL_DOCKER" = 1 ]; then
            [ "$(id -u)" = 0 ] || die "Docker o'rnatish uchun root kerak: sudo $0 ..."
            command -v curl >/dev/null 2>&1 || die "curl topilmadi"
            curl -fsSL https://get.docker.com | sh
            systemctl enable --now docker 2>/dev/null || true
        else
            die "Docker topilmadi. O'rnating (https://docs.docker.com/engine/install/) yoki --install-docker bilan ishga tushiring."
        fi
    fi
    docker info >/dev/null 2>&1 || die "Docker daemon'iga ulanib bo'lmadi. Docker ishlayaptimi? Root yoki docker guruhi a'zosi sifatida ishga tushiring."
    local version major
    version="$(docker version --format '{{.Server.Version}}' 2>/dev/null || echo 0)"
    major="${version%%.*}"
    [[ "$major" =~ ^[0-9]+$ ]] && [ "$major" -ge "$MIN_DOCKER" ] \
        || die "Docker $MIN_DOCKER+ kerak, serverda: $version"
    ok "Docker $version"
    docker compose version >/dev/null 2>&1 || die "docker compose (v2 plagini) topilmadi: docker-compose-plugin paketini o'rnating."
    ok "$(docker compose version | head -n 1)"
}

check_resources() {
    step "Server resurslari (TZ: 4 vCPU, 8 GB RAM, 50 GB disk)"
    local cpus mem_kb mem_gb disk_gb docker_root
    cpus="$(nproc 2>/dev/null || echo 0)"
    mem_kb="$(awk '/^MemTotal:/ {print $2}' /proc/meminfo 2>/dev/null || echo 0)"
    mem_gb=$(( (mem_kb + 524288) / 1048576 ))
    docker_root="$(docker info --format '{{.DockerRootDir}}' 2>/dev/null || echo /)"
    [ -d "$docker_root" ] || docker_root=/
    disk_gb="$(df -Pk "$docker_root" | awk 'NR == 2 {print int($4 / 1048576)}')"
    if [ "$cpus" -ge 4 ]; then ok "CPU: $cpus"; else warn "CPU: $cpus (4 tavsiya etiladi)"; fi
    if [ "$mem_gb" -ge 8 ]; then ok "RAM: ${mem_gb} GB"; else warn "RAM: ${mem_gb} GB (8 GB tavsiya etiladi)"; fi
    if [ "$disk_gb" -ge 20 ]; then
        ok "Bo'sh disk ($docker_root): ${disk_gb} GB"
    else
        warn "Bo'sh disk ($docker_root): ${disk_gb} GB (50 GB tavsiya etiladi, image'lar uchun kamida 20 GB)"
    fi
}

check_ports() {
    step "80 va 443 portlar"
    if [ -n "$(compose ps -q nginx 2>/dev/null)" ]; then
        ok "SmaugProject nginx allaqachon ishlayapti (qayta o'rnatish)"
        return
    fi
    local busy=""
    if command -v ss >/dev/null 2>&1; then
        busy="$(ss -Hltn 2>/dev/null | awk '{print $4}' | grep -E '(^|:)(80|443)$' || true)"
    elif command -v netstat >/dev/null 2>&1; then
        busy="$(netstat -ltn 2>/dev/null | awk 'NR > 2 {print $4}' | grep -E '(^|:)(80|443)$' || true)"
    else
        warn "ss/netstat topilmadi, portlar tekshirilmadi"
        return
    fi
    if [ -n "$busy" ]; then
        die "80/443 port band: $(echo "$busy" | tr '\n' ' ')
  Serverdagi boshqa veb-server (nginx, apache) ni to'xtating: systemctl disable --now nginx apache2 httpd"
    fi
    ok "Bo'sh"
}

# ---------------------------------------------------------------- 2. Sozlamalar

configure_env() {
    step "Sozlamalar (deploy/.env)"
    if [ -f "$ENV_FILE" ]; then
        ok "deploy/.env mavjud: sirlar saqlanadi"
        local fresh=0
    else
        sh "$DEPLOY_DIR/init-env.sh" >/dev/null
        ok "deploy/.env yaratildi, SECRET_KEY / ENCRYPTION_KEY / POSTGRES_PASSWORD generatsiya qilindi"
        local fresh=1
    fi

    local domain email mode
    domain="$DOMAIN_ARG"
    if [ -z "$domain" ]; then
        if [ "$fresh" = 1 ]; then
            domain="$(ask "Domen (masalan, bi.company.uz)" "")"
        else
            domain="$(env_get DOMAIN)"
        fi
    fi
    [ -n "$domain" ] || die "Domen berilmagan: --domain bi.company.uz"
    valid_domain "$domain" || die "Domen noto'g'ri: $domain"

    mode="${CERT_MODE_ARG:-$(env_get CERT_MODE)}"
    mode="${mode:-letsencrypt}"
    if [ "$mode" = letsencrypt ] && { is_ip "$domain" || [ "$domain" = localhost ]; }; then
        die "Let's Encrypt IP yoki localhost uchun sertifikat bermaydi: --cert-mode self-signed yoki custom ishlating"
    fi

    email="$EMAIL_ARG"
    if [ -z "$email" ] && [ "$fresh" = 1 ] && [ "$mode" = letsencrypt ]; then
        email="$(ask "Let's Encrypt uchun email (bo'sh qoldirish mumkin)" "")"
        if [ -n "$email" ] && ! valid_email "$email"; then die "Email noto'g'ri: $email"; fi
    fi

    env_set DOMAIN "$domain"
    env_set CERT_MODE "$mode"
    [ -n "$email" ] && env_set CERTBOT_EMAIL "$email"
    [ -n "$STAGING" ] && env_set CERTBOT_STAGING 1
    # Domen o'zgarganda (yoki birinchi o'rnatishda) CORS ham shu domenga
    if [ "$fresh" = 1 ] || [ -n "$DOMAIN_ARG" ]; then
        env_set CORS_ORIGINS "[\"https://$domain\"]"
    fi
    chmod 600 "$ENV_FILE"

    DOMAIN="$domain"
    CERT_MODE="$mode"
    ok "Domen: $DOMAIN, sertifikat: $CERT_MODE"
}

# Hech narsa o'zgartirilmasdan oldin: tashkilot sertifikati fayllari
check_custom_cert() {
    [ "$CERT_MODE_ARG" = custom ] || return 0
    step "Tashkilot sertifikati"
    [ -r "$CERT_FILE" ] || die "Sertifikat fayli o'qilmadi: $CERT_FILE"
    [ -r "$KEY_FILE" ] || die "Kalit fayli o'qilmadi: $KEY_FILE"
    if ! command -v openssl >/dev/null 2>&1; then
        warn "openssl topilmadi: sertifikat va kalit mosligi tekshirilmadi"
        return 0
    fi
    openssl x509 -in "$CERT_FILE" -noout >/dev/null 2>&1 || die "$CERT_FILE PEM sertifikat emas"
    local cert_pub key_pub
    cert_pub="$(openssl x509 -in "$CERT_FILE" -noout -pubkey 2>/dev/null | openssl sha256)"
    key_pub="$(openssl pkey -in "$KEY_FILE" -pubout 2>/dev/null | openssl sha256)"
    [ "$cert_pub" = "$key_pub" ] || die "Kalit sertifikatga mos kelmaydi"
    openssl x509 -in "$CERT_FILE" -noout -checkend 0 >/dev/null 2>&1 || die "Sertifikat muddati tugagan"
    ok "$(openssl x509 -in "$CERT_FILE" -noout -subject), $(openssl x509 -in "$CERT_FILE" -noout -enddate)"
}

# ---------------------------------------------------------------- 3. Image'lar

image_list() {
    # docker-compose.yml dagi barcha image'lar (api build qilinadigan image ham)
    sed -n 's/^[[:space:]]*image:[[:space:]]*//p' "$DEPLOY_DIR/docker-compose.yml" | tr -d '"'"'" | sort -u
}

export_images() {
    step "Offline arxiv: $EXPORT_ARCHIVE"
    check_docker
    docker build -f "$DEPLOY_DIR/Dockerfile" -t "$API_IMAGE" "$ROOT_DIR"
    local image
    for image in $(image_list); do
        [ "$image" = "$API_IMAGE" ] || docker pull "$image"
    done
    # shellcheck disable=SC2046
    docker save $(image_list) | gzip > "$EXPORT_ARCHIVE"
    ok "Tayyor: $EXPORT_ARCHIVE ($(du -h "$EXPORT_ARCHIVE" | cut -f1))"
    echo
    echo "Serverga loyiha papkasi bilan birga ko'chiring va u yerda ishga tushiring:"
    echo "  sudo deploy/install.sh --images $(basename "$EXPORT_ARCHIVE") --domain ... --cert-mode self-signed"
}

prepare_images() {
    if [ -n "$IMAGES_ARCHIVE" ]; then
        step "Image'lar arxivdan yuklanmoqda (offline)"
        [ -f "$IMAGES_ARCHIVE" ] || die "Arxiv topilmadi: $IMAGES_ARCHIVE"
        docker load -i "$IMAGES_ARCHIVE"
        local image
        for image in $(image_list); do
            docker image inspect "$image" >/dev/null 2>&1 || die "Arxivda $image yo'q"
        done
        ok "Barcha image'lar mavjud"
    else
        step "Image'lar yig'ilmoqda (bir necha daqiqa)"
        compose build api
        # worker va scheduler ham smaug-api image'ida: ularni registry'dan tortib bo'lmaydi
        compose pull --quiet postgres redis nginx certbot
        ok "Tayyor"
    fi
}

# ---------------------------------------------------------------- 4. Sertifikat

install_manual_cert() {
    # Sertifikat letsencrypt volume'iga, nginx kutgan joyga yoziladi: live/<domen>/fullchain.pem, privkey.pem
    local src_dir="$1"
    # shellcheck disable=SC2016 # $DOMAIN konteyner ichida kengayadi
    compose run --rm --no-deps -T -v "$src_dir:/in:ro" --entrypoint sh certbot -c '
        set -e
        dir="/etc/letsencrypt/live/$DOMAIN"
        if [ -L "$dir/fullchain.pem" ]; then rm -f "$dir"/*.pem; fi
        mkdir -p "$dir"
        cp /in/fullchain.pem "$dir/fullchain.pem"
        cp /in/privkey.pem "$dir/privkey.pem"
        chmod 600 "$dir/privkey.pem"
    ' >/dev/null
    # Ishlab turgan nginx fayl almashganini sezmaydi (yo'l o'zgarmagan): qayta ishga tushiriladi
    if [ -n "$(compose ps -q nginx 2>/dev/null)" ]; then
        compose restart nginx >/dev/null
    fi
}

cert_exists() {
    # shellcheck disable=SC2016 # $DOMAIN konteyner ichida kengayadi
    compose run --rm --no-deps -T --entrypoint sh certbot \
        -c 'test -f "/etc/letsencrypt/live/$DOMAIN/fullchain.pem"' >/dev/null 2>&1
}

setup_certificate() {
    step "HTTPS sertifikati"
    case "$CERT_MODE" in
        letsencrypt)
            ok "certbot ishga tushganda Let's Encrypt'dan oladi (DNS: $DOMAIN -> shu server, 80-port ochiq)"
            return
            ;;
        custom)
            if [ -z "$CERT_FILE" ]; then
                cert_exists || die "CERT_MODE=custom, lekin sertifikat yo'q: --cert FAYL --key FAYL bering"
                ok "Tashkilot sertifikati saqlanadi"
                return
            fi
            local tmp
            tmp="$(mktemp -d)"
            cp "$CERT_FILE" "$tmp/fullchain.pem"
            cp "$KEY_FILE" "$tmp/privkey.pem"
            chmod 644 "$tmp"/*.pem
            install_manual_cert "$tmp"
            rm -rf "$tmp"
            ok "Tashkilot sertifikati o'rnatildi"
            ;;
        self-signed)
            if cert_exists; then
                ok "Sertifikat allaqachon bor, saqlanadi"
                return
            fi
            command -v openssl >/dev/null 2>&1 || die "openssl topilmadi (apt install openssl / dnf install openssl)"
            local tmp san
            tmp="$(mktemp -d)"
            if is_ip "$DOMAIN"; then san="IP:$DOMAIN"; else san="DNS:$DOMAIN"; fi
            openssl req -x509 -newkey rsa:2048 -nodes -sha256 -days 825 \
                -subj "/CN=$DOMAIN" -addext "subjectAltName=$san" \
                -keyout "$tmp/privkey.pem" -out "$tmp/fullchain.pem" >/dev/null 2>&1 \
                || die "Sertifikat yaratilmadi (openssl 1.1.1+ kerak)"
            chmod 644 "$tmp"/*.pem
            install_manual_cert "$tmp"
            rm -rf "$tmp"
            ok "O'z-o'zidan imzolangan sertifikat yaratildi (825 kun). Brauzer ogohlantiradi: tashkilot sertifikati uchun --cert-mode custom"
            ;;
    esac
}

# ---------------------------------------------------------------- 5. Ishga tushirish

api_python() { compose exec -T api python -c "$1" 2>/dev/null; }

wait_for_api() {
    step "Servislar ishga tushirilmoqda"
    compose up -d --no-build --remove-orphans
    local deadline=$(( $(date +%s) + 300 ))
    until api_python "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/v1/health', timeout=3)"; do
        if [ "$(date +%s)" -ge "$deadline" ]; then
            compose ps
            die "API 5 daqiqada sog'lom holatga kelmadi. Loglar: docker compose --project-directory deploy logs api worker"
        fi
        sleep 3
    done
    ok "API, worker, PostgreSQL va Redis sog'lom"
}

wait_for_https() {
    [ "$CERT_MODE" = letsencrypt ] || return 0
    local deadline=$(( $(date +%s) + 150 ))
    printf '  Let'"'"'s Encrypt sertifikati kutilmoqda'
    until compose exec -T nginx test -f "/etc/letsencrypt/live/$DOMAIN/fullchain.pem" 2>/dev/null; do
        if [ "$(date +%s)" -ge "$deadline" ]; then
            echo
            warn "Sertifikat hali olinmadi: DNS ($DOMAIN -> shu server IP) va 80-portni tekshiring."
            warn "certbot 10 daqiqada qayta urinadi, nginx olingan sertifikatni o'zi yoqadi. Holat: make logs s=certbot"
            return 0
        fi
        printf '.'
        sleep 5
    done
    echo
    ok "Sertifikat olindi (nginx bir daqiqa ichida HTTPS'ni yoqadi)"
}

install_backup_cron() {
    [ "$BACKUP_CRON" = 1 ] || return 0
    step "Kunlik zaxira nusxa"
    if [ "$(id -u)" != 0 ] || [ ! -d /etc/cron.d ]; then
        warn "Cron o'rnatilmadi (root va /etc/cron.d kerak). Qo'lda: crontab -e ga qo'shing:"
        warn "30 2 * * * $DEPLOY_DIR/backup.sh >> $ROOT_DIR/backups/backup.log 2>&1"
        return 0
    fi
    mkdir -p "$ROOT_DIR/backups"
    chmod 700 "$ROOT_DIR/backups"
    cat > /etc/cron.d/smaug-backup <<EOF
# SmaugProject: har kuni 02:30 da metadata bazasi va storage zaxirasi, 14 kun saqlanadi (deploy/install.sh)
SHELL=/bin/bash
PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin
30 2 * * * root $DEPLOY_DIR/backup.sh --keep-days 14 >> $ROOT_DIR/backups/backup.log 2>&1
EOF
    chmod 644 /etc/cron.d/smaug-backup
    ok "/etc/cron.d/smaug-backup: har kuni 02:30, $ROOT_DIR/backups"
}

summary() {
    local needs_setup elapsed
    needs_setup="$(api_python "import json, urllib.request; print(json.load(urllib.request.urlopen('http://127.0.0.1:8000/api/v1/setup/status'))['needs_setup'])" || echo "?")"
    elapsed=$(( $(date +%s) - STARTED_AT ))
    step "Tayyor ($(( elapsed / 60 )) daq $(( elapsed % 60 )) s)"
    echo "  Manzil:        https://$DOMAIN"
    echo "  API hujjati:   https://$DOMAIN/docs"
    echo "  Holat:         make ps, make health, make logs s=api"
    if [ "$needs_setup" = "True" ]; then
        echo
        echo "  ${C_BOLD}Birinchi Admin hali yaratilmagan.${C_RESET} Setup sahifasini oching yoki API orqali:"
        echo "    curl -k https://$DOMAIN/api/v1/setup -H 'Content-Type: application/json' \\"
        echo "      -d '{\"organization_name\": \"...\", \"email\": \"admin@...\", \"full_name\": \"...\", \"password\": \"...\"}'"
    fi
    if [ "$CERT_MODE" = self-signed ]; then
        echo
        warn "Sertifikat o'z-o'zidan imzolangan: brauzer ogohlantiradi. Tashkilot sertifikatini qo'yish:"
        warn "  sudo deploy/install.sh --cert-mode custom --cert fullchain.pem --key privkey.pem"
    fi
    echo
    echo "  deploy/.env da sirlar bor: uni zaxira nusxasini xavfsiz joyda saqlang (ENCRYPTION_KEY yo'qolsa,"
    echo "  manbalar parollarini qayta kiritish kerak bo'ladi)."
}

# ---------------------------------------------------------------- Asosiy oqim

main() {
    [ "$(uname -s)" = Linux ] || die "install.sh Linux server uchun (Ubuntu 22.04+, RHEL 8+)"
    cd "$ROOT_DIR"

    if [ -n "$EXPORT_ARCHIVE" ]; then
        export_images
        exit 0
    fi

    printf '%sSmaugProject o'"'"'rnatuvchisi%s (%s)\n' "$C_BOLD" "$C_RESET" "$ROOT_DIR"
    check_docker
    check_resources
    check_ports
    check_custom_cert
    configure_env
    prepare_images
    setup_certificate
    wait_for_api
    wait_for_https
    install_backup_cron
    summary
}

main
