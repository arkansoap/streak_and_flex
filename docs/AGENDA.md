# Agenda Google

La vue se trouve dans l'onglet **Tâches › Agenda**. La même connexion Google sert à envoyer
des tâches dans Google Tasks (docs/TASKS.md).

L'app pousse les créneaux des streaks dans un calendrier dédié de ton compte Google
(`flex_and_streak`, créé automatiquement) et affiche l'ensemble de tes calendriers sur la
vue Agenda, en semaine ou en mois. **La validation se fait uniquement dans l'app** :
Google ne sert qu'aux créneaux et aux rappels.

## Fonctionnement

| Streak | Événement Google |
|---|---|
| Quotidien avec une heure | récurrent tous les jours, à l'heure et pour la durée choisies |
| Quotidien sans heure | aucun événement |
| Hebdo avec des jours et une heure | récurrent chaque semaine ces jours-là, à l'heure choisie |
| Hebdo avec des jours sans heure | récurrent chaque semaine, journée entière |
| Archivé, ou planning retiré | événement supprimé à la synchronisation suivante |

Chaque événement porte un rappel (popup, `reminder_minutes` avant), la description avec
les trois niveaux et un lien vers la page du streak dans l'app, et une propriété privée
`streak_id` qui permet de le reconnaître dans l'agenda (affiché avec 🔥, cliquable vers le streak).

Pour les créneaux, la synchronisation est **à sens unique** : l'app écrit dans son
calendrier, elle ne lit les autres que pour les afficher. Modifier un événement à la main
dans Google sera écrasé à la synchro suivante si le streak a changé ; le supprimer à la main
le fait recréer.

## Synchronisation automatique

La synchronisation avec Google (créneaux des streaks et tâches) part toute seule, déclenchée
par l'app ouverte dans le navigateur (`frontend/src/hooks/useAutoSync.ts`) :

| Déclencheur | Détail |
|---|---|
| Un changement à pousser | Trois secondes après la dernière modification d'un streak planifié ou d'une tâche envoyée chez Google. Des changements rapprochés donnent un seul envoi |
| Ouverture de l'app, retour sur son onglet | Si la dernière synchronisation a plus de cinq minutes, ou s'il reste quelque chose à pousser |
| Tant que l'app est visible | Vérification chaque minute, avec la même condition |

Rien ne part quand Google n'est pas connecté ou que l'autorisation a expiré. Après un échec
(Google injoignable, élément refusé), l'app attend deux minutes avant de réessayer et affiche
« Synchro Google en échec » à côté du nom de l'app, avec un lien vers la vue Agenda.
L'app fermée, rien n'est synchronisé : une tâche cochée dans Google est reprise à la
prochaine ouverture.

Le bouton **Synchroniser** de la vue Agenda force une synchronisation à la demande ; son
compteur indique ce qui attend d'être envoyé (`needs_sync` : jamais synchronisé, ou modifié
depuis). **Tout resynchroniser** réécrit tous les événements. Le serveur n'exécute qu'une
synchronisation à la fois (verrou consultatif Postgres dans `agenda/services.py`,
`sync_all`) : deux déclenchements qui se croisent ne créent rien en double.

Sous la grille, un bouton par calendrier permet de le masquer ou de l'afficher. Le filtre
est fait dans le navigateur (l'API renvoie toujours tout) et le choix est mémorisé sur
l'appareil (`localStorage`), pas côté serveur.

## Configuration côté Google (une fois)

1. Ouvrir https://console.cloud.google.com avec ton compte Google **perso** et créer un
   projet (par exemple « streak-and-flex »).
2. **API et services › Bibliothèque** : activer **Google Calendar API** et **Google Tasks API**.
3. **API et services › Écran de consentement OAuth** : type *Externe*, nom de l'app, ton
   adresse en contact. Ajouter les champs d'application
   `https://www.googleapis.com/auth/calendar` et `https://www.googleapis.com/auth/tasks`. Enregistrer.
4. Toujours sur l'écran de consentement : **passer l'app en production** (« Publier l'application »).
   Sans vérification Google tu verras un avertissement « application non validée » à la
   première connexion, c'est attendu ; en restant en mode *Test*, les jetons expirent tous
   les sept jours et il faudrait se reconnecter chaque semaine.
5. **API et services › Identifiants › Créer des identifiants › ID client OAuth**, type
   *Application Web*. URI de redirection autorisés :
   - `http://localhost:5180/api/google/callback` (dev)
   - `https://streak.mondomaine.fr/api/google/callback` (prod)
6. Copier l'ID client et le secret dans `.env` (`GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`),
   vérifier `APP_URL`, redémarrer le backend. En dev, lancer `scripts/dev.sh --google` : sans cette
   option, le script coupe Google pour ne pas écrire dans un vrai agenda pendant les essais.

Puis dans l'app : Tâches › Agenda › « Se connecter avec Google » › accepter. La première
synchronisation part aussitôt et crée le calendrier dédié.

## Autorisation expirée ou retirée

Quand Google refuse le jeton de rafraîchissement (`invalid_grant`), le compte est marqué
`reconnect_required` : la vue Agenda remplace la grille par un panneau « Connexion Google
expirée » avec un bouton **Se reconnecter avec Google**, et l'app ne sollicite plus Google
tant que ce n'est pas fait. Reconnecter le **même** compte conserve le calendrier dédié et
les événements déjà créés (aucun doublon) ; connecter un autre compte repart de zéro.

Causes possibles côté Google :

- l'app OAuth est en mode *Test* : les jetons n'y vivent que sept jours. Vérifier dans la
  console Google Cloud, **Google Auth Platform › Audience** (anciennement « Écran de
  consentement OAuth ») : l'état de publication doit être *En production* (étape 4
  ci-dessus). Se reconnecter après la publication : un jeton délivré en mode *Test*
  garde sa durée de sept jours ;
- l'accès a été retiré dans https://myaccount.google.com/permissions ;
- le jeton n'a pas servi pendant six mois.

## Côté code

- `backend/agenda/google.py` : client REST minimal (OAuth, rafraîchissement du jeton,
  calendriers, événements ; `ReconnectRequired` quand le jeton de rafraîchissement est
  refusé). Pas de SDK Google : dix appels suffisent et ils se testent avec `httpx.MockTransport`.
- `backend/agenda/services.py` : `event_body()` (planning → événement récurrent, règle
  RRULE), `sync_streaks()` (création / mise à jour / suppression, erreurs isolées par
  streak), `fetch_agenda()` (lecture de tous les calendriers visibles).
- `backend/agenda/models.py` : `GoogleAccount`, un seul enregistrement (app mono-utilisateur) :
  jetons, identifiant du calendrier dédié, résumé de la dernière synchro.
- Champs de planning sur `Streak` : `schedule_weekdays`, `schedule_time`,
  `schedule_duration`, `reminder_minutes`, `google_event_id`, `google_synced_at`.
- Front : `pages/AgendaPage.tsx`, `hooks/useAgenda.ts`, `api/agenda.ts`.

## Sécurité

Les jetons Google sont en base, en clair : la base n'est accessible que depuis le réseau
Docker, et l'app exige une connexion. Le `state` OAuth en session
empêche un retour forgé. « Déconnecter » oublie les jetons mais ne révoque pas l'accès
côté Google : pour cela, https://myaccount.google.com/permissions.
