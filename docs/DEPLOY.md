# Déploiement

Cible : une VM Linux avec Docker (Compose v2), `git`, `openssl`, `curl`. Tout tourne en
conteneurs : Postgres, gunicorn (Django), nginx (bundle React + proxy `/api`). Un seul port
est exposé sur la machine (`WEB_PORT`, défaut 8020) ; le TLS est à faire par un reverse
proxy devant (Caddy conseillé, deux lignes).

## Premier déploiement

```bash
git clone git@github.com:arkansoap/streak_and_flex.git
cd streak_and_flex
scripts/deploy.sh
```

Le script s'arrête une première fois après avoir créé `.env` avec des secrets générés.
Compléter :

```ini
DJANGO_ALLOWED_HOSTS=streak.mondomaine.fr
DJANGO_CSRF_TRUSTED_ORIGINS=https://streak.mondomaine.fr
WEB_PORT=8020
APP_URL=https://streak.mondomaine.fr
GOOGLE_CLIENT_ID=...        # facultatif, voir docs/AGENDA.md
GOOGLE_CLIENT_SECRET=...
```

Relancer `scripts/deploy.sh` : il demande un identifiant et un mot de passe pour `/admin/`
(`docker/htpasswd`, hors git), construit les images, migre, démarre, vérifie `/api/health`.

Puis créer le compte avec lequel se connecter à l'app (12 caractères au moins pour le mot de
passe). Tant qu'il n'existe pas, l'app reste fermée :

```bash
docker compose -f docker-compose.prod.yml exec backend python manage.py createsuperuser
```

### TLS avec Caddy

`/etc/caddy/Caddyfile` :

```
streak.mondomaine.fr {
    reverse_proxy localhost:8020
}
```

Caddy obtient et renouvelle le certificat seul. Django lit `X-Forwarded-Proto` (réglé dans
`settings.py` quand `DJANGO_DEBUG=0`) pour savoir qu'il est en HTTPS.

## Mettre à jour

```bash
cd streak_and_flex && scripts/deploy.sh
```

`git pull --ff-only`, rebuild des images, `migrate`, `up -d`, vérification. Quelques
secondes d'indisponibilité pendant le redémarrage.

Les migrations passent avant le redémarrage, dans un conteneur jetable de la nouvelle
image : le nouveau code ne tourne jamais sur l'ancien schéma. En contrepartie l'ancien code
voit le nouveau schéma pendant quelques secondes, ce qui est sans effet tant qu'une
migration ne fait qu'ajouter. Retirer ou renommer une colonne se fait en deux déploiements :
d'abord le code qui ne s'en sert plus, ensuite la migration.

## Sauvegardes

```bash
scripts/db-backup.sh                      # → dumps/streak_YYYYMMDD_HHMM.sql.gz
# cron quotidien, par exemple :
# 0 3 * * * /home/user/streak_and_flex/scripts/db-backup.sh >> /home/user/streak_backup.log 2>&1
```

Restauration :

```bash
gunzip -c dumps/streak_X.sql.gz | docker compose -f docker-compose.prod.yml exec -T db psql -U streak streak
```

Rapatrier la base de prod en local : `scp` du dump puis la même commande avec
`docker-compose.yml` (sans `-f`).

## Exploitation

```bash
docker compose -f docker-compose.prod.yml ps
docker compose -f docker-compose.prod.yml logs -f backend web
docker compose -f docker-compose.prod.yml restart backend
docker compose -f docker-compose.prod.yml exec backend python manage.py shell
```

## Sécurité, en l'état

- Écran de connexion dans l'app ; toute l'API exige une session, sauf `/api/health`, `/api/auth/me`
  et `/api/auth/login`. Les fichiers de l'interface sont publics et ne contiennent aucune donnée.
- Session de 180 jours, prolongée à chaque ouverture de l'app. Cookie `HttpOnly`, `Secure`, `Lax`.
- Cinq essais ratés depuis une adresse : un quart d'heure d'attente pour cette adresse. L'adresse
  est l'avant-dernière de `X-Forwarded-For` : il faut exactement un reverse proxy devant le conteneur.
- Téléphone perdu ou mot de passe à changer : `manage.py changepassword <identifiant>` ferme toutes
  les sessions ouvertes.
- `/admin/` garde en plus un mot de passe HTTP basique (nginx, `docker/htpasswd`).
- `DJANGO_DEBUG=0`, `SECRET_KEY` générée, cookies `Secure` derrière HTTPS.
- Postgres n'est pas exposé hors du réseau Docker.
- Les données ne sont pas séparées par compte : tout compte Django actif voit tout.

## Tester la stack prod en local

```bash
printf 'test:%s\n' "$(openssl passwd -apr1 test)" > docker/htpasswd
docker compose -f docker-compose.prod.yml -p streak_prod up -d --build
docker compose -f docker-compose.prod.yml -p streak_prod exec backend python manage.py migrate
docker compose -f docker-compose.prod.yml -p streak_prod exec backend python manage.py createsuperuser
curl -i localhost:8020/api/streaks      # 401 attendu ; l'interface s'ouvre sur l'écran de connexion
docker compose -f docker-compose.prod.yml -p streak_prod down -v   # nettoyage
```
