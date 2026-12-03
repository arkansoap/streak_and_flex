/**
 * Les adresses des sections du guide de l'entraînement (`content/guide-entrainement.md`).
 *
 * L'identifiant d'une section se déduit de son titre : « Créneaux fixes » → `creneaux-fixes`.
 * Les liens d'aide passent par `GUIDE` plutôt que d'écrire l'identifiant à la main : renommer un
 * titre ne demande alors qu'une ligne à changer ici.
 */

/** « Proposé, à accepter » → `propose-a-accepter` : sans accent, en minuscules, tirets. */
export function guideAnchor(title: string): string {
  return title
    .normalize("NFD") // « é » devient « e » suivi d'un accent séparé…
    .replace(/[̀-ͯ]/g, "") // …qu'on retire ici.
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-|-$/g, "");
}

// `as const` : TypeScript garde les valeurs exactes, et `keyof typeof GUIDE` liste les clés.
export const GUIDE = {
  changes: guideAnchor("Quand mon plan bouge"),
  proposals: guideAnchor("Proposé, à accepter semaine par semaine"),
  slots: guideAnchor("Créneaux fixes"),
  special: guideAnchor("Semaine à part"),
  refresh: guideAnchor("Recalculer la fin de semaine"),
  races: guideAnchor("Les dossards"),
  kinds: guideAnchor("Types de dossards"),
} as const;

export type GuideSection = keyof typeof GUIDE;
