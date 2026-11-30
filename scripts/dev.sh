#!/usr/bin/env bash
# Démarre tout l'environnement de dev en une commande : Postgres (Docker), Django (8010),
# Vite (5180). Ctrl+C arrête les deux serveurs ; la base reste en route.
#
# Google est coupé par défaut : la base locale peut être reliée à un vrai compte, et l'app
# synchronise dès son ouverture. `scripts/dev.sh --google` le rallume.
set -euo pipefail
cd "$(dirname "$0")/.."

case "${1:-}" in
  "") export GOOGLE_CLIENT_ID= GOOGLE_CLIENT_SECRET=; google="coupé (scripts/dev.sh --google pour l'activer)" ;;
  --google) google="ACTIF : l'app écrit dans le vrai agenda du compte relié" ;;
  *) echo "Usage : scripts/dev.sh [--google]" >&2; exit 1 ;;
esac

[[ -f .env ]] || { cp .env.example .env; echo ".env créé depuis .env.example"; }

docker compose up -d db
until docker compose exec -T db pg_isready -U streak -d streak >/dev/null 2>&1; do sleep 1; done

export NVM_DIR="${NVM_DIR:-$HOME/.nvm}"
[[ -s "$NVM_DIR/nvm.sh" ]] && . "$NVM_DIR/nvm.sh" && nvm use 22 >/dev/null
unset VIRTUAL_ENV

(cd backend && uv sync -q && uv run python manage.py migrate --noinput)
# Compte local dev / dev, seulement si la base n'a aucun compte.
(cd backend && uv run python manage.py shell -v0 -c "from django.contrib.auth.models import User; User.objects.exists() or User.objects.create_superuser('dev', password='dev')")
[[ -d frontend/node_modules ]] || (cd frontend && npm install)

trap 'kill 0' EXIT INT TERM
(cd backend && uv run python manage.py runserver 8010) &
(cd frontend && npm run dev) &
echo
echo "  Front : http://localhost:5180   API : http://localhost:8010/api/docs   Admin : http://localhost:8010/admin/"
echo "  Compte local : dev / dev (créé si la base n'en avait aucun)"
echo "  Google : $google"
echo
wait
