# Entraînement

Un plan dit quoi faire et quand, en natation, vélo et course à pied. Il est **continu** : sans date de
fin, il détaille huit semaines d'avance, en ajoute une chaque lundi, et enchaîne d'une course
principale à la suivante. Valider une séance coche un streak. Le plan n'engage pas, c'est le rôle du
contrat auquel il peut être rattaché : il se modifie librement.

Ce fichier décrit les règles pour le code. L'onglet Guide de l'app les explique à l'utilisateur
(`frontend/src/content/guide-entrainement.md`) : une règle qui change se met à jour aux deux endroits.

## Plan continu

- **Semaines détaillées** : la semaine en cours et les sept suivantes, en base. Ajouter une semaine
  (`services.keep_ahead`, à l'ouverture de l'app) ne touche à aucune autre. Une semaine passée sans
  ouvrir l'app est créée vide.
- **Saison** : douze mois. Au-delà des semaines détaillées, c'est une projection, calculée à chaque
  lecture et jamais écrite : ce que le plan construirait aujourd'hui.
- **Blocs** : chaque course principale ouvre un bloc (base, développement, spécifique, affûtage,
  course), découpé en remontant depuis elle. Puis la récupération (aucune semaine après un léger, 1
  après un moyen, 3 après un gros, 5 après un très gros), puis le bloc suivant. Sans course principale
  à venir, des cycles d'entretien de huit semaines.
- **Reprise** : `Week.state` garde l'état du constructeur après chaque semaine. Construire en une fois
  ou en plusieurs donne le même plan.
- **Charge** : elle se compare à la plus grosse des douze dernières semaines. Quand la suite est
  construite juste après des semaines vécues, elle part de ce qui a été fait (une séance validée suffit
  à juger une semaine : comme prévu 100 %, allégée 70 %, minimum 35 %, sautée 0), sinon du prévu.
- **Réglages** : disponibilités, volume, envies, modifiables à tout moment. Comme les dossards, ils
  s'appliquent aux semaines pas encore détaillées ; pour les autres, l'app propose (voir plus bas).
- **Retouches** : `Session.touched` marque ce qui est ajouté, déplacé ou modifié à la main.

### Propositions

L'app n'écrit jamais sur une semaine existante sans accord (`training/proposals.py`). Elle reconstruit
les semaines détaillées à partir du lundi suivant, et propose celles qui seraient différentes, avec
avant et après. On choisit semaine par semaine.

- **Quand** : un dossard ou un réglage a changé (`Week.inputs` garde leurs empreintes), ou ce qui a été
  fait. Dans ce dernier cas, un petit écart n'est pas proposé : il faut une phase, une course, deux
  séances ou plus de 10 % de durée (25 min au moins) de différence.
- **Ce qui a été fait** : le niveau ne redescend que si la meilleure des quatre dernières semaines
  ordinaires est nettement sous la charge supposée (13 %). Une semaine ratée parmi d'autres n'y suffit
  pas ; sans aucune validation, rien ne redescend.
- **Jamais concernés** : le passé, la semaine en cours, les séances validées ou retouchées. La nouvelle
  version garde ces dernières, chacune à la place de son équivalente. Si une règle ne tient plus à cause
  d'elles, c'est signalé.
- **Décision** : elle porte l'empreinte de ce qui a été vu ; si la proposition a changé entre-temps, rien
  n'est écrit. Une proposition écartée (`Week.declined`) ne revient que si elle change, et les semaines
  suivantes se calculent d'après celle qui est gardée.

### Semaine à part

Pas de vélo, pas de piscine, pas de chaussures, ou moins de temps (`training/special.py`) : toute la
semaine ou certains jours. L'aperçu montre avant et après ; rien n'est écrit avant « Appliquer ».

| Il manque | À la place |
|---|---|
| Vélo ou natation | Les trois quarts du temps libéré en footings, le quart dans l'autre sport. Sans natation, un renfo de plus |
| Vélo et natation | Les trois quarts du temps libéré en footings, un renfo de plus |
| Course à pied | Qualité et sortie longue à vélo (durée × 1,5), la moitié du reste en natation |
| Course à pied et un autre | Deux séances de plus dans le sport qui reste, un renfo de plus |
| Du temps | Moins de séances : les dures et la longue d'abord |

- **Footings de remplacement** : un par jour, une heure au plus, jamais durs, hors de la règle des
  +10 %. La sortie longue et la qualité prévues ne grandissent pas. Un enchaînement demande ses deux
  sports.
- **À l'affûtage, en récupération et autour d'un gros dossard**, rien ne remplace.
- **Semaine en cours** : seuls les jours qui restent changent. C'est la seule exception à « l'app ne
  touche pas à la semaine en cours », et elle vient d'une demande.
- **Séances validées ou retouchées** : elles restent et gardent leur place. Si leur sport manque, l'app
  demande lesquelles retirer.
- **Dossard** dans un sport absent : il reste, et c'est dit.
- **Annuler** rend la semaine d'origine pour les jours qui restent, séances retirées comprises, sauf là
  où une séance a été validée ou retouchée entre-temps.
- **À l'avance** : une semaine pas encore détaillée peut déjà être à part (depuis la Saison).
- **Autour** : elle ne reçoit pas de proposition, ne sert pas de référence de charge, ne fait pas
  redescendre le plan, et l'objectif par sport ignore les sports absents. Rien ne se rattrape ensuite ;
  la progression reprend où elle en était, une marche sautée au plus.

### Recalculer la fin de semaine

Après un changement de réglages (un créneau fixe ajouté, du temps en plus ou en moins), le bouton de
la semaine en cours refait les jours qui restent avec les réglages du moment (`special.refresh_*`).
L'aperçu montre avant et après, ou dit qu'il n'y a rien à changer ; rien n'est écrit avant
« Appliquer », et rien si la semaine a changé depuis l'aperçu. Comme une semaine à part sans rien
qui manque : le passé et les séances validées ou retouchées restent, la sortie longue et la qualité
prévues ne grandissent pas. La semaine ne devient pas « à part ». Les semaines suivantes, elles,
reçoivent des propositions.

Un plan d'avant, avec une date de fin, reste lisible et se convertit depuis la Saison : soit les
nouvelles règles dès le lundi suivant, soit les huit semaines prévues sont gardées. Le passé, la semaine
en cours et toute semaine où une séance est validée ou retouchée ne changent pas.

## L'assistant

Quatre étapes de réponses, puis un aperçu complet. Rien n'est enregistré avant « Créer ce plan ». Si
un plan est en cours, l'assistant sert à simuler : il montre l'aperçu et ne crée rien.

| Étape | Ce qu'on donne |
|---|---|
| Dossards | Lundi de départ. Les dossards comptent d'office ; les envisagés seulement dans l'aperçu, si on coche la case |
| Semaine | Jour de récupération ; par jour : temps disponible, nombre de séances au plus (facultatif), créneaux fixes (club : sport, nom, heure, durée, type, contenu). Les streaks hebdomadaires planifiés sont rappelés |
| Niveau | Volume actuel par sport ; chrono récent sur 10 km, d'où viennent les allures |
| Envies | Sport à renforcer, courses à pied d'une semaine de base (5 par défaut), renfo, sorties longues en trail une semaine sur deux ; streak coché, contrat servi |

La construction ne dépend que des réponses et des dossards : l'aperçu et le plan créé sont
identiques. L'aperçu va jusqu'à la dernière course principale des douze mois, seize semaines au moins.

## Règles de construction

| Règle | Détail |
|---|---|
| Nombre de séances | De 3 à 15, selon le volume de la semaine (tableau plus bas). Deux de plus par semaine au maximum. Jamais de limite par jour, sauf celle qu'on fixe |
| 2 natations, 2 vélos, 5 courses à pied | Un objectif : tenu dès que le volume et le temps le permettent, signalé sinon. Cinq est un réglage (3 à 6) ; une de moins les semaines allégées et à l'affûtage, sans descendre sous trois. Suspendu la semaine de la course principale, pendant sa récupération, et autour des gros et très gros dossards. Vers un swimrun principal, le vélo n'est plus un objectif |
| Part de la course à pied | 60 % du temps au moins (50 % vers un swimrun), hors triathlon : prise sur ce que le vélo et la natation ont au-delà de leur minimum. Le total ne change pas |
| Vers un swimrun | Course à pied et natation mènent ; le vélo garde une sortie souple de 45 min au plus, le reste de son temps passe à la natation. Sortie longue en trail, côtes, nage longue en pull et plaquettes, eau libre, enchaînements nage et course |
| Allure course | En phase spécifique d'un 10 km, d'un semi, d'un marathon ou d'un ultra sur route, une séance au moins par semaine (hors semaine allégée) travaille l'allure course : de 20 à 60 min du début à la fin de la phase pour un marathon (15 à 40 pour un semi, 10 à 25 pour un 10 km), aux trois quarts au moins. Pour un marathon, la sortie longue la porte ; quand elle part en trail (dossard secondaire, case trail), la qualité la prend et reste tournée vers le marathon. L'allure marathon prédite compte avec l'allure visée ; les descentes ne comptent pas |
| Créneaux fixes | Un créneau remplace la séance de son type : facile, qualité ou sortie longue, choisi ou déduit de la durée (sortie longue dès 1 h 30 à pied, 2 h à vélo ; l'ancienne case « dure » vaut qualité). Une natation et un renfo restent faciles. Contenu : « le club décide », ou une séance de la banque de son type, à sa durée. Son temps est pris sur celui de son sport ; si les créneaux d'un sport dépassent son volume déclaré, les réglages et l'aperçu le disent. Pas de week-end choc une semaine qui a une sortie longue en créneau |
| Séances dures | Jamais deux le même jour, jamais deux jours de suite, ni la veille ou le lendemain d'une course, trois jours durs au plus. Un créneau fixe dur collé à une course est pris en souplesse |
| Même jour | Deux sports différents ; deux courses à pied seulement les semaines de 10 h et plus |
| Récupération | Un jour par semaine au moins. Tout jour sans séance en reçoit une, de 15 à 30 min |
| Charge | +10 % au plus par rapport à la plus grosse semaine déjà faite, la première semaine par rapport au volume actuel ; le renfo n'entre pas dans la charge ; une semaine allégée sur quatre, sauf juste avant l'affûtage, et jamais deux de suite |
| Sortie longue | Marathon et plus : 10 min de plus par semaine de charge, jusqu'à 2 h 30 (3 h en swimrun, 4 h en trail, 6 h en ultra), 58 % de la course à pied au plus, et là où la journée le permet |
| Durées minimales | Sortie longue 45 min, qualité 40, footing 25, vélo long 60, vélo 30 à 40, natation 30, renfo 20. Pour tenir la charge : les séances faciles raccourcissent jusqu'à leur minimum, puis un vélo ou une natation facile est retiré (un footing seulement au-delà des courses à pied voulues, jamais la seule séance d'un sport), puis la sortie longue et la qualité raccourcissent jusqu'à leur minimum, et en dernier recours une séance descend aux trois quarts de son minimum, 20 min au moins |
| Phases | Base, développement, spécifique, affûtage, en remontant depuis la course principale |
| Semaine de course | Trois rappels courts (cinq en triathlon), rien d'autre |
| Envies | Passent après l'essentiel ; l'aperçu dit ce qui n'a pas tenu. Le renfo demandé garde sa place dans une semaine pleine |

| Volume de la semaine | Séances (hors renfo) |
|---|---|
| moins de 3 h | 3 à 4 |
| 3 h à 4 h 30 | 5 à 6 |
| 4 h 30 à 7 h | 7 à 9 |
| 7 à 10 h | 9 à 11 |
| 10 à 14 h | 11 à 13 |
| plus de 14 h | 13 à 15 |

Une séance de plus n'est ajoutée que si le volume de son sport la remplit. Quand la place manque, les
moins utiles à l'objectif sont laissées de côté. Seules des réponses sans aucun jour ouvert ou sans
volume sont refusées.

### Autour d'un dossard secondaire

| Poids | Préparation | Avant | Après |
|---|---|---|---|
| Léger | aucune | veille calme ; il remplace la sortie longue | lendemain calme |
| Moyen | 3 semaines : sortie longue adaptée une fois sur deux | 4 jours à 50 % | 2 jours de repos, 5 jours à 70 %, sans séance dure |
| Gros | 6 semaines : sortie longue et une qualité adaptées | 7 jours à 75 %, 7 jours à 50 % | 3 jours de repos, puis 40 %, 70 %, 85 % ; rien de dur pendant 21 jours |
| Très gros | 12 semaines : pareil | 7 jours à 70 %, 7 jours à 45 % | 3 jours de repos, une semaine sans courir, puis 30, 50, 70, 85 % ; rien de dur pendant 35 jours |

- La récupération après une course principale suit les mêmes chiffres.
- La récupération passe avant l'affûtage du principal, qui passe avant la préparation d'un secondaire.
- Reprise après un gros ou un très gros : la première semaine reste sous 90 % de la plus grosse.
- Un triathlon remplace aussi le vélo long et une natation de sa semaine ; un swimrun, une natation.
- **Week-ends chocs** (samedi et dimanche longs, le second facile) : un pour un gros dossard, trois pour
  un très gros, si un maximum d'heures y est fixé. Deux semaines entre deux, le dernier trois semaines
  avant la course, une semaine allégée après chacun. Le premier jour ne dépasse ni 1,5 fois la plus
  longue sortie faite, ni 1,25 fois le choc précédent.

Si un plan ne tient pas une règle, c'est un défaut : `training/checks.py` les revérifie toutes sans
partager de code avec le constructeur (il a sa propre copie des chiffres), dans l'aperçu, dans l'app
après une modification à la main, et dans les tests. Une modification à la main n'est jamais bloquée,
la règle non tenue est seulement signalée.

Ce sont des règles générales : elles ne voient ni la fatigue ni les blessures. Les pourcentages sont
des choix ; l'allègement des gros dossards suit
[MyProCoach](https://support.myprocoach.net/hc/en-us/articles/360019514271).

## Dossards

Les courses prévues ou envisagées (`training/races.py`). Le plan les suit dans les semaines à venir.

| Discipline | Ce qu'on donne |
|---|---|
| Route | 10 km, semi, marathon ou distance libre ; D+ facultatif |
| Trail | Distance et D+ (0 si plat) ; le D+ peut manquer sur un dossard envisagé, le poids est alors estimé sur la distance |
| Triathlon | XS, S, M, half, L, XL ou XXL : les trois distances se remplissent et se corrigent ; D+ vélo facultatif |
| Swimrun | Natation totale (m), course totale (km), D+ (0 si plat ; peut manquer sur un envisagé), nombre de sections pour information |

Formats de triathlon : distances fédérales, sauf le half (1 900 m, 90 km, 21,1 km), absent de leur
liste. Un triathlon type Ironman est le XXL.

**Poids**, déduit et modifiable. Km-effort = distance + D+ / 100 ; en swimrun, course + 4 × natation
(km) + D+ / 100, un kilomètre de nage prenant à peu près le temps de quatre de course (estimation
générale, sans source). Ultra-trail : plus de 100 km, ou au moins 115 km-effort. Un swimrun suit les
seuils de km-effort du tableau, sans la règle des 42 km.

| Poids | Courses | Préparation | Avant | Après (total) |
|---|---|---|---|---|
| Léger | Jusqu'à 15 km-effort ; triathlon XS, S | aucune | 1 jour | 1 jour |
| Moyen | Au-dessus ; triathlon M | 3 semaines | 4 jours | 7 jours |
| Gros | Dès 75 km-effort ou 42 km ; half, L, XL | 6 semaines | 14 jours | 21 jours |
| Très gros | Ultra-trail ; 75 km ou plus sur route ; swimrun dès 75 km-effort ; XXL | 12 semaines | 14 jours | 35 jours |

**Statut** : principal, secondaire ou envisagé.

- Entre deux principaux, il faut au moins la récupération du premier (en semaines entières) puis 8
  semaines : 11 semaines après un gros, 13 après un très gros. Plus près, c'est refusé et la fiche
  propose le secondaire. Sous 24 semaines, c'est signalé : le second bloc est court et sa base vient
  du premier. Le plan enchaîne les deux blocs.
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
| Exercice (renfo) | Nom, séries, répétitions ou durée, récupération, poids, exercice du catalogue Garmin |
| Groupe répété | Tours, récupération entre les tours, et les étapes répétées (pas de groupe dans un groupe) |
| Texte libre | Texte, et une durée si elle compte |

Chaque bloc est aussi une étape de séance Garmin (`training/steps.py`) :

- **Type d'étape** : échauffement, effort, récupération, repos, retour au calme, autre.
- **Fin** : la durée ou la distance, ou l'appui sur le bouton tour (la valeur reste l'estimation
  qui compte dans le plan) ; récupération fixe, départ fixe (le nombre est le cycle, nage
  comprise) ou au bouton.
- **Cible**, vide = celle du sport : allure à pied (plage de 2 % autour de l'allure, 1,25 à 1,35
  fois l'allure 10 km en souple ; aucune en côte, descente et lignes droites), puissance à vélo
  (% de FTP de l'intensité ; cadence 50 à 60 en force et 95 à 110 en vélocité en cible
  secondaire), consigne de nage en natation. Au choix : zone cardio (1 à 5, d'après
  l'intensité), allure en natation, cadence seule à vélo, aucune.
- **Natation** : nage (vide = éducatif en éducatifs, battements en battements, crawl sinon) et un
  matériel (vide = pull-buoy en pull, planche en battements).
- **Renfo** : exercice du catalogue Garmin (`data/garmin_exercises.json`, 1 868 paires en
  français), choisi ou déduit du nom (`exercises.NAMES`) ; sans correspondance, le nom va en note.
- Les séances écrites avant les étapes sont converties par `steps.garmin_ready` (migration 0008,
  catalogue, import) : blocs faciles et courts du début = échauffement, dernier = retour au calme
  s'il y a un corps de séance (des lignes droites n'en sont pas un) ; en natation, une précision
  qui parle de dos, de brasse ou de battements donne « nages mélangées », « au choix » donne « au
  choix », un matériel nommé est repris. Un champ déjà rempli n'est jamais touché.
- Une séance du plan se modifie en étapes (sans fourchette) : durée et texte s'en déduisent avec
  les repères du plan. Le texte libre reste possible et efface les étapes.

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
tiennent dans le créneau : d'abord, si la semaine demande de l'allure course, une qui en porte assez ;
puis une qu'on n'a pas faite depuis trois semaines, sur un autre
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
validé peut être supprimé. Les réglages sont dans `Plan.brief`.

## Côté code

- `backend/training/` : `models.py`, `library.py` (chronos), `blocks.py` (blocs, intensités),
  `catalog.py` (séances d'origine), `importer.py` (texte collé), `bank.py` (règles de la banque),
  `races.py` (dossards), `season.py` (ce que les dossards imposent), `layout.py`
  (quelles séances, quels jours), `builder.py` (semaines, durées, contenu), `proposals.py` (mises à jour proposées), `special.py` (semaines à part), `checks.py` (contrôle), `services.py` (règles de suivi), `api.py`.
- Front : `pages/TrainingPages.tsx` (semaine), `SeasonPage.tsx`,
  `PlanSettingsPage.tsx`, `ProposalsPage.tsx`, `SpecialWeekPage.tsx`, `RefreshWeekPage.tsx`, `components/VersionCompare.tsx` (avant et après), `GuidePage.tsx` + `content/guide-entrainement.md` (guide), `components/HelpLink.tsx` et `lib/guide.ts` (liens « ? »),
  `components/PlanSteps.tsx` (réglages), `TrainingBuilderPage.tsx`,
  `TrainingLibraryPage.tsx`, `TemplateFormPage.tsx`, `TemplateImportPage.tsx`, `RacesPage.tsx`,
  `RaceFormPage.tsx`, `components/RaceWeight.tsx`, `lib/races.ts`,
  `components/BlockEditor.tsx`, `TemplateEditor.tsx`, `SessionCard.tsx`, `TodayTraining.tsx`,
  `hooks/useTraining.ts`, `lib/training.ts`, `lib/blocks.ts`.
