# Tâches

La todo de l'app : ce qu'il ne faut pas oublier. Une tâche se fait une fois, à la
différence du streak (un rendez-vous régulier) et du jalon (une étape clé d'un contrat).

L'onglet **Tâches** a trois vues : **Liste** (en retard, aujourd'hui, à venir, sans date,
terminées), **Matrice** (Eisenhower) et **Agenda** (Google Agenda, voir docs/AGENDA.md).
Les tâches du jour sont aussi sur la page Aujourd'hui, celles d'un contrat sur sa page.

## Une tâche

| Champ | Rôle |
|---|---|
| Intitulé | Seul champ demandé à l'ajout rapide |
| Notes | Libres |
| À faire le | Un jour, sans heure |
| Contrat | Facultatif : la tâche apparaît alors sur la page du contrat |
| Important (★) | Choisi à la main |
| Urgent (⚡) | Déduit de la date ; peut être forcé à la main |
| Envoyer dans Google Tasks | La tâche part chez Google à la synchronisation suivante, quelques secondes plus tard |

## Règles (backend/tasks/services.py)

| Règle | Détail |
|---|---|
| Urgente | Non faite, et : urgence forcée, ou date dans les deux jours, ou date passée |
| Matrice | `do` Faire (important et urgent), `plan` Planifier (important), `quick` Expédier (urgent seulement), `later` Plus tard |
| Importance par défaut | À la création, une tâche rattachée à un contrat signé est importante, sauf choix contraire. Rattacher une tâche existante ne change pas son importance |
| Page Aujourd'hui | Toute tâche non faite dont la date est aujourd'hui ou passée, ou dont l'urgence est forcée. L'ajout rapide de cette page date la tâche du jour |
| Suppression | Immédiate ; si la tâche existe chez Google, elle disparaît de l'app et est retirée de Google à la synchronisation suivante |

## Google Tasks (backend/tasks/google_sync.py)

Les tâches cochées « Envoyer dans Google Tasks » vont dans une liste dédiée de Google
Tasks, du même nom que le calendrier dédié (`flex_and_streak`). La synchronisation est
automatique (quelques secondes après un changement, à l'ouverture de l'app, puis toutes les
cinq minutes tant qu'elle est ouverte) ; le bouton **Synchroniser** de la vue Agenda la
force. Déclencheurs et cas d'échec : docs/AGENDA.md.

| Cas à la synchronisation | Effet |
|---|---|
| Tâche à envoyer, inconnue de Google ou supprimée là-bas | Créée dans la liste dédiée |
| Tâche modifiée dans l'app depuis la dernière synchro | Mise à jour chez Google (intitulé, notes, date, coche) |
| Tâche inchangée dans l'app, cochée ou rouverte dans Google | La coche est reprise dans l'app |
| Tâche qui n'est plus à envoyer, ou supprimée dans l'app | Retirée de Google |

L'app est la référence : un intitulé, des notes ou une date modifiés dans Google sont
écrasés à la prochaine modification faite dans l'app. Google ne conserve que le jour d'une
tâche, jamais l'heure.

L'envoi demande que la connexion Google ait accordé l'autorisation Google Tasks
(`tasks_enabled` dans `/google/status`). Une connexion faite avant l'ajout de cette
autorisation ne l'a pas : la vue Agenda propose alors de se reconnecter.

## Côté code

- `backend/tasks/models.py` : `Task`.
- `backend/tasks/services.py` : règles ci-dessus ; `backend/tasks/google_sync.py` : synchronisation.
- `backend/tasks/api.py` : routes `/api/tasks`.
- Front : `pages/TasksPages.tsx` (gabarit de l'onglet, liste, matrice), `components/TaskRow.tsx`
  (ligne, éditeur, ajout rapide), `hooks/useTasks.ts`, `api/tasks.ts`, `lib/tasks.ts`.
