#!/usr/bin/env bash
# Serve a dedicated PostgreSQL database, instrumented core and production frontend on loopback.
set -euo pipefail
ROOT=$(git rev-parse --show-toplevel)
cd "$ROOT"
STAND="$ROOT/.core-stand/phase7"
WEB="$ROOT/packages/maxitor/maxitor-core/web"
SCRIPTS="$WEB/scripts"
PG=maxitor-76-pointer-load
export MAXITOR_LOAD_ACCOUNTS="$STAND/accounts.json" MAXITOR_QUEUE_LOG="$STAND/queues.jsonl"
export MAXITOR_SESSION_SECRET MAXITOR_GATEWAY_KEY_FILE="$STAND/gateway-key.pem"
export MAXITOR_PUBLIC_URL=http://localhost:3077 MAXITOR_CORE_API=http://127.0.0.1:8077
export MAXITOR_PRESENCE_CONNECTIONS=1000 MAXITOR_MAIL_OUTBOX="$STAND/outbox"
umask 077
mkdir -p "$STAND/outbox"
if ! docker container inspect "$PG" >/dev/null 2>&1; then
  docker run -d --name "$PG" -p 127.0.0.1:55777:5432 -e POSTGRES_PASSWORD="$(openssl rand -hex 32)" -e POSTGRES_DB=maxitor postgres:16 >/dev/null
else
  docker start "$PG" >/dev/null
fi
for _ in $(seq 1 60); do docker exec "$PG" pg_isready -U postgres -d maxitor >/dev/null 2>&1 && break; sleep 1; done
if [[ -z $(docker exec "$PG" psql -U postgres -d maxitor -tAc "SELECT 1 FROM pg_roles WHERE rolname='maxitor_core'") ]]; then
  openssl rand -hex 32 > "$STAND/core-password"
  docker exec -i "$PG" psql -U postgres -d maxitor -v ON_ERROR_STOP=1 \
    -v core_password="$(cat "$STAND/core-password")" -v installer_password="$(openssl rand -hex 32)" \
    -f - < "$ROOT/packages/maxitor/maxitor-core/maxitor/core/bootstrap.sql"
fi
# Older benchmark containers used a fixed local fixture. Keep their data intact on a restart.
if [[ -s "$STAND/core-password" ]]; then
  db_password=$(cat "$STAND/core-password")
else
  db_password=core-local
fi
export MAXITOR_CORE_DSN="postgresql://maxitor_core:${db_password}@127.0.0.1:55777/maxitor"
[[ -s "$STAND/secret" ]] || openssl rand -hex 48 > "$STAND/secret"
MAXITOR_SESSION_SECRET=$(cat "$STAND/secret")
[[ -s "$MAXITOR_GATEWAY_KEY_FILE" ]] || openssl genpkey -algorithm Ed25519 -out "$MAXITOR_GATEWAY_KEY_FILE"
uv run --all-extras --all-packages maxitor-core migrate
[[ -s "$MAXITOR_LOAD_ACCOUNTS" ]] || uv run --all-extras --all-packages python "$SCRIPTS/seed-pointer-benchmark.py"

# Preserve the file dependency paths used by npm while isolating the build from the main stand.
copy="$STAND/packages"
app="$copy/maxitor/maxitor-core/web"
for name in maxitor-panel maxitor-tokens gnomon-graph-viewer maxitor-plugin-template/web/app maxitor/maxitor-web/client/src; do
  mkdir -p "$copy/$name"
  rsync -a --delete --exclude node_modules --exclude .next "$ROOT/packages/$name/" "$copy/$name/"
done
mkdir -p "$app"
rsync -a --exclude node_modules --exclude .next "$WEB/" "$app/"
(cd "$app" && npm ci --no-audit --no-fund && ./node_modules/.bin/next build --webpack)
uv run --all-extras --all-packages python "$SCRIPTS/serve-pointer-benchmark.py" &
api=$!
(cd "$app" && exec ./node_modules/.bin/next start -H 127.0.0.1 --port 3077) &
web=$!
trap 'kill "$web" "$api" 2>/dev/null || true' EXIT
trap 'exit 0' INT TERM
while kill -0 "$api" 2>/dev/null && kill -0 "$web" 2>/dev/null; do sleep 1; done
