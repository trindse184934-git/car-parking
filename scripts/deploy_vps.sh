#!/usr/bin/env bash
set -Eeuo pipefail

# One-command deployment for the Smart Parking project on an Ubuntu VPS.
# This deploys FastAPI + PostgreSQL with Docker Compose and the static Next.js
# frontend with Nginx. AWS resource references are shown in the admin page,
# while PostgreSQL, image storage and authentication remain local by default.

log() { printf '\n[deploy] %s\n' "$*"; }
warn() { printf '\n[deploy][warning] %s\n' "$*" >&2; }
die() { printf '\n[deploy][error] %s\n' "$*" >&2; exit 1; }

if [[ "${EUID}" -ne 0 ]]; then
  die "Run this script with sudo: sudo bash scripts/deploy_vps.sh"
fi

[[ -f /etc/os-release ]] || die "Cannot identify the operating system."
# shellcheck disable=SC1091
source /etc/os-release
[[ "${ID:-}" == "ubuntu" ]] || die "This script supports Ubuntu only."

DEPLOY_DIR="${DEPLOY_DIR:-/opt/car-parking}"
DEFAULT_REPO="https://github.com/trindse184934-git/car-parking.git"

read -r -p "Repository URL [${DEFAULT_REPO}]: " REPO_URL
REPO_URL="${REPO_URL:-$DEFAULT_REPO}"

API_DOMAIN="api.carparking.fun"
WEB_DOMAIN="carparking.fun"
WWW_DOMAIN="www.carparking.fun"

# Non-secret outputs from the deployed AWS workshop stacks. These values make
# the admin configuration page useful immediately after deployment. They do
# not grant AWS access and may be overridden when running this script.
AWS_REGION="${AWS_REGION:-ap-southeast-1}"
S3_BUCKET="${S3_BUCKET:-smartparkingworkshopservices-parkingimagesda083f93-oab2iw2eckts}"
COGNITO_USER_POOL_ID="${COGNITO_USER_POOL_ID:-ap-southeast-1_n0bIm4dMQ}"
COGNITO_APP_CLIENT_ID="${COGNITO_APP_CLIENT_ID:-14fp40vpuv76780dr94njte645}"
AI_FUNCTION_NAME="${AI_FUNCTION_NAME:-SmartParkingWorkshopServi-SlotOccupancyAiFunctionF-Akymky0FFUYt}"
AWS_REFERENCE_DATABASE_SECRET_ARN="${AWS_REFERENCE_DATABASE_SECRET_ARN:-arn:aws:secretsmanager:ap-southeast-1:039293892409:secret:smart-parking/workshop/rds-MbozTa}"
AWS_REFERENCE_DATABASE_HOST="${AWS_REFERENCE_DATABASE_HOST:-smart-parking-workshop-db.cd62osgmoyub.ap-southeast-1.rds.amazonaws.com}"
AWS_REFERENCE_DATABASE_PROXY_HOST="${AWS_REFERENCE_DATABASE_PROXY_HOST:-}"
AWS_DATABASE_NAME="${AWS_DATABASE_NAME:-smart_parking}"
AWS_DATABASE_PORT="${AWS_DATABASE_PORT:-5432}"

read -r -p "SSH port [22]: " SSH_PORT
SSH_PORT="${SSH_PORT:-22}"

[[ "${API_DOMAIN}" =~ ^[A-Za-z0-9.-]+$ ]] || die "Invalid API domain."
[[ "${WEB_DOMAIN}" =~ ^[A-Za-z0-9.-]+$ ]] || die "Invalid frontend domain."
[[ "${SSH_PORT}" =~ ^[0-9]+$ ]] || die "Invalid SSH port."

log "Installing system packages"
apt-get update
DEBIAN_FRONTEND=noninteractive apt-get install -y \
  ca-certificates curl git nginx certbot python3-certbot-nginx openssl ufw

log "Installing Docker Engine and Compose plugin"
install -m 0755 -d /etc/apt/keyrings
curl -fsSL https://download.docker.com/linux/ubuntu/gpg \
  -o /etc/apt/keyrings/docker.asc
chmod a+r /etc/apt/keyrings/docker.asc

CODENAME="${UBUNTU_CODENAME:-${VERSION_CODENAME:-}}"
[[ -n "${CODENAME}" ]] || die "Cannot determine Ubuntu codename."

cat > /etc/apt/sources.list.d/docker.list <<EOF
deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/ubuntu ${CODENAME} stable
EOF

apt-get update
DEBIAN_FRONTEND=noninteractive apt-get install -y \
  docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
systemctl enable --now docker

log "Preparing source code"
if [[ -d "${DEPLOY_DIR}/.git" ]]; then
  git -C "${DEPLOY_DIR}" pull --ff-only
elif [[ -e "${DEPLOY_DIR}" && -n "$(find "${DEPLOY_DIR}" -mindepth 1 -maxdepth 1 -print -quit)" ]]; then
  die "${DEPLOY_DIR} exists and is not an empty Git repository."
else
  mkdir -p "${DEPLOY_DIR}"
  git clone "${REPO_URL}" "${DEPLOY_DIR}"
fi

ENV_FILE="${DEPLOY_DIR}/.env.production"
PROD_COMPOSE="${DEPLOY_DIR}/docker-compose.prod.yml"

existing_env() {
  [[ -f "${ENV_FILE}" ]] || return 0
  sed -n "s/^${1}=//p" "${ENV_FILE}" | head -n 1
}

POSTGRES_USER="$(existing_env POSTGRES_USER)"
POSTGRES_USER="${POSTGRES_USER:-parking_app}"
POSTGRES_PASSWORD="$(existing_env POSTGRES_PASSWORD)"
POSTGRES_PASSWORD="${POSTGRES_PASSWORD:-$(openssl rand -hex 24)}"
POSTGRES_DB="$(existing_env POSTGRES_DB)"
POSTGRES_DB="${POSTGRES_DB:-smart_parking}"
SECRET_KEY="$(existing_env SECRET_KEY)"
SECRET_KEY="${SECRET_KEY:-$(openssl rand -hex 32)}"

log "Writing production environment"
cat > "${ENV_FILE}" <<EOF
POSTGRES_USER=${POSTGRES_USER}
POSTGRES_PASSWORD=${POSTGRES_PASSWORD}
POSTGRES_DB=${POSTGRES_DB}
SECRET_KEY=${SECRET_KEY}
CORS_ORIGINS=https://${WEB_DOMAIN},https://${WWW_DOMAIN}
STORAGE_PROVIDER=local
AWS_REGION=${AWS_REGION}
S3_BUCKET=${S3_BUCKET}
COGNITO_ENABLED=false
COGNITO_USER_POOL_ID=${COGNITO_USER_POOL_ID}
COGNITO_APP_CLIENT_ID=${COGNITO_APP_CLIENT_ID}
AI_FUNCTION_NAME=${AI_FUNCTION_NAME}
AWS_REFERENCE_DATABASE_SECRET_ARN=${AWS_REFERENCE_DATABASE_SECRET_ARN}
AWS_REFERENCE_DATABASE_HOST=${AWS_REFERENCE_DATABASE_HOST}
AWS_REFERENCE_DATABASE_PROXY_HOST=${AWS_REFERENCE_DATABASE_PROXY_HOST}
AWS_DATABASE_NAME=${AWS_DATABASE_NAME}
AWS_DATABASE_PORT=${AWS_DATABASE_PORT}
EOF
chmod 600 "${ENV_FILE}"

log "Writing Docker Compose production override"
cat > "${PROD_COMPOSE}" <<'EOF'
services:
  postgres:
    environment:
      POSTGRES_USER: ${POSTGRES_USER}
      POSTGRES_PASSWORD: ${POSTGRES_PASSWORD}
      POSTGRES_DB: ${POSTGRES_DB}
    ports: !override []
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U ${POSTGRES_USER} -d ${POSTGRES_DB}"]
      interval: 5s
      timeout: 5s
      retries: 10
    restart: unless-stopped

  api:
    environment:
      DATABASE_URL: postgresql://${POSTGRES_USER}:${POSTGRES_PASSWORD}@postgres:5432/${POSTGRES_DB}
      SECRET_KEY: ${SECRET_KEY}
      CORS_ORIGINS: ${CORS_ORIGINS}
      STORAGE_PROVIDER: ${STORAGE_PROVIDER}
      AWS_DEFAULT_REGION: ${AWS_REGION}
      AWS_REGION: ${AWS_REGION}
      S3_BUCKET: ${S3_BUCKET}
      COGNITO_ENABLED: ${COGNITO_ENABLED}
      COGNITO_USER_POOL_ID: ${COGNITO_USER_POOL_ID}
      COGNITO_APP_CLIENT_ID: ${COGNITO_APP_CLIENT_ID}
      AI_FUNCTION_NAME: ${AI_FUNCTION_NAME}
      AWS_REFERENCE_DATABASE_SECRET_ARN: ${AWS_REFERENCE_DATABASE_SECRET_ARN}
      AWS_REFERENCE_DATABASE_HOST: ${AWS_REFERENCE_DATABASE_HOST}
      AWS_REFERENCE_DATABASE_PROXY_HOST: ${AWS_REFERENCE_DATABASE_PROXY_HOST}
      DATABASE_NAME: ${AWS_DATABASE_NAME}
      DATABASE_PORT: ${AWS_DATABASE_PORT}
      DISABLE_MODEL_SOURCE_CHECK: "True"
    ports: !override
      - "127.0.0.1:8000:8000"
    restart: unless-stopped
EOF

compose() {
  docker compose \
    --env-file "${ENV_FILE}" \
    -f "${DEPLOY_DIR}/docker-compose.yml" \
    -f "${PROD_COMPOSE}" \
    "$@"
}

log "Validating Compose configuration"
compose config >/dev/null

log "Building and starting backend"
compose up -d --build

log "Applying database migrations"
compose exec -T api alembic upgrade head

log "Synchronizing non-secret AWS configuration"
compose exec -T api python -m scripts.sync_aws_settings

log "Checking backend health"
api_ready=0
for attempt in $(seq 1 30); do
  if curl -fsS http://127.0.0.1:8000/health >/dev/null; then
    api_ready=1
    break
  fi
  sleep 2
done
if [[ "${api_ready}" -ne 1 ]]; then
  compose logs --tail=100 api
  die "Backend did not become healthy."
fi

read -r -p "Seed demo data now? [y/N]: " SEED_DEMO
if [[ "${SEED_DEMO}" =~ ^[Yy]$ ]]; then
  read -r -s -p "Demo admin password: " SEED_ADMIN_PASSWORD
  printf '\n'
  read -r -s -p "Demo user password: " SEED_USER_PASSWORD
  printf '\n'
  compose exec -T \
    -e "SEED_ADMIN_PASSWORD=${SEED_ADMIN_PASSWORD}" \
    -e "SEED_USER_PASSWORD=${SEED_USER_PASSWORD}" \
    api python -m scripts.seed_workshop
fi

log "Building static frontend with Node.js 24"
docker run --rm \
  -e "NEXT_PUBLIC_API_BASE_URL=https://${API_DOMAIN}" \
  -v "${DEPLOY_DIR}/frontend:/app" \
  -w /app \
  node:24-bookworm \
  bash -lc 'npm ci && npm run build'

log "Writing Nginx API configuration"
mkdir -p /etc/nginx/sites-available /etc/nginx/sites-enabled
cat > "/etc/nginx/sites-available/${API_DOMAIN}" <<EOF
server {
    listen 80;
    listen [::]:80;
    server_name ${API_DOMAIN};

    client_max_body_size 10m;

    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_http_version 1.1;
        proxy_set_header Host \$host;
        proxy_set_header X-Real-IP \$remote_addr;
        proxy_set_header X-Forwarded-For \$proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto \$scheme;
        proxy_connect_timeout 30s;
        proxy_read_timeout 120s;
    }
}
EOF
ln -sfn "/etc/nginx/sites-available/${API_DOMAIN}" "/etc/nginx/sites-enabled/${API_DOMAIN}"

log "Writing Nginx frontend configuration"
cat > "/etc/nginx/sites-available/${WEB_DOMAIN}" <<EOF
server {
    listen 80;
    listen [::]:80;
    server_name ${WEB_DOMAIN} ${WWW_DOMAIN};

    root ${DEPLOY_DIR}/frontend/out;
    index index.html;

    location / {
        try_files \$uri \$uri.html \$uri/ =404;
    }

    error_page 404 /404.html;
}
EOF
ln -sfn "/etc/nginx/sites-available/${WEB_DOMAIN}" "/etc/nginx/sites-enabled/${WEB_DOMAIN}"

nginx -t
systemctl enable --now nginx
systemctl reload nginx

read -r -p "Enable UFW for SSH/HTTP/HTTPS? [Y/n]: " ENABLE_UFW
if [[ ! "${ENABLE_UFW}" =~ ^[Nn]$ ]]; then
  ufw allow "${SSH_PORT}/tcp"
  ufw allow 80/tcp
  ufw allow 443/tcp
  ufw --force enable
fi

read -r -p "Request Let's Encrypt SSL certificates now? [Y/n]: " ENABLE_SSL
if [[ ! "${ENABLE_SSL}" =~ ^[Nn]$ ]]; then
  read -r -p "Email for Let's Encrypt: " CERTBOT_EMAIL
  if [[ -n "${CERTBOT_EMAIL}" ]]; then
    if ! certbot --nginx \
      -d "${API_DOMAIN}" \
      -d "${WEB_DOMAIN}" \
      -d "${WWW_DOMAIN}" \
      --email "${CERTBOT_EMAIL}" \
      --agree-tos \
      --no-eff-email \
      --redirect; then
      warn "Certbot failed. Confirm DNS points to this server, then run certbot again."
    fi
  else
    warn "No email supplied; SSL was skipped."
  fi
fi

log "Deployment completed"
printf 'Frontend: https://%s\n' "${WEB_DOMAIN}"
printf 'WWW:      https://%s\n' "${WWW_DOMAIN}"
printf 'API:      https://%s\n' "${API_DOMAIN}"
printf 'Health:   https://%s/health\n' "${API_DOMAIN}"
printf 'Swagger:  https://%s/docs\n' "${API_DOMAIN}"
printf '\nDo not run docker compose down -v unless you intentionally want to delete database data.\n'
