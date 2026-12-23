# API

Base : `/api`. Doc interactive générée : `/api/docs` (OpenAPI : `/api/openapi.json`).
Toutes les routes exigent une session (cookie `sessionid`), sauf `/health`, `/auth/me` et
`/auth/login` ; sans session : `401 {"detail": "Connexion requise."}`. Les écritures exigent en
plus l'en-tête `X-CSRFToken` (valeur du cookie `csrftoken`, posé par `/auth/me`), sinon 403. La
doc interactive est réservée au compte administrateur.

Erreurs : `400 {"detail": "message"}` (règle métier ou validation), `404 {"detail": "Not Found"}`.

## Routes

| Méthode | Route | Corps | Réponse | Rôle |
|---|---|---|---|---|
| GET | `/health` | | `{"status":"ok"}` | Supervision (ouverte sans connexion) |
| GET | `/auth/me` | | `{"authenticated", "username"}` | Ouverte. État de la connexion ; pose le cookie CSRF et prolonge la session |
| POST | `/auth/login` | `{"username", "password"}` | comme `/auth/me` | Ouverte. 400 identifiants faux, 429 trop d'essais ratés depuis cette adresse |
| POST | `/auth/logout` | | `204` | Ferme la session |
| GET | `/streaks?archived=false` | | `StreakOut[]` | Liste avec stats |
| POST | `/streaks` | `StreakIn` | `201 StreakOut` | Création (`start_date` = aujourd'hui si absent) |
| GET | `/streaks/{id}` | | `StreakOut` | Détail |
| PATCH | `/streaks/{id}` | `StreakPatch` | `StreakOut` | Modification partielle ; `archived: true/false` archive ou restaure |
| DELETE | `/streaks/{id}` | | `204` | Suppression définitive (check-ins compris) |
| GET | `/streaks/{id}/history?periods=12` | | `PeriodOut[]` | Les N dernières périodes, la courante en dernier |
| GET | `/streaks/{id}/checkins?date_from&date_to` | | `CheckInOut[]` | Check-ins, plus récents d'abord |
| PUT | `/streaks/{id}/checkins/{YYYY-MM-DD}` | `{"level": 1\|2\|3, "note": ""}` | `CheckInOut` | Coche ou remplace le niveau du jour |
| DELETE | `/streaks/{id}/checkins/{YYYY-MM-DD}` | | `204` / `404` | Décoche |

## Google et agenda

| Méthode | Route | Corps | Réponse | Rôle |
|---|---|---|---|---|
| GET | `/google/status` | | `GoogleStatusOut` | `configured` (clés présentes), `connected`, `reconnect_required` (autorisation Google expirée ou retirée), `tasks_enabled` (Google Tasks autorisé), e-mail, dernière synchro, `pending_sync` (streaks et tâches à synchroniser) |
| GET | `/google/connect` | | `{"url"}` | URL d'autorisation Google (pose un `state` en session) ; 400 si non configuré |
| GET | `/google/callback?code&state` | | redirection | Retour de Google → `APP_URL/taches/agenda?google=connected\|refused\|bad_state\|error` |
| POST | `/google/disconnect` | | `204` | Oublie le compte et les identifiants d'événements |
| POST | `/agenda/sync?force=false` | | `SyncOut` | Pousse les plannings (`created`, `updated`, `deleted`, `unchanged`, `errors[]`) et les tâches (`tasks` : `pushed`, `removed`, `checked`, `errors[]` ; `null` sans l'autorisation Google Tasks). `force` réécrit tout ; 409 si l'autorisation Google a expiré |
| GET | `/agenda/events?start&end` | | `AgendaOut` | Événements de tous les calendriers visibles entre `start` (inclus) et `end` (exclu, 62 jours max) ; 409 si l'autorisation Google a expiré |

`StreakIn` accepte `contract_id` à la création (rattache le streak au contrat) ; `StreakOut`
porte `contract` (`{id, title, emoji}` ou `null`). Archiver ou supprimer un streak qui est
un engagement d'un contrat signé et en cours répond 400.

`StreakIn` / `StreakOut` portent aussi le planning : `schedule_weekdays` (0 = lundi … 6 = dimanche),
`schedule_time` (`"HH:MM:SS"` ou null), `schedule_duration`, `reminder_minutes`, et en sortie
`has_schedule`, `needs_sync`, `google_event_id`, `google_synced_at`. Voir docs/AGENDA.md.

## Tâches

Règles : docs/TASKS.md.

| Méthode | Route | Corps | Réponse | Rôle |
|---|---|---|---|---|
| GET | `/tasks?done=false&contract_id=` | | `TaskOut[]` | Tâches ouvertes ; `done=true` : les cent dernières terminées |
| POST | `/tasks` | `TaskIn` | `201 TaskOut` | Crée une tâche ; seul `title` est obligatoire |
| PATCH | `/tasks/{id}` | `TaskPatch` | `TaskOut` | Modifie ; `done` coche ou rouvre ; `due_date: null` retire la date |
| DELETE | `/tasks/{id}` | | `204` | Supprime |

`TaskOut` porte les champs calculés : `urgent`, `quadrant` (`do`, `plan`, `quick`, `later`),
`days` (jours jusqu'à la date), `today` (à montrer sur la page Aujourd'hui), `in_google`,
`needs_sync`.

## Contrats

Règles et états : docs/CONTRACTS.md. Toutes les routes d'action renvoient `ContractDetailOut`
(le contrat, sa tentative en cours, ses tentatives, son journal, ses prolongements, et
`actions` : ce qui est permis maintenant). Une règle violée répond `400 {"detail"}`.

| Méthode | Route | Corps | Réponse | Rôle |
|---|---|---|---|---|
| GET | `/contracts?archived=false` | | `ContractOut[]` | Liste avec état, avancement et streaks rattachés |
| POST | `/contracts` | `ContractIn` | `201 ContractDetailOut` | Crée un brouillon ; `parent_id` en fait un prolongement |
| GET | `/contracts/today` | | `AlertOut[]` | Ce que les contrats demandent aujourd'hui |
| GET | `/contracts/{id}` | | `ContractDetailOut` | Détail |
| PATCH | `/contracts/{id}` | `ContractPatch` | `ContractDetailOut` | Titre et emoji : toujours ; le reste en brouillon ou sur un atemporel |
| DELETE | `/contracts/{id}` | | `204` | Brouillon jamais signé seulement |
| POST | `/contracts/{id}/sign` | `{"signature"}` | `ContractDetailOut` | Signe la tentative en cours |
| POST | `/contracts/{id}/amendments` | `{"reason", …termes modifiés}` | `ContractDetailOut` | Avenant : `objective`, `level_base`, `level_ambitious`, `level_eldorado`, `reward`, `end_date` |
| POST | `/contracts/{id}/assessment` | `{"result": "success"\|"partial"\|"failure", "text"}` | `ContractDetailOut` | Bilan au terme |
| POST | `/contracts/{id}/relaunch` | | `ContractDetailOut` | Ouvre la tentative suivante en brouillon |
| POST | `/contracts/{id}/archive` | `{"note": ""}` | `ContractDetailOut` | Archive (note obligatoire pour un atemporel) |
| POST | `/contracts/{id}/unarchive` | | `ContractDetailOut` | Atemporel ou brouillon de relance |
| POST | `/contracts/{id}/review` | `{"next_review", "note": ""}` | `ContractDetailOut` | Revue d'un atemporel |
| POST | `/contracts/{id}/milestones` | `{"title", "due_date": null}` | `ContractDetailOut` | Ajoute un jalon |
| PATCH | `/contracts/{id}/milestones/{mid}` | `{"title"?, "due_date"?, "done"?}` | `ContractDetailOut` | Modifie, coche ou rouvre |
| DELETE | `/contracts/{id}/milestones/{mid}` | | `ContractDetailOut` | Retire un jalon |
| POST | `/contracts/{id}/journal` | `{"text", "day": null}` | `ContractDetailOut` | Note manuelle |
| DELETE | `/contracts/{id}/journal/{eid}` | | `ContractDetailOut` | Supprime une note manuelle |
| POST | `/contracts/{id}/streaks/{sid}` | | `ContractDetailOut` | Rattache un streak |
| POST | `/contracts/{id}/streaks/{sid}/detach` | `{"reason": ""}` | `ContractDetailOut` | Retire un engagement (motif obligatoire si le contrat est signé et en cours) |

## Schémas

`StreakIn`

```json
{
  "name": "Sport", "description": "", "emoji": "🏃", "color": "#2563eb",
  "period": "day", "required_count": 1,
  "full_label": "Séance prévue", "simplified_label": "30 min de sport",
  "minimum_label": "15 min à la maison", "start_date": "2026-11-16"
}
```

`StreakOut` = `StreakIn` + `id`, `archived`, `created_at`, `stats` :

```json
"stats": {
  "current_streak": 4, "best_streak": 6, "total_checkins": 13,
  "periods_done": 14, "periods_validated": 12, "completion_rate": 0.857,
  "level_counts": {"1": 4, "2": 5, "3": 4},
  "current_period": {"start": "2026-11-16", "end": "2026-11-16", "count": 1,
                     "required": 1, "validated": true, "level": 2, "is_current": true},
  "last_checkin": "2026-11-16", "today_level": 2,
  "days_left_in_period": 0, "at_risk": false,
  "today_status": "done"
}
```

## Exemples

```bash
curl -X POST localhost:8010/api/streaks -H 'content-type: application/json' \
  -d '{"name":"Sport","period":"day","full_label":"Séance prévue","simplified_label":"30 min","minimum_label":"15 min"}'

curl -X PUT localhost:8010/api/streaks/1/checkins/2026-11-16 -H 'content-type: application/json' -d '{"level":2}'

curl localhost:8010/api/streaks/1/history?periods=4
```

## Entraînement

Règles : docs/TRAINING.md. `BriefIn` = les réponses de l'assistant.

| Méthode | Route | Corps | Réponse | Rôle |
|---|---|---|---|---|
| GET | `/training/defaults` | | `BriefOut` | Réponses proposées par l'assistant |
| POST | `/training/preview` | `BriefIn` | `PreviewOut` | Plan construit, dossards retenus (`marks`), contrôles (`goal` : un objectif, pas une règle) et conseils ; n'écrit rien, même avec un plan en cours. 400 si le plan est impossible |
| GET | `/training/current` | | `{"plan": PlanDetailOut \| null}` | Plan en cours, semaines et séances ; ajoute les semaines à venir qui manquent |
| GET | `/training/today` | | `TodayOut` | Séances du jour et séances sans réponse des sept derniers jours |
| GET | `/training/season` | | `{"weeks": SeasonWeekOut[]}` | Douze mois ; `number` vide : semaine projetée, rien n'est écrit |
| GET | `/training/proposals` | | `{"proposals": ProposalOut[]}` | Semaines détaillées à mettre à jour, avec avant et après ; n'écrit rien |
| POST | `/training/proposals` | `{"choices": [{"monday", "signature", "accept"}]}` | `{"proposals"}` | Prend ou écarte, tout ou rien ; 400 si une proposition a changé |
| GET | `/training/special/{lundi}` | | `SpecialOut` | Ce qui manque cette semaine, et le temps d'habitude |
| POST | `/training/special/{lundi}/preview` | `{"out", "minutes", "drop"}` | `SpecialPreviewOut` | Avant et après ; n'écrit rien |
| PUT | `/training/special/{lundi}` | idem + `"signature"` | `SpecialOut` | Met la semaine à part ; 400 si elle a changé depuis l'aperçu |
| DELETE | `/training/special/{lundi}` | | `204` | Rend la semaine d'origine, pour les jours qui restent |
| GET | `/training/week/refresh` | | `RefreshOut` | La fin de la semaine en cours refaite avec les réglages du moment, avant et après, `unchanged` si rien ne change ; n'écrit rien |
| POST | `/training/week/refresh` | `{"signature"}` | `204` | Écrit cette fin de semaine ; 400 si elle a changé depuis l'aperçu |
| GET | `/training/plans/{id}/settings` | | `SettingsOut` | Réglages d'un plan continu ; `notes` : créneaux fixes qui dépassent le volume déclaré. Un créneau : `sport`, `label`, `minutes`, `time`, `hard`, `kind` (`""` déduit, `easy`, `quality`, `long`), `content` (`club`, `bank`) |
| PUT | `/training/plans/{id}/settings` | `SettingsIn` | `SettingsOut` | Pour les semaines pas encore détaillées |
| POST | `/training/plans/{id}/convert` | `{"restart"}` | `PlanDetailOut` | Ancien plan → continu ; `restart` : nouvelles règles dès lundi prochain |
| GET | `/training/plans?archived=false` | | `PlanOut[]` | Plans en cours ou archivés |
| POST | `/training/plans` | `BriefIn` | `201 PlanDetailOut` | Construit et enregistre ; 400 si un plan est en cours |
| GET | `/training/plans/{id}` | | `PlanDetailOut` | Un plan |
| PATCH | `/training/plans/{id}` | `PlanPatch` | `PlanDetailOut` | Titre, objectif, `streak_id`, `contract_id`, `archived` |
| DELETE | `/training/plans/{id}` | | `204` | Seulement si rien n'a été validé |
| POST | `/training/plans/{id}/sessions` | `SessionIn` | `201 SessionOut` | Ajoute une séance |
| PATCH | `/training/sessions/{id}` | `SessionPatch` | `SessionOut` | Modifie ; `date` déplace ; `blocks` réécrit la séance en étapes (durée et texte déduits). 400 si la séance est traitée |
| POST | `/training/sessions/{id}/result` | `{"result", "note"?}` | `SessionOut` | `done`, `adapted`, `minimum`, `skipped`, ou `todo` pour annuler ; met le streak d'accord |
| DELETE | `/training/sessions/{id}` | | `204` | Retire une séance à faire |
| GET | `/training/sessions/{id}/options` | | `SwapOptionOut[]` | Séances de la banque du même sport ; `fits` : tient dans la durée prévue |
| POST | `/training/sessions/{id}/swap` | `{"key"?}` | `SessionOut` | Remplace par une copie de la banque ; sans clé, une autre proposition équivalente |
| GET | `/training/sessions/{id}/template` | | `TemplateIn` | La séance, prête à entrer dans la banque |
| GET | `/training/sessions/{id}/watch` | | `WatchOut` | La séance telle que la montre la verra (étapes, cibles, alertes) |
| POST | `/training/sessions/{id}/preview` | `{"role", "blocks"}` | `SessionPreviewOut` | Durée, difficulté, texte et montre d'étapes en cours d'écriture ; n'écrit rien |
| GET | `/training/garmin-exercises` | | `GarminExercisesOut` | Catalogue d'exercices de renfo Garmin, en français |
| GET | `/training/templates` | | `LibraryOut` | Banque, types vides, intensités, matériel, repères |
| POST | `/training/templates` | `TemplateIn` | `201 TemplateOut` | Ajoute une séance |
| POST | `/training/templates/preview` | `TemplateIn` | `TemplateOut` | Ce qui se déduit des blocs ; n'écrit rien |
| PUT | `/training/templates/{key}` | `TemplateIn` | `TemplateOut` | Modifie, séance d'origine comprise (`m12` : une des miennes) |
| PATCH | `/training/templates/{key}` | `{"usage"?, "favorite"?}` | `TemplateOut` | Sans toucher au contenu |
| DELETE | `/training/templates/{key}` | | `204` | Supprime une des miennes, rétablit une séance d'origine |
| POST | `/training/templates/import/preview` | `{"text", "sport", "per_line"}` | `ImportDraftOut[]` | Ce que l'app comprend ; n'écrit rien |
| POST | `/training/templates/import` | `{"templates": TemplateIn[]}` | `201 TemplateOut[]` | Toutes ou aucune |
| GET | `/training/races` | | `{"races": RaceOut[], "forms": RaceFormOut[]}` | Dossards par date, formats et leurs distances |
| POST | `/training/races` | `RaceIn` | `201 RaceOut` | Ajoute ; 400 si un autre principal est trop proche (récupération du premier puis 8 semaines). Disciplines `road`, `trail`, `tri`, `swimrun` (`swim_m`, `run_km`, `elevation`, `sections`) |
| POST | `/training/races/preview?race_id=` | `RaceIn` | `RacePreviewOut` | Poids, conflit, alertes ; n'écrit rien. `race_id` : le dossard en cours de modification |
| PUT | `/training/races/{id}` | `RaceIn` | `RaceOut` | Modifie |
| DELETE | `/training/races/{id}` | | `204` | Supprime |
| PUT | `/training/benchmarks` | `BenchmarksIn` | `BenchmarksIn` | Repères : 10 km, 400 m, FTP |
