#!/usr/bin/env bash
set -Eeuo pipefail

ROOT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

fail() { printf 'ERROR: %s\n' "$*" >&2; exit 1; }
warn() { printf 'WARNING: %s\n' "$*" >&2; }
ok() { printf 'OK: %s\n' "$*"; }

read_env_value() {
  local file="$1" key="$2"
  sed -nE "s/^[[:space:]]*${key}[[:space:]]*=[[:space:]]*([^#]*).*/\\1/p" "$file" \
    | head -n 1 | tr -d "\r" | sed -E "s/^[[:space:]'\" ]+//; s/[[:space:]'\" ]+$//"
}

command -v docker >/dev/null 2>&1 || fail "Docker is not installed."
docker compose version >/dev/null 2>&1 || fail "Docker Compose plugin is not available."
ok "Docker and Docker Compose are available."

[[ -f .env ]] || fail "Missing root .env. Copy .env.deploy.example to .env."
[[ -f backend/.env ]] || fail "Missing backend/.env. Copy backend/.env.example to backend/.env."
chmod 600 .env backend/.env 2>/dev/null || warn "Could not set .env file permissions; check ownership."
ok "Both environment files exist."

DOMAIN="$(read_env_value .env DOMAIN)"
DATA_DIR="$(read_env_value .env DRIVE_DATA_PATH)"
DATA_DIR="${DATA_DIR:-/srv/drivee/data}"
[[ -n "$DOMAIN" && "$DOMAIN" != "drivee.example.ru" ]] || fail "Set a real DOMAIN in the root .env."
[[ "$DOMAIN" != *" "* && "$DOMAIN" != *"/"* ]] || fail "DOMAIN must be a hostname, not a URL."
[[ -d "$DATA_DIR" ]] || fail "Data directory does not exist: $DATA_DIR"

API_KEY="$(read_env_value backend/.env YANDEX_API_KEY)"
FOLDER_ID="$(read_env_value backend/.env YANDEX_FOLDER_ID)"
UPLOAD_TOKEN="$(read_env_value backend/.env DRIVEE_UPLOAD_TOKEN)"
[[ -n "$API_KEY" && "$API_KEY" != "your_api_key" ]] || fail "Set YANDEX_API_KEY in backend/.env."
[[ -n "$FOLDER_ID" && "$FOLDER_ID" != "your_folder_id" ]] || fail "Set YANDEX_FOLDER_ID in backend/.env."
[[ -n "$UPLOAD_TOKEN" && "$UPLOAD_TOKEN" != "replace_with_a_long_random_secret" ]] || fail "Set a unique DRIVEE_UPLOAD_TOKEN in backend/.env."
unset API_KEY FOLDER_ID UPLOAD_TOKEN
ok "Required configuration values are present (secret values were not displayed)."

for file in feed_snapshots.csv orders.csv; do
  [[ -s "$DATA_DIR/$file" ]] || fail "Required dataset file is missing or empty: $DATA_DIR/$file"
done
ok "Required simulation CSV files are present."

for file in shifts.csv smart_notifications.csv bids.csv zone_demand.csv zone_distances.csv; do
  [[ -s "$DATA_DIR/$file" ]] || warn "Optional/supporting dataset file is missing or empty: $DATA_DIR/$file"
done

MIN_FREE_GB="${MIN_FREE_GB:-10}"
FREE_KB="$(df -Pk "$DATA_DIR" | awk 'NR==2 {print $4}')"
[[ "$FREE_KB" =~ ^[0-9]+$ ]] || fail "Could not determine free disk space for $DATA_DIR."
FREE_GB=$((FREE_KB / 1024 / 1024))
(( FREE_GB >= MIN_FREE_GB )) || fail "Only ${FREE_GB} GB free; at least ${MIN_FREE_GB} GB is recommended. Override with MIN_FREE_GB if you have checked the storage plan."
ok "Disk space: ${FREE_GB} GB free."

docker compose config --quiet || fail "Docker Compose configuration is invalid."
ok "Docker Compose configuration is valid."
printf '\nPreflight passed. You can now run: docker compose up -d --build\n'
