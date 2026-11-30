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

## Dossards

Les courses prévues ou envisagées (`training/races.py`). La construction du plan n'en tient pas
compte : l'assistant a ses propres champs de course.

| Discipline | Ce qu'on donne |
|---|---|
| Route | 10 km, semi, marathon ou distance libre ; D+ facultatif |
| Trail | Distance et D+ (0 si plat) ; le D+ peut manquer sur un dossard envisagé, le poids est alors estimé sur la distance |
| Triathlon | XS, S, M, half, L, XL ou XXL : les trois distances se remplissent et se corrigent ; D+ vélo facultatif |

Formats de triathlon : distances fédérales, sauf le half (1 900 m, 90 km, 21,1 km), absent de leur
liste. Un triathlon type Ironman est le XXL.

**Poids**, déduit et modifiable. Km-effort = distance + D+ / 100. Ultra-trail : plus de 100 km, ou au
moins 115 km-effort.

| Poids | Courses | Préparation | Avant | Après (total) |
|---|---|---|---|---|
| Léger | Jusqu'à 15 km-effort ; triathlon XS, S | aucune | 1 jour | 1 jour |
| Moyen | Au-dessus ; triathlon M | 3 semaines | 4 jours | 7 jours |
| Gros | Dès 75 km-effort ou 42 km ; half, L, XL | 6 semaines | 14 jours | 17 jours |
| Très gros | Ultra-trail ; 75 km ou plus sur route ; XXL | 12 semaines | 14 jours | 35 jours |

**Statut** : principal, secondaire ou envisagé.

- Deux principaux à moins de 24 semaines sont refusés ; la fiche propose le secondaire.
- Deux dossards fermes le même jour sont refusés.
- Signalé sans bloquer : une récupération qui recouvre la course, l'allègement ou la préparation
  d'un autre dossard (la récupération passe avant) ; un très gros dossard secondaire à moins de 12
  semaines d'un principal, avec ce qu'il resterait pour le préparer.
- Un dossard envisagé ne gêne aucun autre ; il reçoit ses propres alertes.
- Week-ends chocs : un maximum d'heures par week-end, sur les gros et très gros dossards. Vide, aucun.

Temps visé : `38:00` ou `2h59` sur route jusqu'au marathon ; ailleurs, deux nombres sont toujours des
heures et des minutes (`12h30`, `4:45`).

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

La banque réunit les séances d'origine (`training/catalog.py`) et celles ajoutées dans l'app. Une
séance est une suite de blocs, la même chose pour les trois sports et le renfo :

| Bloc | Contenu |
|---|---|
| Effort continu | Durée ou distance, intensité |
| Répétitions | Nombre, durée ou distance, intensité, récupération, séries éventuelles |
| Exercice (renfo) | Nom, séries, répétitions ou durée, récupération |
| Texte libre | Texte, et une durée si elle compte |

- **Fourchettes** : « 8 à 12 » ou « 40 à 90 min ». Toutes celles d'une séance avancent ensemble ;
  le plan prend la plus grande version qui tient dans la durée visée.
- **Enchaînement** : un bloc peut porter un autre sport que sa séance.
- **Ce qui se déduit des blocs** : durée, distance nagée, difficulté, texte. Une séance est dure
  à partir de 8 min d'effort dur (la moitié du temps à allure modérée à pied compte aussi). Une
  natation n'est jamais dure : c'est la fatigue des jambes qu'on espace. La difficulté peut être
  imposée à la main.
- **Natation** : une séance d'origine a un thème et cinq parties, échauffement (15 à 25 %),
  éducatifs choisis pour le thème, pré-série (battements, pull ou progressif), corps (45 à 60 %)
  et retour au calme. Toutes tiennent dans 30 min à l'allure par défaut. Exceptions : la nage
  continue et l'eau libre, sans pré-série, et la séance test. Le dos et la brasse sont proposés
  en consigne, jamais imposés. Trame inspirée de
  [vvanat.fr](https://vvanat.fr/blog/analyser-une-seance-de-natation/) et d'extraits de
  220 Triathlon et Triathlete ; détail des séries non relu par un entraîneur.
- **Intensité** : en ressenti, ou en allure si le repère du sport est connu (10 km, 400 m nage
  libre, FTP ; « Mes repères »). Trois séances « Test » servent à les trouver.
- **Usage** : proposée dans les plans, à choisir à la main, ou désactivée. Une favorite compte
  moitié moins dans le tour de rôle, donc revient plus souvent.
- **Séance d'origine** : se modifie, se désactive, se rétablit ; ne se supprime pas. Un favori ou
  un usage ne fige pas son contenu, une modification si.
- **Matériel** : une étiquette, qui ne bloque rien.

### Ce que le plan y prend

Parmi les séances du type voulu, ouvertes aux plans, de la bonne phase et de la bonne course, qui
tiennent dans le créneau : d'abord une qu'on n'a pas faite depuis trois semaines, sur un autre
thème que le reste de la semaine, assez longue, et la moins utilisée. Une séance plus courte que le
minimum de son type n'est pas proposée. Une séance dure posée sur un créneau facile n'est prise que
si ni ce jour, ni la veille, ni le lendemain n'est dur. Un type vidé reçoit une séance de base, et
la banque le signale. Le vélo de qualité apparaît en développement et en spécifique, pour un
triathlon ou si le vélo est le sport à renforcer, quand il ne coûte aucune autre séance.

Une séance posée dans un plan est une copie : modifier la banque ne touche aucun plan. Sur une
séance du plan, « Remplacer » propose une autre séance équivalente (jamais plus dure) ou la liste
du même sport ; « Ajouter cette séance à la banque » reprend ses blocs, ou relit son texte.

### Import par collage

Une séance par ligne, ou des séances séparées par une ligne vide. Exemples compris :
`20' EF + 3x3 km AS42 (R=3')`, `2x(10x30"/30") VMA R=3'`, `8 à 12 x 100 pull R=20s`,
`1h45 dont 2x20' AS42`, `Squats 3x15`. Ce qui n'est pas compris reste en texte et est signalé, une
intensité absente est supposée et signalée. Rien n'est enregistré avant validation, et tout l'est
d'un coup ou pas du tout.

## Plans

Un seul plan en cours. Un plan archivé garde ses séances et se reprend. Un plan où rien n'a été
validé peut être supprimé. Les réponses de l'assistant sont gardées dans `Plan.brief`.

## Côté code

- `backend/training/` : `models.py`, `library.py` (chronos), `blocks.py` (blocs, intensités),
  `catalog.py` (séances d'origine), `importer.py` (texte collé), `bank.py` (règles de la banque),
  `races.py` (dossards), `builder.py` (construction), `checks.py` (contrôle), `services.py` (règles de suivi), `api.py`.
- Front : `pages/TrainingPages.tsx` (semaine, plan), `TrainingBuilderPage.tsx`,
  `TrainingLibraryPage.tsx`, `TemplateFormPage.tsx`, `TemplateImportPage.tsx`, `RacesPage.tsx`,
  `RaceFormPage.tsx`, `components/RaceWeight.tsx`, `lib/races.ts`,
  `components/BlockEditor.tsx`, `TemplateEditor.tsx`, `SessionCard.tsx`, `TodayTraining.tsx`,
  `hooks/useTraining.ts`, `lib/training.ts`, `lib/blocks.ts`.
