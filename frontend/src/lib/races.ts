/** Vocabulaire des dossards : disciplines, statuts, poids, et passage d'un dossard à sa fiche. */

import type { Race, RaceDiscipline, RaceForm, RaceInput, RaceStatus, RaceWeight } from "../api/types";
import type { Tone } from "./status";

export const DISCIPLINES = [
  { value: "road", label: "Route", emoji: "🏃" },
  { value: "trail", label: "Trail", emoji: "⛰️" },
  { value: "tri", label: "Triathlon", emoji: "🏊" },
  { value: "swimrun", label: "Swimrun", emoji: "🌊" },
] as const satisfies readonly { value: RaceDiscipline; label: string; emoji: string }[];

export const STATUSES = [
  { value: "main", label: "Principal", hint: "L'objectif autour duquel la saison s'organise" },
  { value: "side", label: "Secondaire", hint: "Couru en chemin, pris en compte selon son poids" },
  { value: "maybe", label: "Envisagé", hint: "Pour simuler : ne gêne aucun autre dossard" },
] as const satisfies readonly { value: RaceStatus; label: string; hint: string }[];

export const WEIGHTS = {
  light: { label: "Léger", tone: "neutral" },
  medium: { label: "Moyen", tone: "neutral" },
  big: { label: "Gros", tone: "warning" },
  huge: { label: "Très gros", tone: "warning" },
} as const satisfies Record<RaceWeight, { label: string; tone: Tone }>;

export const WEIGHT_ORDER: readonly RaceWeight[] = ["light", "medium", "big", "huge"];

/** Les week-ends chocs n'existent qu'autour des gros dossards. */
export const isHeavy = (weight: RaceWeight) => weight === "big" || weight === "huge";

export const statusLabel = (status: RaceStatus) => STATUSES.find((s) => s.value === status)?.label ?? "";
export const emojiOf = (discipline: RaceDiscipline) => DISCIPLINES.find((d) => d.value === discipline)?.emoji ?? "🏁";

export const EMPTY_RACE: RaceInput = {
  name: "",
  date: "",
  discipline: "road",
  status: "side",
  form: "run10",
  distance_km: 10,
  elevation: null,
  swim_m: null,
  bike_km: null,
  run_km: null,
  sections: null,
  goal: "",
  weight: "",
  weekend_minutes: null,
  note: "",
};

/** Un dossard lu porte plus de champs que la fiche : on ne garde que ceux qu'elle envoie. */
export function toRaceInput(race: Race): RaceInput {
  const { name, date, discipline, status, form, distance_km, elevation, swim_m, bike_km, run_km, sections, goal, weight, weekend_minutes, note } = race;
  return { name, date, discipline, status, form, distance_km, elevation, swim_m, bike_km, run_km, sections, goal, weight, weekend_minutes, note };
}

/** Changer de discipline ou de format : les distances repartent de celles du format choisi. */
export function withForm(input: RaceInput, form: RaceForm): RaceInput {
  return {
    ...input,
    discipline: form.discipline,
    form: form.form,
    distance_km: form.distance_km,
    swim_m: form.swim_m,
    bike_km: form.bike_km,
    run_km: form.run_km,
  };
}

/** Assez rempli pour demander son avis au serveur : avant, il n'aurait que des refus à rendre. */
export function isReady(input: RaceInput): boolean {
  if (!input.date || !input.form) return false;
  if (input.discipline === "tri") return true;
  if (input.discipline === "swimrun") return Boolean(input.swim_m && input.run_km) && (input.status === "maybe" || input.elevation !== null);
  if (!input.distance_km) return false;
  return input.discipline === "road" || input.status === "maybe" || input.elevation !== null;
}

/** J-12, « Jour J », ou rien pour une course passée. */
export function countdown(daysLeft: number): string {
  if (daysLeft < 0) return "";
  return daysLeft === 0 ? "Jour J" : `J-${daysLeft}`;
}
