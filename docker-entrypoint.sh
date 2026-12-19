#!/bin/sh
# Entrypoint for every service in docker-compose.yml. The first argument picks the job;
# docker-compose.yml's `command:` for each service supplies it. Plain POSIX sh on
# purpose: not every minimal base image ships bash, every image ships /bin/sh.
set -eu

DATA_DIR="${ANVIL_DATA_DIR:-/data}"
SECRETS_FILE="$DATA_DIR/.docker-secrets.env"

# First run only: generate the Django secret key, the vault key that encrypts stored
# API keys/secret test data, and a random admin password, then persist them so every
# container (web, worker, migrate) uses the same values and restarts keep working.
# Mirrors `scripts/bootstrap.py`, which does the same thing for a non-Docker install.
if [ ! -f "$SECRETS_FILE" ]; then
    python - > "$SECRETS_FILE" <<'PY'
import base64
import os
import secrets

print(f"DJANGO_SECRET_KEY={secrets.token_urlsafe(50)}")
print(f"ANVIL_VAULT_KEY={base64.urlsafe_b64encode(os.urandom(32)).decode('ascii')}")
print(f"ANVIL_ADMIN_PASSWORD={secrets.token_urlsafe(12)}")
PY
    chmod 600 "$SECRETS_FILE"
fi

set -a
. "$SECRETS_FILE"
set +a

job="${1:-web}"

case "$job" in
    migrate)
        python manage.py migrate --no-input
        python manage.py anvil_setup --no-input --username "${ANVIL_ADMIN_USERNAME:-admin}"
        echo "============================================================"
        echo " Forkable-Test-Anvil: sign in at http://localhost:8000"
        echo " Username: ${ANVIL_ADMIN_USERNAME:-admin}"
        echo " Password: see $SECRETS_FILE (ANVIL_ADMIN_PASSWORD)"
        echo "============================================================"
        ;;
    web)
        exec python manage.py runserver 0.0.0.0:8000
        ;;
    worker)
        exec python manage.py anvil_worker
        ;;
    demo)
        shift
        exec python -m demo_target --host 0.0.0.0 "$@"
        ;;
    *)
        exec "$@"
        ;;
esac
