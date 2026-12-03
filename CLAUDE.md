# Streak & Flex — repères pour Claude

Outil perso (Thibault) de motivation : suivi de streaks à trois niveaux (réel / simplifié /
minimum), puis page Flex. Monorepo : `backend/` Django 5.2 + django-ninja (uv, Python 3.12),
`frontend/` React 19 + TypeScript (Vite, React Router, TanStack Query), Postgres 16 en Docker.

## Commandes

```bash
scripts/dev.sh                                   # db + Django 8010 + Vite 5180
cd backend && uv run pytest && uv run ruff check . && uv run ruff format .
cd frontend && nvm use 22 && npm run build && npm run lint
docker compose -f docker-compose.prod.yml -p streak_prod up -d --build   # stack prod en local
```

Toujours `nvm use 22` avant npm (le Node par défaut de la machine est obsolète). `unset VIRTUAL_ENV`
si uv se plaint d'un venv étranger.

## Règles

- Règles métier uniquement dans `backend/streaks/services.py`, testées dans `streaks/tests/`.
  Le front n'interprète pas les check-ins pour recalculer un streak : il affiche `stats`.
- API : schémas `XxxIn`/`XxxOut`, erreurs `{"detail"}` en 400/404, `Status(...)` pour les codes
  non 200. Nouvelle route ⇒ ligne dans `docs/API.md` + type dans `frontend/src/api/types.ts`.
- Docstring de module + docstrings sur les fonctions (le pourquoi). Pas de commentaire inline
  superflu côté Python. Côté TS : commentaire d'en-tête par fichier, commentaires pédagogiques
  bienvenus (Thibault apprend TypeScript, vient de Vue).
- Dates ISO locales (`lib/dates.ts`, `timezone.localdate()`), semaine = lundi → dimanche.
- Couleur = identité du streak ; niveaux = même teinte clair → foncé ; jamais une couleur seule
  sans texte. Mode sombre automatique via tokens CSS.
- **Multi-support obligatoire** : toute vue doit marcher sur téléphone, tablette et ordinateur
  (points de rupture 640 / 1024 px, `pointer: coarse` pour le tactile, nav en bas sur téléphone).
  Vérifier aux trois largeurs (390 / 820 / 1280) avant de livrer. Détails : docs/DEV.md.
- Navigation : la barre ne porte que des destinations (Aujourd'hui · Tâches · Contrats ·
  Entraînement · Streaks), cinq au plus (limite de la barre du téléphone) ; les actions de création sont dans
  l'en-tête de leur page (`.page-head`). Les archives sont un filtre de page, pas une entrée
  de navigation.
- Page Aujourd'hui (accueil, `pages/TodayPage.tsx`) : chaque bloc a sa requête et son état ; le
  rangement d'un streak dans la journée vient du serveur (`stats.today_status`).
- Contrats (`backend/contracts/`, docs/CONTRACTS.md) : règles uniquement dans
  `contracts/services.py` ; un contrat signé ne se supprime pas et ses termes ne changent que
  par avenant ; l'échec est un résultat du bilan, jamais un bouton. L'interface affiche ses
  boutons d'après `contract.actions` (calculé par le serveur) et n'emploie pas le mot « abandon ».
- Tâches (`backend/tasks/`, docs/TASKS.md) : règles dans `tasks/services.py` (urgence déduite
  de la date, case de la matrice, ce qui remonte aujourd'hui), synchro Google Tasks dans
  `tasks/google_sync.py` (l'app est la référence, seule la coche revient de Google).
  L'onglet Tâches est une route imbriquée (`TasksLayout`) dont l'agenda Google est une vue.
- Langue de l'interface, des docs et des messages d'erreur : français.
- `erasableSyntaxOnly` dans tsconfig : pas d'`enum` TS, utiliser `as const`.

- Google (`backend/agenda/`) : créneaux des streaks en sens unique app → calendrier dédié, la
  validation d'un streak ne passe jamais par Google. Synchronisation automatique déclenchée
  par le front (`hooks/useAutoSync.ts`), bouton Synchroniser conservé pour la forcer ; toute
  synchronisation passe par `agenda.services.sync_all` (verrou : une à la fois). Client REST
  maison dans `agenda/google.py`, testé avec `httpx.MockTransport` ; pas de SDK Google.
- Entraînement (`backend/training/`, docs/TRAINING.md) : le plan est construit par `season.py`,
  `layout.py` et `builder.py` (fonctions pures, déterministes, sans IA) et jugé par `checks.py`, qui
  ne partage pas leur code ni leurs chiffres : ne jamais faire importer l'un par l'autre. Le nombre
  de séances (3 à 15) est un résultat, jamais une réponse ; 2/2/5 est un objectif, pas un refus. Le
  plan est continu : `extend` doit donner la même suite que `build` d'un coup (test dédié), et
  `keep_ahead` ne touche jamais une semaine existante. Seuls `proposals.decide`, `special.apply` et `special.refresh_apply`
  en réécrivent une, sur choix explicite, sans toucher au passé ni à `is_mine` (et `special` seul
  touche aux jours qui restent de la semaine en cours). Suivi dans `services.py` ; une validation
  peut améliorer la coche du streak, jamais la baisser.
- Guide de l'entraînement (`frontend/src/content/guide-entrainement.md`, onglet Guide) : écrit pour
  Thibault, sans nom de code. Toute règle d'entraînement qui change (chiffres compris) met à jour le
  guide dans le même commit, comme `docs/TRAINING.md`. Les liens d'aide « ? » passent par `GUIDE`
  (`lib/guide.ts`) : renommer un titre du guide ⇒ mettre à jour `GUIDE`.
- Banque de séances (`training/blocks.py`, `catalog.py`, `bank.py`) : une séance est une suite de
  blocs ; durée, difficulté et texte s'en déduisent côté serveur, jamais dans le front. Une clé de
  `catalog.py` ne se renomme pas. L'import (`importer.py`) ne devine rien : le doute reste en texte.
- Dossards (`training/races.py`) : poids, ultra, conflits et alertes se calculent côté serveur ; la
  fiche les demande à `/training/races/preview`. La récupération passe toujours avant.
- Connexion (`backend/accounts/`) : API fermée par défaut (`auth=SessionAuth()` dans
  `config/api.py`), une route ouverte le dit avec `auth=None` et s'ajoute à `OPEN_ROUTES` du test.
  Tests d'un domaine : `config.testing.LoggedInClient`. Côté front, `RequireAuth` garde toutes
  les pages ; une 401 ramène à l'écran de connexion (ne jamais s'en servir pour autre chose).
- Clés React Query : toutes dans `frontend/src/hooks/keys.ts` (les fichiers de hooks ne
  s'importent pas entre eux pour une clé).

## Docs

`docs/DEV.md` (installation, structure, mémo Vue → React), `docs/DATA_MODEL.md` (règles du
streak), `docs/API.md`, `docs/CONTRACTS.md` (règles des contrats), `docs/TASKS.md` (todo, Google Tasks), `docs/TRAINING.md` (entraînement), `docs/AGENDA.md` (Google), `docs/DEPLOY.md` (scripts/deploy.sh, Caddy, sauvegardes).
