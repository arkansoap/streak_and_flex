# Modèle de données et règles du streak

## Tables

### `streaks_streak`

| Champ | Type | Rôle |
|---|---|---|
| `name` | varchar(100) | Nom affiché |
| `description` | text | Pourquoi ce streak |
| `emoji`, `color` | varchar | Identité visuelle (couleur hex `#rrggbb`) |
| `period` | `day` \| `week` | Granularité de validation |
| `required_count` | smallint (1–7) | Check-ins nécessaires par période (utile en hebdo : « 2 fois par semaine ») |
| `full_label`, `simplified_label`, `minimum_label` | varchar(120) | Libellés des niveaux 3, 2, 1 |
| `start_date` | date | Premier jour compté |
| `schedule_weekdays` | json (liste d'entiers) | Jours planifiés, 0 = lundi … 6 = dimanche (hebdo) |
| `schedule_time` | time nullable | Heure du créneau ; vide = journée entière |
| `schedule_duration` | smallint | Durée du créneau en minutes |
| `reminder_minutes` | smallint | Rappel Google, minutes avant |
| `google_event_id` | varchar | Événement récurrent Google lié (vide = jamais synchronisé) |
| `google_synced_at` | timestamp nullable | Dernière synchro réussie ; `updated_at` plus récent ⇒ `needs_sync` |
| `archived_at` | timestamp nullable | Archivé = caché de la liste, historique conservé |
| `created_at`, `updated_at` | timestamp | |

### `streaks_checkin`

| Champ | Type | Rôle |
|---|---|---|
| `streak_id` | FK | |
| `date` | date | Le jour validé — **unique par streak** |
| `level` | smallint | 3 = réel, 2 = simplifié, 1 = minimum |
| `note` | text | Libre |
| `created_at`, `updated_at` | timestamp | |

Un seul check-in par jour : recocher un jour remplace le niveau. Les niveaux sont des
entiers ordonnés pour pouvoir prendre le « meilleur niveau » d'une période (`max`).

### `agenda_googleaccount`

Un seul enregistrement : e-mail, `refresh_token`, `access_token` + expiration, `scopes`
(autorisations accordées), `calendar_id` du calendrier dédié, `tasklist_id` de la liste Google
Tasks dédiée, `reconnect_required`, `last_sync_at`, `last_sync_summary` (json). Voir docs/AGENDA.md.

### Contrats

Règles : docs/CONTRACTS.md.

| Table | Champs | Rôle |
|---|---|---|
| `contracts_contract` | `kind` (`objective`, `seasonal`, `habit`, `timeless`), `title`, `emoji`, `why`, `means`, `parent_id`, `next_review`, `archived_at`, `archive_note` | L'engagement lui-même ; `parent_id` relie un prolongement à son contrat d'origine |
| `contracts_attempt` | `contract_id`, `number`, `objective`, `level_base`, `level_ambitious`, `level_eldorado`, `reward`, `start_date`, `end_date`, `signed_at`, `signature`, `result`, `assessment`, `assessed_at` | Une tentative : les termes, la signature, le bilan. `number` unique par contrat ; la tentative en cours est la dernière |
| `contracts_amendment` | `attempt_id`, `reason`, `changes` (json : `field`, `label`, `before`, `after`) | Avenant |
| `contracts_milestone` | `attempt_id`, `title`, `due_date`, `done_on` | Jalon |
| `contracts_journalentry` | `contract_id`, `date`, `text`, `automatic` | Fiche de suivi |

`streaks_streak.contract_id` (nullable) : le contrat dont le streak est un engagement.

### `tasks_task`

Règles : docs/TASKS.md.

| Champ | Type | Rôle |
|---|---|---|
| `title`, `notes` | varchar(200), text | |
| `contract_id` | FK nullable | Contrat que la tâche fait avancer |
| `important` | bool | Choisi à la main |
| `urgent_flag` | bool | Urgence forcée ; l'urgence réelle se déduit aussi de `due_date` |
| `due_date` | date nullable | Jour où la tâche est à faire |
| `done_at` | timestamp nullable | Cochée |
| `send_to_google`, `google_task_id`, `google_synced_at` | bool, varchar, timestamp | Envoi vers Google Tasks ; `updated_at` plus récent que `google_synced_at` ⇒ `needs_sync` |
| `deleted_at` | timestamp nullable | Supprimée dans l'app, en attente de retrait chez Google |

## Périodes

- **Jour** : la période est le jour.
- **Semaine** : lundi → dimanche (semaine ISO), identique en Python (`weekday()`) et en TS (`mondayOf`).
- « Aujourd'hui » = date locale Europe/Paris (`timezone.localdate()`), jamais UTC.

Les périodes sont énumérées depuis `min(start_date, premier check-in)` jusqu'à la période
courante : un rattrapage antérieur à `start_date` n'est pas perdu.

## Règles (backend/streaks/services.py)

| Règle | Détail |
|---|---|
| Période validée | `nombre de check-ins ≥ required_count`, quel que soit le niveau |
| Streak en cours | nombre de périodes validées consécutives en remontant depuis maintenant. **La période en cours ne casse pas le streak** si elle n'est pas encore validée : on la saute et on compte depuis la précédente. Si la précédente n'est pas validée non plus → 0 |
| Record | plus longue suite de périodes validées consécutives, période courante incluse si validée |
| Taux de réussite | périodes validées / périodes **terminées** (la courante est exclue). `null` tant qu'aucune période n'est terminée |
| `at_risk` | période courante non validée **et** c'est son dernier jour (toujours vrai pour un streak quotidien non coché) |
| `today_level` | niveau coché aujourd'hui, pour les boutons de la carte |
| `today_status` | place du streak dans la journée, pour la page Aujourd'hui. `done` : coché aujourd'hui, ou période déjà validée. `due` : streak quotidien non coché ; hebdo un jour planifié (`schedule_weekdays`) ; hebdo sans marge (il reste autant de check-ins à faire que de jours dans la semaine, aujourd'hui compris). `optional` : hebdo avec de la marge |
| Check-in futur | refusé (400) |
| Check-in sur streak archivé | refusé (400) |

Exemples (streak quotidien, aujourd'hui = J) :

| Check-ins | Streak | Pourquoi |
|---|---|---|
| J-3, J-2, J-1 | 3 | J pas encore coché, pas cassé |
| J-3, J-2, J-1, J | 4 | |
| J-4, J-3, J-1 | 1 | trou en J-2 |
| J-2 | 0 | J-1 manqué, J pas coché |

Toutes ces règles sont couvertes par `backend/streaks/tests/test_services.py`.
