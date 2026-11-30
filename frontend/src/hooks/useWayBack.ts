/** Retour d'une page de la banque : là d'où l'on vient (la banque avec ses filtres, ou la semaine). */

import { useLocation } from "react-router-dom";

export function useWayBack(): string {
  // `state` est posé par le lien (`<Link state={{ back }}>`), mais son type est inconnu : on vérifie.
  const { state } = useLocation();
  return state && typeof state === "object" && "back" in state && typeof state.back === "string" ? state.back : "/entrainement/banque";
}
