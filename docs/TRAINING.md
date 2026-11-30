# Entraînement

Un plan dit quoi faire et quand, en natation, vélo et course à pied. Il se construit avec un
assistant, se suit semaine par semaine, et valider une séance coche un streak. Le plan
n'engage pas, c'est le rôle du contrat auquel il peut être rattaché : il se modifie librement.

## L'assistant

Quatre étapes de réponses, puis un aperçu complet. Rien n'est enregistré avant « Créer ce plan ».

| Étape | Ce qu'on donne |
|---|---|
| Échéances | Course principale (type, date, chrono visé) ou plan d'entretien ; courses secondaires ; lundi de départ |
| Semaine | Jour de récupération ; par jour : nombre de séances, durée maximale, créneaux fixes (club). Les streaks hebdomadaires planifiés sont rappelés |
| Niveau | Volume actuel par sport ; chrono récent sur 10 km, d'où viennent les allures |
| Envies | Sport à renforcer, renfo, sorties longues en trail ; streak coché, contrat servi |

La construction (`training/builder.py`) ne dépend que des réponses : l'aperçu et le plan créé
sont identiques.

## Règles de construction

| Règle | Détail |
|---|---|
| Minimum hebdomadaire | 2 natations, 2 vélos, 3 courses à pied. Suspendu la semaine de la course principale et la suivante |
| Séances dures | Jamais deux le même jour, jamais deux jours de suite, ni la veille ou le lendemain d'une course. Un créneau fixe dur collé à une course est pris en souplesse |
| Doublés | Deux sports différents, dans la durée disponible du jour |
| Récupération | Un jour par semaine au moins. Tout jour sans séance en reçoit une, de 15 à 30 min |
| Charge | +10 % au plus par rapport à la plus grosse semaine déjà faite ; une semaine allégée sur quatre, sauf juste avant l'affûtage |
| Phases | Base, développement, spécifique, affûtage, en remontant depuis la course |
| Course secondaire | Remplace la sortie longue ; un triathlon remplace aussi le vélo long et une natation |
| Semaine de course | Trois rappels courts (cinq en triathlon), rien d'autre |
| Envies | Passent après le reste : laissées de côté si la semaine est trop pleine |

Si le minimum ne tient pas dans les disponibilités, le plan est refusé avec un message qui dit
quoi changer. `training/checks.py` revérifie toutes ces règles sans partager de code avec le
constructeur : dans l'aperçu, dans l'app après une modification à la main, et dans les tests.
Une modification à la main n'est jamais bloquée, la règle non tenue est seulement signalée.

Ce sont des règles générales : elles ne voient ni la fatigue ni les blessures.

## Valider une séance

| Réponse | Niveau du streak |
|---|---|
| Comme prévu (récupération comprise) | 3, objectif réel |
| Version allégée | 2, simplifié |
| Le minimum | 1, minimum |
| Pas faite | aucun |

- Plusieurs séances le même jour : la meilleure compte.
- Une validation peut améliorer la coche du jour, jamais la baisser. L'annuler (recliquer) rend
  la coche d'avant, y compris une coche faite à la main (`DayMark`).
- Une séance à venir ne se valide pas ; une séance traitée ne se modifie ni ne se déplace tant
  que sa validation n'est pas annulée.
- Une séance passée sans réponse reste proposée sept jours sur la page Aujourd'hui. Une
  récupération oubliée ne se rattrape pas.
- Taux de séances tenues : séances faites, quel que soit le niveau, sur séances dues, hors
  récupération.

## Banque de séances

Les séances d'origine sont dans `training/library.py`. Celles ajoutées dans l'app
(`Template`) alternent avec elles au prochain plan construit, si elles tiennent dans le créneau.
Un plan déjà créé ne change pas.

## Plans

Un seul plan en cours. Un plan archivé garde ses séances et se reprend. Un plan où rien n'a été
validé peut être supprimé. Les réponses de l'assistant sont gardées dans `Plan.brief`.

## Côté code

- `backend/training/` : `models.py`, `library.py` (séances, allures), `builder.py`
  (construction), `checks.py` (contrôle), `services.py` (règles de suivi), `api.py`.
- Front : `pages/TrainingPages.tsx` (semaine, plan), `TrainingBuilderPage.tsx`,
  `TrainingLibraryPage.tsx`, `components/SessionCard.tsx`, `TodayTraining.tsx`,
  `hooks/useTraining.ts`, `lib/training.ts`.
