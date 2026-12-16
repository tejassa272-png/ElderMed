#!/usr/bin/env bash
# Run from the ElderMed project root. This is deliberately interactive.
set -euo pipefail
umask 077
if [[ ! -f compose.yaml || ! -f .env || ! -f backend/app/demo_seed.py ]]; then
    echo 'Run from the ElderMed project root after extracting the demo kit.' >&2; exit 1
fi
if [[ $# -gt 1 || ( $# -eq 1 && ${1:-} != --empty ) ]]; then
    echo 'Usage: bash scripts/reset-demo.sh [--empty]' >&2; exit 1
fi
unset JWT_SECRET
# Guard against deleting other volumes if the compose file was customized.
docker compose config -q
if [[ $(docker compose config --volumes) != postgres_data ]]; then
    echo 'Unexpected Compose volume configuration. Refusing automatic reset.' >&2; exit 1
fi
echo "Project directory: $PWD"
docker compose ps -a
printf '\nThis removes ALL existing ElderMed database records in the current Compose project.\nA private PostgreSQL backup will be created first. Source files remain.\n'
read -r -p 'Type RESET ELDERMED to continue: ' confirmation
[[ $confirmation == 'RESET ELDERMED' ]] || { echo 'Cancelled.'; exit 1; }
# Build before deleting any data; failure stops the script.
docker compose build backend frontend
docker compose stop frontend backend
docker compose up -d --wait db
mkdir -p "$HOME/eldermed-backups"
backup_dir=$(mktemp -d "$HOME/eldermed-backups/reset-XXXXXXXX")
backup="$backup_dir/eldermed.dump"
docker compose exec -T db sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc' > "$backup"
test -s "$backup"
docker compose exec -T db pg_restore --list < "$backup" > "$backup_dir/contents.txt"
echo "Backup verified readable: $backup"
# Invalidate previous JWTs before reusing numeric account IDs.
python3 - <<'PY'
from pathlib import Path
import secrets, re
p = Path('.env')
value = p.read_text()
value, count = re.subn(r'(?m)^[ \t]*(?:export[ \t]+)?JWT_SECRET[ \t]*=.*$', '', value)
p.write_text(value.rstrip()+'\nJWT_SECRET='+secrets.token_hex(32)+'\n')
p.chmod(0o600)
PY
# Destructive step: only the current project's known data volume.
docker compose down -v
docker compose up -d --wait db
docker compose run --rm --no-deps backend alembic upgrade head
if [[ ${1:-} != --empty ]]; then
    mkdir -p demo
    docker compose run --rm --no-deps --user "$(id -u):$(id -g)" \
        -v "$PWD/demo:/demo-output" backend python -m app.demo_seed --output /demo-output
fi
docker compose up -d --wait
docker compose exec backend alembic current
if [[ ${1:-} == --empty ]]; then
    echo 'Empty database ready. Create the first administrator: docker compose exec backend python -m app.create_admin'
else
    echo 'Demo ready: http://localhost:3000. See demo/demo-details.txt and docs/demo-guide.md.'
fi
