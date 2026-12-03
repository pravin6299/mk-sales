#!/usr/bin/env bash
set -Eeuo pipefail
umask 077
cd "$(dirname "${BASH_SOURCE[0]}")/.."

resume="${AGENCYFLOW_UAT_RESUME:-}"
if [[ -z "$resume" && -z ${AGENCYFLOW_PILOT_PASSWORD:-} ]]; then
    read -rsp 'Sandbox demo password: ' AGENCYFLOW_PILOT_PASSWORD
    printf '\n'
fi
export AGENCYFLOW_PILOT_PASSWORD
redis_server="${AGENCYFLOW_REDIS_SERVER:-redis-server}"
command -v "$redis_server" >/dev/null
redis_version="$("$redis_server" --version)"
if [[ ! "$redis_version" =~ v=([0-9]+)\. ]] || (( BASH_REMATCH[1] < 7 )); then
    echo "Use Redis 7 or later. Set AGENCYFLOW_REDIS_SERVER to its executable if needed." >&2
    exit 1
fi
command -v redis-cli >/dev/null
command -v npm >/dev/null
pg_bin="$(pg_config --bindir)"
if [[ -n "$resume" ]]; then
    [[ "$resume" == /tmp/agencyflow-owner-uat.* && -O "$resume" && -f "$resume/postgres/PG_VERSION" ]] ||
        { echo "Choose an existing local owner sandbox directory." >&2; exit 1; }
    : "${DJANGO_SECRET_KEY:?Resume needs the current sandbox secret}" "${CONNECTOR_ENCRYPTION_KEY:?Resume needs the current connector key}"
    fixture="$resume"
else
    fixture="$(mktemp -d /tmp/agencyflow-owner-uat.XXXXXX)"
fi
echo "Sandbox logs and database: $fixture"
pids=()
cleanup() {
    if (( ${#pids[@]} )); then
        kill "${pids[@]}" 2>/dev/null || true
        wait "${pids[@]}" 2>/dev/null || true
    fi
    redis-cli -s "$fixture/redis.sock" shutdown nosave >/dev/null 2>&1 || true
    "$pg_bin/pg_ctl" -D "$fixture/postgres" -m fast -w stop >/dev/null 2>&1 || true
}
trap cleanup EXIT
trap 'exit 0' INT TERM

unset DB_ENGINE SQLITE_PATH PGHOST PGPORT PGUSER PGPASSWORD PGSERVICE
unset PRIVATE_STORAGE_BUCKET PRIVATE_STORAGE_ENDPOINT PRIVATE_SCAN_EXECUTABLE
if [[ -n ${AGENCYFLOW_UAT_SCANNER:-} ]]; then
    [[ -x "$AGENCYFLOW_UAT_SCANNER" ]] || { echo "The configured scanner is not executable." >&2; exit 1; }
    export PRIVATE_SCAN_EXECUTABLE="$AGENCYFLOW_UAT_SCANNER"
fi
unset OIDC_ISSUER OIDC_CLIENT_ID OIDC_CLIENT_SECRET OIDC_REDIRECT_URI PLATFORM_PROVISIONING_KEY
export OIDC_DISCOVERY_URL=""
export DJANGO_DEBUG=1 DJANGO_ALLOWED_HOSTS=localhost,127.0.0.1
export DJANGO_CSRF_TRUSTED_ORIGINS=http://127.0.0.1:5174
export AGENCYFLOW_DEV_BACKEND=http://127.0.0.1:8001
if [[ -z "$resume" ]]; then
    export DJANGO_SECRET_KEY="$(.venv/bin/python -c 'import secrets; print(secrets.token_urlsafe(48))')"
    export CONNECTOR_ENCRYPTION_KEY="$(.venv/bin/python -c 'from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())')"
fi
export POSTGRES_HOST="$fixture" POSTGRES_USER="$(id -un)" POSTGRES_DB=agencyflow_uat POSTGRES_PORT=5432 POSTGRES_PASSWORD=""
export PRIVATE_STORAGE_ROOT="$fixture/private" CELERY_BROKER_URL="redis+socket://$fixture/redis.sock"
export SANDBOX_LEDGER_ENABLED=1 SANDBOX_COMMUNICATIONS_ENABLED=1

if [[ -z "$resume" ]]; then
    "$pg_bin/initdb" -D "$fixture/postgres" -A trust --no-locale -E UTF8 >"$fixture/init.log"
fi
"$pg_bin/pg_ctl" -D "$fixture/postgres" -l "$fixture/postgres.log" -o "-k $fixture -c listen_addresses=''" -w start
if [[ -z "$resume" ]]; then
    "$pg_bin/createdb" -h "$POSTGRES_HOST" -U "$POSTGRES_USER" "$POSTGRES_DB"
fi
"$redis_server" --port 0 --unixsocket "$fixture/redis.sock" --unixsocketperm 700 --save "" --appendonly no >"$fixture/redis.log" 2>&1 &
pids+=("$!")
for attempt in {1..30}; do
    if redis-cli -s "$fixture/redis.sock" ping 2>/dev/null | grep -qx PONG; then break; fi
    sleep 0.2
done
redis-cli -s "$fixture/redis.sock" ping | grep -qx PONG

.venv/bin/python manage.py migrate --noinput >"$fixture/migrate.log"
if [[ -z "$resume" ]]; then
    .venv/bin/python manage.py seed_pilot_readiness --outdoor
fi
unset AGENCYFLOW_PILOT_PASSWORD
.venv/bin/celery -A config worker --pool solo --loglevel=INFO >"$fixture/worker.log" 2>&1 &
pids+=("$!")
.venv/bin/celery -A config beat --loglevel=INFO --schedule "$fixture/beat" >"$fixture/beat.log" 2>&1 &
pids+=("$!")
.venv/bin/python manage.py runserver 127.0.0.1:8001 --noreload >"$fixture/django.log" 2>&1 &
pids+=("$!")
node frontend/node_modules/vite/bin/vite.js frontend --config frontend/vite.config.ts --host 127.0.0.1 --port 5174 --strictPort >"$fixture/vite.log" 2>&1 &
pids+=("$!")

for attempt in {1..60}; do
    for pid in "${pids[@]}"; do
        if ! kill -0 "$pid" 2>/dev/null; then
            echo "A sandbox service exited. See $fixture for its log." >&2
            exit 1
        fi
    done
    if grep -q ' ready\.' "$fixture/worker.log" &&
       curl -fsS http://127.0.0.1:5174/login/ 2>/dev/null | grep -q 'Sign in' &&
       curl -fsS http://127.0.0.1:5174/workspace-app/ >/dev/null 2>&1; then
        printf 'Owner UAT ready: http://127.0.0.1:5174/login/\n'
        wait -n "${pids[@]}"
        exit
    fi
    sleep 1
done
echo "Application failed to start. See $fixture/django.log and $fixture/vite.log." >&2
exit 1
