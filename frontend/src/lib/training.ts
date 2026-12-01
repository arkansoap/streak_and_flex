/** Vocabulaire de l'entraînement côté interface : sports, phases, types de course, durées. */

import type { CoreSport, Phase, RaceKind, SessionResult, SessionRole, Sport } from "../api/types";
import type { Tone } from "./status";

/** Chaque sport a un emoji ET un nom : l'information ne tient jamais à la couleur seule. */
export const SPORTS = {
  swim: { emoji: "🏊", label: "Natation" },
  bike: { emoji: "🚴", label: "Vélo" },
  run: { emoji: "🏃", label: "Course à pied" },
  strength: { emoji: "💪", label: "Renfo" },
  recovery: { emoji: "🧘", label: "Récupération" },
  race: { emoji: "🏁", label: "Course" },
} as const satisfies Record<Sport, { emoji: string; label: string }>;

export const CORE_SPORTS: readonly CoreSport[] = ["swim", "bike", "run"];

/** Objectif hebdomadaire 2/2/3 : rappelé à l'écran, calculé et vérifié par le serveur. */
export const MINIMUMS: Record<CoreSport, number> = { swim: 2, bike: 2, run: 3 };

export const PHASES = {
  base: "Base",
  develop: "Développement",
  specific: "Spécifique",
  taper: "Affûtage",
  race: "Semaine de course",
  recover: "Récupération",
} as const satisfies Record<Phase, string>;

export const RACE_KINDS = [
  { kind: "run10", label: "10 km" },
  { kind: "half", label: "Semi-marathon" },
  { kind: "marathon", label: "Marathon" },
  { kind: "long_road", label: "Ultra sur route" },
  { kind: "trail", label: "Trail" },
  { kind: "ultra", label: "Ultra-trail" },
  { kind: "tri_xs", label: "Triathlon XS" },
  { kind: "tri_s", label: "Triathlon S" },
  { kind: "tri_m", label: "Triathlon M" },
  { kind: "tri_half", label: "Triathlon half" },
  { kind: "tri_l", label: "Triathlon L" },
  { kind: "tri_xl", label: "Triathlon XL" },
  { kind: "tri_xxl", label: "Triathlon XXL" },
] as const satisfies readonly { kind: RaceKind; label: string }[];

/** Les types de séance qu'on peut ajouter à la main ou mettre dans la banque. */
export const ROLES = [
  { role: "run_long", label: "Sortie longue" },
  { role: "run_quality", label: "Course : qualité" },
  { role: "run_easy", label: "Course : footing" },
  { role: "bike_long", label: "Vélo long" },
  { role: "bike_quality", label: "Vélo : qualité" },
  { role: "bike_easy", label: "Vélo souple" },
  { role: "swim", label: "Natation" },
  { role: "strength", label: "Renfo" },
  { role: "recovery", label: "Récupération" },
] as const satisfies readonly { role: SessionRole; label: string }[];

export const roleLabel = (role: SessionRole) => ROLES.find((r) => r.role === role)?.label ?? "Course";

export const RESULTS = {
  todo: { label: "À faire", tone: "neutral" },
  done: { label: "Faite", tone: "good" },
  adapted: { label: "Allégée", tone: "good" },
  minimum: { label: "Minimum", tone: "good" },
  skipped: { label: "Sautée", tone: "neutral" },
} as const satisfies Record<SessionResult, { label: string; tone: Tone }>;

/** 95 → "1 h 35", 45 → "45 min". */
export function durationText(minutes: number): string {
  const hours = Math.floor(minutes / 60);
  const rest = minutes % 60;
  if (hours === 0) return `${rest} min`;
  return rest === 0 ? `${hours} h` : `${hours} h ${String(rest).padStart(2, "0")}`;
}

export const percent = (rate: number) => `${Math.round(rate * 100)} %`;
