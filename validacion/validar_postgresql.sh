#!/usr/bin/env bash
# Ejecuta la validación del POS en un proyecto Compose y volumen descartables.
set -euo pipefail
cd "$(dirname "$0")/.."

if ! docker info --format '{{.ServerVersion}}' >/dev/null; then
  printf '%s\n' 'Abre Docker Desktop y ejecuta el comando desde la Terminal de macOS.' >&2
  exit 1
fi

if [[ ! -x .venv/bin/python ]]; then
  python3 -m venv .venv
fi
python_pos=.venv/bin/python
"$python_pos" -m pip install -r requirements.txt

export DJANGO_SETTINGS_MODULE=safari.settings
export DATABASE_URL="" SAFARI_PRODUCTION=0 VERCEL=0 SAFARI_SQLITE=0
export POSTGRES_DB=safari_pruebas
export POSTGRES_USER=safari_pruebas
export POSTGRES_PASSWORD
POSTGRES_PASSWORD="$("$python_pos" -c 'import secrets; print(secrets.token_urlsafe(24))')"
export POSTGRES_PORT="${SAFARI_TEST_PORT:-55433}"
project="safari-validacion-$(date +%s)-$$-${RANDOM}"
compose=(docker compose --project-name "$project" --env-file .env.example)
salida="validacion/postgresql-local.txt"

limpiar() {
  "${compose[@]}" down --volumes >/dev/null
}
trap limpiar EXIT

{
  printf 'Fecha de validación: %s\n' "$(date -Iseconds)"
  "${compose[@]}" up -d --wait
  "${compose[@]}" exec -T db postgres --version
  "$python_pos" manage.py check
  "$python_pos" manage.py migrate --noinput
  "$python_pos" manage.py test web --verbosity 2
} 2>&1 | tee "$salida"

printf 'Validación registrada en %s\n' "$salida"
