#!/bin/sh
set -eu

is_true() {
    case "$1" in
        1 | true | True | TRUE | yes | YES | on | ON) return 0 ;;
        *) return 1 ;;
    esac
}

if ! is_true "${USE_SQLITE:-false}"; then
    python - <<'PY'
import os
import socket
import time

host = os.getenv('DB_HOST', 'db')
port = int(os.getenv('DB_PORT', '5432'))
attempts = int(os.getenv('DB_WAIT_ATTEMPTS', '30'))
delay_seconds = int(os.getenv('DB_WAIT_DELAY', '2'))

for attempt in range(1, attempts + 1):
    try:
        with socket.create_connection((host, port), timeout=2):
            break
    except OSError:
        print(
            f'Waiting for database {host}:{port} '
            f'({attempt}/{attempts})...',
            flush=True,
        )
        time.sleep(delay_seconds)
else:
    raise SystemExit(f'Database {host}:{port} is not available')
PY
fi

python manage.py migrate --no-input
python manage.py collectstatic --no-input

collected_static="${COLLECTED_STATIC_DIR:-/app/collected_static}"
static_target="${STATIC_TARGET_DIR:-/static/static}"
mkdir -p "$static_target"
cp -r "$collected_static/." "$static_target/"

exec "$@"
