# Contrats

Un contrat est un engagement pris avec soi-même : un objectif, une échéance, une signature.
La page **Contrats** les liste par ce qu'ils demandent (à traiter, en cours, brouillons),
la page d'un contrat porte ses termes, ses engagements, ses jalons et son journal.

## Les quatre types

| Type | Ce que c'est | Particularités |
|---|---|---|
| Objectif | Un livrable et une date butoir | Trois niveaux de réalisation : base (obligatoire pour signer), ambitieux, El Dorado |
| Saisonnier | Des engagements à tenir pendant une période | |
| Habitude | Une habitude à prendre ou à perdre | 90 jours au moins, au moins un streak rattaché pour signer |
| Atemporel | Un grand chantier sans échéance | Pas de terme ni de bilan ; termes modifiables ; date de revue ; archivage réversible |

## Cycle de vie

Les termes d'un contrat (objectif, niveaux, récompense, dates) sont portés par une
**tentative**. Un contrat en a une ou plusieurs.

| État | Sens | Ce qui est possible |
|---|---|---|
| `draft` | Brouillon : rien n'engage | Modifier, signer ; supprimer s'il n'a jamais été signé |
| `active` | Signé, en cours | Avenant ; bilan le dernier jour ; pour un atemporel : modifier, revue, archiver |
| `to_assess` | Terme dépassé, bilan non écrit | Écrire le bilan |
| `to_decide` | Bilan partiel ou en échec | Relancer, archiver ; prolongement si le bilan est partiel |
| `archived` | Archivé | Relancer (bilan partiel ou échec), prolongement (réussi ou partiel), sortir des archives (atemporel, brouillon de relance) |

## Règles (backend/contracts/services.py)

| Règle | Détail |
|---|---|
| Signature | Demande un pourquoi, un objectif, une date de fin à venir (hors atemporel), un nom. Elle verrouille les termes de la tentative |
| Termes verrouillés | Après signature, l'objectif, les niveaux, la récompense et la date de fin ne changent plus que par avenant. Le pourquoi, les moyens et la date de début sont figés jusqu'à la tentative suivante. Le titre et l'emoji restent libres |
| Avenant | Sur un contrat en cours seulement. Motif obligatoire. Peut changer l'objectif, les niveaux, la récompense, la date de fin (jamais dans le passé). Les anciennes valeurs sont conservées dans l'avenant |
| Sortie avant le terme | Un avenant avance la date de fin ; le bilan s'écrit ensuite. Il n'y a pas d'autre sortie |
| Suppression, archivage | Un contrat signé ne se supprime pas. Un contrat en cours ne s'archive pas |
| Bilan | À partir du dernier jour. Texte obligatoire. Résultat : réussi, partiel, échec. Réussi : le contrat est archivé aussitôt |
| Relance | Après un bilan partiel ou en échec, même depuis les archives. Ouvre la tentative suivante en brouillon : termes recopiés et modifiables, dates vides, jalons non atteints repris sans date |
| Prolongement | Nouveau contrat relié au précédent (`parent`). Possible après un bilan réussi ou partiel, ou depuis un atemporel signé |
| Atemporel | Signé sans date de fin, revue fixée à 90 jours si elle est vide. « Revue faite » fixe la suivante. Archivage avec une note obligatoire, réversible |
| Jalons | Ajout, renommage, changement de date, coche et retrait sont libres tant que la tentative n'a pas de bilan. Sur une tentative signée, chaque changement écrit une ligne automatique au journal |
| Journal | Notes manuelles datées (supprimables) et traces automatiques (signature, avenant, jalon, bilan, relance, archivage, revue), non supprimables |
| Engagements | Un streak se rattache à un seul contrat. Rattacher est toujours permis. Retirer un streak d'un contrat signé et en cours est un avenant (motif obligatoire) ; ce streak ne peut alors être ni archivé ni supprimé |

`actions()` renvoie, pour un contrat, la liste des actions permises ; l'interface affiche
ses boutons d'après elle.

## Page Aujourd'hui

`GET /contracts/today` (`alerts()`) renvoie ce que les contrats demandent :

| Alerte | Quand |
|---|---|
| `assess` | Terme dépassé, bilan à écrire |
| `decide` | Bilan partiel ou en échec, décision à prendre |
| `review` | Revue d'un atemporel arrivée à date |
| `milestone` | Jalon non atteint, dû dans les trois jours ou dépassé |
| `deadline` | Échéance dans les sept jours |

## Côté code

- `backend/contracts/models.py` : `Contract`, `Attempt`, `Amendment`, `Milestone`, `JournalEntry`.
- `backend/contracts/services.py` : toutes les règles ci-dessus, testées dans `contracts/tests/`.
- `backend/contracts/api.py` : routes `/api/contracts` ; chaque action renvoie le contrat détaillé.
- `Streak.contract` (backend/streaks/models.py) : le contrat dont le streak est un engagement.
- Front : `pages/ContractsPage.tsx`, `ContractDetailPage.tsx`, `ContractFormPage.tsx`,
  `components/ContractCard.tsx`, `ContractForms.tsx` (signer, avenant, bilan, archiver, revue),
  `ContractSections.tsx` (engagements, jalons, journal), `hooks/useContracts.ts`,
  `api/contracts.ts`, `lib/contracts.ts`.
