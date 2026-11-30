#!/usr/bin/env bash
# Déploiement / mise à jour de Streak & Flex sur le serveur.
#
# À lancer depuis la racine du repo cloné sur le serveur :
#   scripts/deploy.sh            # git pull + build + migrations + redémarrage
#   scripts/deploy.sh --no-pull  # idem sans git pull (déploiement d'un état local)
#
# Premier déploiement : le script crée .env depuis .env.example et le fichier
# htpasswd s'ils manquent, puis s'arrête pour que tu les complètes. Voir docs/DEPLOY.md.

set -euo pipefail
cd "$(dirname "$0")/.."

COMPOSE="docker compose -f docker-compose.prod.yml"
PULL=1
[[ "${1:-}" == "--no-pull" ]] && PULL=0

log() { printf '\n\033[1;34m▶ %s\033[0m\n' "$*"; }
die() { printf '\n\033[1;31m✖ %s\033[0m\n' "$*" >&2; exit 1; }

command -v docker >/dev/null || die "docker introuvable"
docker compose version >/dev/null 2>&1 || die "docker compose (v2) introuvable"

if [[ ! -f .env ]]; then
  cp .env.example .env
  secret=$(python3 -c 'import secrets;print(secrets.token_urlsafe(50))' 2>/dev/null || openssl rand -base64 48 | tr -d '\n=/+')
  pgpass=$(openssl rand -hex 16)
  sed -i "s|^DJANGO_SECRET_KEY=.*|DJANGO_SECRET_KEY=${secret}|; s|^DJANGO_DEBUG=.*|DJANGO_DEBUG=0|; s|^POSTGRES_PASSWORD=.*|POSTGRES_PASSWORD=${pgpass}|; s|^DATABASE_URL=.*|# DATABASE_URL est fixé par docker-compose.prod.yml|" .env
  die ".env créé avec des secrets générés. Renseigne DJANGO_ALLOWED_HOSTS et DJANGO_CSRF_TRUSTED_ORIGINS, puis relance."
fi

if [[ ! -f docker/htpasswd ]]; then
  read -rp "Identifiant pour l'accès à /admin/ : " user
  read -rsp "Mot de passe : " pass; echo
  mkdir -p docker
  printf '%s:%s\n' "$user" "$(openssl passwd -apr1 "$pass")" > docker/htpasswd
  # 644 : le nginx du conteneur tourne sous un autre utilisateur et doit pouvoir lire
  # le fichier (il ne contient qu'un mot de passe haché).
  chmod 644 docker/htpasswd
  log "docker/htpasswd créé pour '$user'"
fi

if [[ $PULL -eq 1 ]]; then
  log "git pull"
  git pull --ff-only
fi

log "Build des images"
$COMPOSE build --pull

# Migrations avant le redémarrage, dans un conteneur jetable de la nouvelle image : le
# nouveau code ne tourne jamais sur l'ancien schéma (sinon erreurs 500 le temps de migrer).
# Pendant ces quelques secondes c'est l'ancien code qui voit le nouveau schéma, ce qu'il
# supporte tant que les migrations ne font qu'ajouter. Une migration qui retire ou renomme
# une colonne encore lue par l'ancien code se déploie en deux temps.
log "Migrations"
$COMPOSE run --rm -T backend python manage.py migrate --noinput

log "Démarrage"
$COMPOSE up -d --remove-orphans

log "Vérification"
port=$(grep -E '^WEB_PORT=' .env | cut -d= -f2); port=${port:-8020}
for i in $(seq 1 15); do
  if curl -fsS "http://localhost:${port}/api/health" >/dev/null 2>&1; then
    printf '\033[1;32m✔ En ligne sur http://localhost:%s\033[0m\n' "$port"
    $COMPOSE ps
    # Sans compte l'app reste fermée : on ne peut pas s'y connecter. Le mot de passe se saisit
    # à la main, il ne passe ni par un fichier ni par ce script.
    if ! $COMPOSE exec -T backend python manage.py shell -v0 -c "import sys; from django.contrib.auth.models import User; sys.exit(not User.objects.filter(is_active=True).exists())"; then
      printf '\n\033[1;33m! Aucun compte : crée le tien pour pouvoir te connecter :\033[0m\n'
      printf '  %s exec backend python manage.py createsuperuser\n' "$COMPOSE"
    fi
    exit 0
  fi
  sleep 2
done
$COMPOSE logs --tail=50 backend web
die "L'API ne répond pas sur /api/health"
