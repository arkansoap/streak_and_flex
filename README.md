# Streak & Flex

Outil perso de motivation et de suivi de projets.

L'accueil est la page **Aujourd'hui** : les streaks attendus dans la journée (repliés, à
déplier pour valider sur place), ceux qui restent possibles dans la semaine, ceux déjà faits, et les événements du
jour de Google Agenda, les tâches du jour, et ce que les contrats demandent (bilan, jalon, échéance). La page
**Streaks** liste tous les suivis, actifs ou archivés.

Un streak suit une habitude ou un projet (« 30 min de sport chaque jour », « une session
sur le projet X par semaine »). Chaque jour se valide à l'un de **trois niveaux** pour ne
pas casser la chaîne les jours difficiles :

| Niveau | Nom | Exemple (plan d'entraînement) |
|---|---|---|
| 3 | Objectif réel | la séance prévue |
| 2 | Objectif simplifié | 30 min de sport |
| 1 | Objectif minimum | 15 min à la maison (renfo ou étirements) |

Les trois niveaux gardent le streak en vie ; le niveau sert à rester honnête et à voir,
dans le temps, à quel point on tient le vrai objectif.

## Contrats

Un contrat est un engagement pris avec soi-même : objectif, saisonnier, habitude ou
atemporel. Il se prépare en brouillon, se signe (les termes sont alors verrouillés et ne
changent plus que par avenant), va à son terme, puis reçoit un bilan : réussi, partiel ou
échec. Après un échec il se relance (tentative suivante) ou s'archive ; après une réussite
il peut avoir un prolongement. Les streaks rattachés sont ses engagements réguliers, les
jalons ses étapes clés, le journal sa fiche de suivi. Détails : [docs/CONTRACTS.md](docs/CONTRACTS.md).

## Tâches

La todo : ce qu'il ne faut pas oublier. L'intitulé suffit pour ajouter ; date, contrat,
importance et urgence s'ajoutent ensuite. Trois vues dans l'onglet Tâches : liste, matrice
d'Eisenhower (l'urgence se déduit de la date) et agenda Google. Une tâche peut être envoyée
dans Google Tasks. Détails : [docs/TASKS.md](docs/TASKS.md).

## Agenda Google

Chaque streak peut avoir un planning (jour(s) et/ou heure). La vue **Agenda** de l'onglet Tâches affiche tout
ton Google Agenda en semaine ou en mois. Les créneaux sont poussés automatiquement dans un
calendrier dédié `flex_and_streak`, avec un rappel ; le bouton **Synchroniser** force l'envoi.
La validation reste dans l'app.
Configuration côté Google : [docs/AGENDA.md](docs/AGENDA.md).

## Stack

- **Backend** : Django 5.2 + django-ninja (API REST typée, doc OpenAPI sur `/api/docs`), Python 3.12 géré par `uv`.
- **Frontend** : React 19 + TypeScript, Vite, React Router, TanStack Query.
- **Base** : PostgreSQL 16 (Docker).
- **Prod** : Docker Compose (Postgres, gunicorn, nginx), un script `scripts/deploy.sh`.
- **Supports** : ordinateur, tablette, téléphone (navigation en bas sur mobile, installable sur l'écran d'accueil).

## Démarrer en local

Prérequis : Docker, `uv`, Node 22 (`nvm use 22`).

```bash
cp .env.example .env     # valeurs de dev déjà bonnes
scripts/dev.sh           # Postgres + Django (8010) + Vite (5180)
```

Puis ouvrir http://localhost:5180. Détail des commandes, structure du code et
conventions : [docs/DEV.md](docs/DEV.md).

## Documentation

| Fichier | Contenu |
|---|---|
| [docs/DEV.md](docs/DEV.md) | Installation, commandes, structure, conventions, mémo Vue → React |
| [docs/DATA_MODEL.md](docs/DATA_MODEL.md) | Modèles et règles de calcul du streak |
| [docs/API.md](docs/API.md) | Contrat de l'API `/api/streaks` |
| [docs/TRAINING.md](docs/TRAINING.md) | Entraînement : assistant, règles de construction, validation des séances |
| [docs/AGENDA.md](docs/AGENDA.md) | Google Agenda : fonctionnement, configuration OAuth |
| [docs/DEPLOY.md](docs/DEPLOY.md) | Mise en prod, mises à jour, sauvegardes |

## Suite envisagée

- Page **Flex** : journal des réussites / projets à montrer.
- Jours de repos planifiés et « gel » de streak.
- Données séparées par compte si l'outil s'ouvre à plus d'une personne (aujourd'hui tous les comptes voient les mêmes).
