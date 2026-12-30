#!/usr/bin/env bash
# scripts/core-stand.sh — Maxitor's core on this machine: its database, its backend, its plugin installer, its plugin
# runner and its application with the gateway.
#
#   ./scripts/core-stand.sh up      the wheels of find-links, PostgreSQL 16 in Docker on 55432, the roles and schemas
#                                   once, the migrations, the local marketplace and any prepared events deployment,
#                                   then the backend on 127.0.0.1:8020, the installer, the runner and the application on
#                                   http://localhost:3000 in the foreground; Ctrl+C stops them, the database keeps running
#   ./scripts/core-stand.sh events  prepare the events extension, offer Event Log and Notes, then start the same stand
#   ./scripts/core-stand.sh down    stops the database
#   ./scripts/core-stand.sh reset   removes the database and everything in it
#
# Letters go to .core-stand/outbox/ as .eml files; with MAXITOR_STAND_MAIL=postbox they are sent for real through
# Yandex Cloud Postbox with the key .private/postbox/postbox-key.json of the main checkout.
# The session secret is made once in .core-stand/secret.
# MAXITOR_GEOIP_DATABASE, if set, is passed to the backend; else .private/geoip/country.mmdb of the main checkout is used
# when it exists; without a country database every address counts as Russia.
# Plugin wheels are kept in .core-stand/wheels, each deployed version's environment file in .core-stand/plugins.
# The gateway's Ed25519 key is made once in .core-stand/gateway-key.pem. The wheels a plugin needs that are not on
# PyPI yet — AOA's and the plugin SDK's — are built from the checkout into .core-stand/find-links on every start, so
# they always match it. Python's output is not buffered, so a runner's warning reaches a file at once. Each enabled
# plugin version runs in Docker containers of its own; they reach the database as maxitor-db on their version's
# network and the gateway as host.docker.internal.
# MAXITOR_STAND_CONTAINER, MAXITOR_STAND_DB_PORT, MAXITOR_STAND_API_PORT and MAXITOR_STAND_WEB_PORT run a second stand
# beside a first one; its plugin runner takes the container's name, so each stand starts and removes only its own
# plugin containers and networks.
# The plugin template's wheel carries its frontend's sources; the installer builds them in the core's builder image
# (Docker) with the core's own @maxitor/panel, in .core-stand/builds, before it deploys the version.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
STAND="$ROOT/.core-stand"
CONTAINER="${MAXITOR_STAND_CONTAINER:-maxitor-core-pg}"
[[ "$CONTAINER" =~ ^[a-zA-Z0-9][a-zA-Z0-9_.-]+$ ]] || { echo "Invalid stand container name" >&2; exit 2; }
DB_PORT="${MAXITOR_STAND_DB_PORT:-55432}"
API_PORT="${MAXITOR_STAND_API_PORT:-8020}"
WEB_PORT="${MAXITOR_STAND_WEB_PORT:-3000}"
if [ "$CONTAINER" = "maxitor-core-pg" ]; then RUNNER="maxitor"; else RUNNER="$CONTAINER"; fi
ADMIN_PASSWORD="admin-local"
CORE_PASSWORD="core-local"
INSTALLER_PASSWORD="installer-local"
WEB="$ROOT/packages/maxitor/maxitor-core/web"
EVENTS="$STAND/events/$CONTAINER"

say() { printf '\033[1m%s\033[0m\n' "$*"; }

database_up() {
  if [ -z "$(docker ps -aq -f "name=^${CONTAINER}$")" ]; then
    say "Starting PostgreSQL 16 on 127.0.0.1:$DB_PORT"
    docker run -d --name "$CONTAINER" -p "127.0.0.1:$DB_PORT:5432" \
      -e POSTGRES_PASSWORD="$ADMIN_PASSWORD" -e POSTGRES_DB=maxitor postgres:16 >/dev/null
  elif [ -z "$(docker ps -q -f "name=^${CONTAINER}$")" ]; then
    say "Starting the stopped database"
    docker start "$CONTAINER" >/dev/null
  fi
  for _ in $(seq 1 60); do
    docker exec "$CONTAINER" pg_isready -U postgres -d maxitor >/dev/null 2>&1 && break
    sleep 1
  done
  # The role, its schemas and the extensions, once, as the administrator (bootstrap.sql).
  if [ -z "$(docker exec "$CONTAINER" psql -U postgres -d maxitor -tAc "SELECT 1 FROM pg_roles WHERE rolname = 'maxitor_core'")" ]; then
    say "Creating the roles maxitor_core and maxitor_installer and the core's schemas"
    docker exec -i "$CONTAINER" psql -U postgres -d maxitor -v ON_ERROR_STOP=1 -v core_password="$CORE_PASSWORD" \
      -v installer_password="$INSTALLER_PASSWORD" -q -f - \
      < "$ROOT/packages/maxitor/maxitor-core/maxitor/core/bootstrap.sql"
  fi
}

wait_for_core() {
  local pid="$1" url="$2"
  for _ in $(seq 1 60); do
    kill -0 "$pid" 2>/dev/null || break
    if curl -fs --max-time 2 "$url/api/v1/sign-in/options" >/dev/null; then return 0; fi
    sleep 1
  done
  echo "The core did not become ready at $url" >&2
  return 1
}

up() {
  mkdir -p "$STAND/outbox" "$STAND/wheels" "$STAND/plugins"
  [ -s "$STAND/secret" ] || { python3 -c 'import secrets; print(secrets.token_urlsafe(48))' > "$STAND/secret"; chmod 600 "$STAND/secret"; }
  if [ ! -s "$STAND/gateway-key.pem" ]; then
    (cd "$ROOT" && uv run --all-extras --all-packages python -c '
import sys
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
pem = Ed25519PrivateKey.generate().private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
open(sys.argv[1], "wb").write(pem)
' "$STAND/gateway-key.pem")
    chmod 600 "$STAND/gateway-key.pem"
  fi
  # Built again on every start, into a new folder that then takes the old one's place: a stand brought to a newer
  # checkout never builds a plugin's image against the wheels of an older one.
  say "Building the wheels plugins need that PyPI does not have yet"
  rm -rf "$STAND/find-links.new"
  for package in external/aoa/packages/aoa-action-machine external/aoa/packages/aoa-fastapi-adapter packages/maxitor-plugin-sdk; do
    (cd "$ROOT" && uv build --wheel -q -o "$STAND/find-links.new" "$package")
  done
  rm -rf "$STAND/find-links"
  mv "$STAND/find-links.new" "$STAND/find-links"
  database_up
  export PYTHONUNBUFFERED=1
  export MAXITOR_CORE_DSN="postgresql://maxitor_core:$CORE_PASSWORD@127.0.0.1:$DB_PORT/maxitor"
  export MAXITOR_SESSION_SECRET
  MAXITOR_SESSION_SECRET="$(cat "$STAND/secret")"
  export MAXITOR_PUBLIC_URL="http://localhost:$WEB_PORT"
  # A page that does not render the shell of @maxitor/panel is marked by a red strip on the stand.
  export NEXT_PUBLIC_MAXITOR_MARK_UNFRAMED=1
  export MAXITOR_WHEEL_STORE="$STAND/wheels" MAXITOR_PLUGIN_RUNTIME="$STAND/plugins"
  export MAXITOR_GATEWAY_KEY_FILE="$STAND/gateway-key.pem"
  local installer_dsn="postgresql://maxitor_installer:$INSTALLER_PASSWORD@127.0.0.1:$DB_PORT/maxitor"
  # The country database and the Postbox key live outside git, in .private of the main checkout.
  local main_checkout
  main_checkout="$(cd "$(git -C "$ROOT" rev-parse --git-common-dir)/.." && pwd)"
  if [ "${MAXITOR_STAND_MAIL:-outbox}" = "postbox" ]; then
    export MAXITOR_POSTBOX_KEY_FILE="${MAXITOR_POSTBOX_KEY_FILE:-$main_checkout/.private/postbox/postbox-key.json}"
    [ -f "$MAXITOR_POSTBOX_KEY_FILE" ] || { echo "no Postbox key at $MAXITOR_POSTBOX_KEY_FILE" >&2; exit 1; }
    unset MAXITOR_MAIL_OUTBOX
    say "Letters: sent through Yandex Cloud Postbox"
  else
    export MAXITOR_MAIL_OUTBOX="$STAND/outbox"
    say "Letters: written to $MAXITOR_MAIL_OUTBOX"
  fi
  if [ -z "${MAXITOR_GEOIP_DATABASE:-}" ] && [ -f "$main_checkout/.private/geoip/country.mmdb" ]; then
    export MAXITOR_GEOIP_DATABASE="$main_checkout/.private/geoip/country.mmdb"
  fi
  say "Country database: ${MAXITOR_GEOIP_DATABASE:-none, every address counts as Russia}"
  say "Running the core's migrations as maxitor_core"
  (cd "$ROOT" && uv run --all-extras --all-packages maxitor-core migrate)
  if [ ! -x "$WEB/node_modules/.bin/next" ] ||
    ! node "$WEB/scripts/check-renderer.mjs" >/dev/null 2>&1 ||
    ! diff -qr "$ROOT/packages/maxitor-panel/src" "$WEB/node_modules/@maxitor/panel/src" >/dev/null; then
    (cd "$WEB" && npm ci --no-audit --no-fund)
  fi
  local -a api_env installer_env runner_env installer_command
  local removal_helper="packages/maxitor/maxitor-core/tests/events_host/removal_browser_setup.py" removal_dir
  installer_command=(.venv/bin/maxitor-plugin-installer run)
  local events_url="" role hash browser_seed="" reference_operators
  api_env=(env)
  installer_env=(env)
  runner_env=(env)
  if [ "${1:-}" = events ]; then
    say "Preparing the events extension for $CONTAINER"
    (cd "$ROOT" && MAXITOR_CORE_DSN="" MAXITOR_INSTALLER_DSN="$installer_dsn" \
      uv run --frozen --all-extras --all-packages python scripts/core_stand_events.py prepare "$EVENTS")
  fi
  if [ -L "$EVENTS/deployment/current" ]; then
    EVENTS="$(cd "$EVENTS" && pwd -P)"
    events_url="http://127.0.0.1:$API_PORT"
    local -a selection
    selection=("MAXITOR_EXTENSIONS_DIR=$EVENTS/deployment/current" "MAXITOR_EVENTS_CORE_URL=$events_url")
    api_env+=("${selection[@]}")
    api_env+=("MAXITOR_EVENTS_WEB_KEY_FILE=$EVENTS/private/web.key")
    for role in installer runner worker; do
      [ -s "$EVENTS/private/$role.key" ] || { echo "Missing $role key" >&2; return 1; }
      hash="$(shasum -a 256 "$EVENTS/private/$role.key" | cut -d ' ' -f 1)"
      api_env+=("MAXITOR_EVENTS_$(echo "$role" | tr '[:lower:]' '[:upper:]')_KEY_SHA256=$hash")
    done
    installer_env+=("${selection[@]}" "MAXITOR_EVENTS_INSTALLER_KEY_FILE=$EVENTS/private/installer.key")
    runner_env+=("${selection[@]}" "MAXITOR_EVENTS_RUNNER_KEY_FILE=$EVENTS/private/runner.key")
    if [[ "${1:-}" = events && "$CONTAINER" =~ ^maxitor-references-[a-z0-9][a-z0-9-]*$ && "${MAXITOR_STAND_MAIL:-outbox}" = outbox ]]; then
      # The browser stand grants only its freshly registered administrator two disposable organizations.
      reference_operators="$(cd "$ROOT" && "${api_env[@]}" .venv/bin/python \
        packages/maxitor/maxitor-core/tests/events_host/reference_browser_setup.py "$CONTAINER" "$DB_PORT")"
      browser_seed="$EVENTS/private/reference-browser.json"
      api_env+=("MAXITOR_REFERENCE_OPERATORS=$reference_operators")
    elif [[ "${1:-}" = events && "$CONTAINER" = maxitor-removal-94 && "${MAXITOR_STAND_MAIL:-outbox}" = outbox ]]; then
      # Two test accounts and deterministic worker interruptions exist only on this private browser stand.
      reference_operators="$(cd "$ROOT" && "${api_env[@]}" .venv/bin/python "$removal_helper" prepare "$DB_PORT")"
      browser_seed="$EVENTS/private/removal-browser.json"
      api_env+=("MAXITOR_REFERENCE_OPERATORS=$reference_operators")
      installer_command=(.venv/bin/python "$removal_helper" installer)
    fi
  elif [ -e "$EVENTS/deployment/current" ]; then
    echo "Invalid events selection" >&2
    return 1
  fi

  # Use a short owner-only path on hosts with a small Unix socket address limit.
  removal_dir="$(mktemp -d /tmp/maxitor-rm.XXXXXXXX)"
  api_env+=("MAXITOR_REMOVAL_SOCKET=$removal_dir/inspect.sock")
  installer_env+=("MAXITOR_REMOVAL_SOCKET=$removal_dir/inspect.sock")
  say "The backend on 127.0.0.1:$API_PORT, the installer, the runner, the application on http://localhost:$WEB_PORT — Ctrl+C stops them"
  (cd "$ROOT" && exec "${api_env[@]}" .venv/bin/maxitor-core serve --port "$API_PORT") &
  local api=$!
  local worker="" installer="" runner="" web=""
  trap 'kill "$api" ${worker:+"$worker"} ${installer:+"$installer"} ${runner:+"$runner"} ${web:+"$web"} 2>/dev/null || true; wait || true; if [ -n "$browser_seed" ]; then rm -f "$browser_seed"; fi; rm -f "$removal_dir/inspect.sock" "$removal_dir/inspect.lock"; rmdir "$removal_dir"' EXIT
  trap 'exit 0' INT TERM
  if [ -n "$events_url" ]; then
    wait_for_core "$api" "$events_url"
    env -i PATH="$PATH" "${selection[@]}" \
      MAXITOR_EVENTS_WORKER_KEY_FILE="$EVENTS/private/worker.key" MAXITOR_EVENTS_DATABASE_URL="postgresql://127.0.0.1:$DB_PORT/maxitor" \
      "$ROOT/.venv/bin/maxitor-core" worker events &
    worker=$!
  fi
  say "Checking the local marketplace for Notes, Dashboard, Event Log and the diagrams"
  (cd "$ROOT" && MAXITOR_CORE_DSN="" MAXITOR_INSTALLER_DSN="$installer_dsn" \
    "${installer_env[@]}" .venv/bin/python scripts/core_stand_events.py publish "$CONTAINER")
  (cd "$ROOT" && MAXITOR_CORE_DSN="" MAXITOR_INSTALLER_DSN="$installer_dsn" MAXITOR_INSTALLER_PERIOD_SECONDS=5 \
    MAXITOR_PLUGIN_BUILDS="$STAND/builds" exec "${installer_env[@]}" "${installer_command[@]}") &
  installer=$!
  (cd "$ROOT" && MAXITOR_PLUGIN_FIND_LINKS="$STAND/find-links" MAXITOR_PLUGIN_DB_ADDRESS="maxitor-db:5432" \
    MAXITOR_PLUGIN_DB_CONTAINER="$CONTAINER" MAXITOR_PLUGIN_GATEWAY_URL="http://host.docker.internal:$WEB_PORT" \
    MAXITOR_RUNNER_PERIOD_SECONDS=5 MAXITOR_RUNNER_NAME="$RUNNER" \
    exec "${runner_env[@]}" .venv/bin/maxitor-plugin-runner run) &
  runner=$!
  (cd "$WEB" && MAXITOR_CORE_API="http://127.0.0.1:$API_PORT" exec node node_modules/next/dist/bin/next dev --port "$WEB_PORT") &
  web=$!
  # Until one stops (bash 3.2 on macOS has no wait -n).
  while { [ -z "$worker" ] || kill -0 "$worker" 2>/dev/null; } && kill -0 "$api" 2>/dev/null && kill -0 "$installer" 2>/dev/null && kill -0 "$runner" 2>/dev/null \
    && kill -0 "$web" 2>/dev/null; do sleep 1; done
  exit 1
}

case "${1:-}" in
  up|events) up "$1" ;;
  down) docker stop "$CONTAINER" >/dev/null 2>&1 && say "The database is stopped" || say "The database was not running" ;;
  reset)
    docker ps -aq --filter label=maxitor.plugin.version --filter "label=maxitor.plugin.runner=$RUNNER" | xargs docker rm -f >/dev/null 2>&1 || true
    databases="$(docker ps -a --format '{{.Names}}')"
    if grep -Fxq "$CONTAINER" <<<"$databases"; then
      docker rm -f -v "$CONTAINER" >/dev/null
    fi
    if [ -L "$EVENTS/deployment/current" ]; then
      mv "$EVENTS" "$EVENTS.previous-$(date +%s)"
    fi
    rm -rf "$STAND/outbox" "$STAND/wheels" "$STAND/plugins" "$STAND/dist" "$STAND/find-links" "$STAND/find-links.new"
    say "The database and the plugin containers are removed" ;;
  *) echo "usage: $0 up|events|down|reset" >&2; exit 2 ;;
esac
