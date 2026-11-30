/** Vocabulaire des blocs de séance, et de quoi en créer un nouveau dans l'éditeur. */

import type { BankSport, Block, BlockKind, BlockUnit, RestUnit, SessionRole, SessionTemplate, TemplateInput, TemplateUsage, Zone } from "../api/types";
import { durationText } from "./training";

export const BANK_SPORTS: readonly BankSport[] = ["run", "bike", "swim", "strength"];

/** Le sport d'un type de séance. `Partial` : récupération et course ne vont pas dans la banque. */
const ROLE_SPORTS: Partial<Record<SessionRole, BankSport>> = {
  run_long: "run",
  run_quality: "run",
  run_easy: "run",
  bike_long: "bike",
  bike_quality: "bike",
  bike_easy: "bike",
  swim: "swim",
  strength: "strength",
};

export const sportOf = (role: SessionRole): BankSport => ROLE_SPORTS[role] ?? "run";
export const isBankRole = (role: SessionRole) => role in ROLE_SPORTS;

export const KIND_LABELS = {
  effort: "Effort continu",
  repeat: "Répétitions",
  exercise: "Exercice",
  text: "Texte libre",
} as const satisfies Record<BlockKind, string>;

export const UNIT_LABELS = { min: "min", s: "s", m: "m", km: "km", reps: "reps" } as const satisfies Record<BlockUnit, string>;
export const EFFORT_UNITS: readonly BlockUnit[] = ["min", "s", "m", "km"];
export const EXERCISE_UNITS: readonly BlockUnit[] = ["reps", "s", "min"];
export const REST_UNITS: readonly RestUnit[] = ["s", "min", "m"];

export const USAGES = [
  { usage: "auto", label: "Proposée dans les plans" },
  { usage: "manual", label: "À choisir à la main" },
  { usage: "off", label: "Désactivée" },
] as const satisfies readonly { usage: TemplateUsage; label: string }[];

export const INTENSITIES = { easy: "facile", moderate: "modérée", hard: "dure" } as const satisfies Record<SessionTemplate["intensity"], string>;

const BLANK: Block = {
  kind: "effort",
  sport: "",
  zone: "",
  value: 10,
  value_max: null,
  unit: "min",
  reps: 1,
  reps_max: null,
  sets: 1,
  rest: 0,
  rest_unit: "s",
  set_rest: 0,
  name: "",
  note: "",
};

/** Un bloc prérempli avec des valeurs plausibles pour le sport : plus vite corrigé que saisi. */
export function newBlock(kind: BlockKind, sport: BankSport, zones: Record<BankSport, Zone[]>): Block {
  const easy = zones[sport][0]?.key ?? "";
  const swim = sport === "swim";
  switch (kind) {
    case "effort":
      return { ...BLANK, kind, zone: easy, value: swim ? 300 : 15, unit: swim ? "m" : "min" };
    case "repeat":
      return swim
        ? { ...BLANK, kind, zone: "steady", value: 100, unit: "m", reps: 8, reps_max: 12, rest: 20 }
        : { ...BLANK, kind, zone: "threshold", value: 6, unit: "min", reps: 3, reps_max: 5, rest: 2, rest_unit: "min" };
    case "exercise":
      return { ...BLANK, kind, value: 12, unit: "reps", reps: 3, rest: 30 };
    case "text":
      return { ...BLANK, kind, value: 0 };
  }
}

/** Une séance neuve commence avec ce que presque toutes ont : échauffement, corps, retour au calme. */
export function starterBlocks(sport: BankSport, zones: Record<BankSport, Zone[]>): Block[] {
  if (sport === "strength") return [newBlock("exercise", sport, zones)];
  const warmup = newBlock("effort", sport, zones);
  const cooldown = { ...warmup, value: sport === "swim" ? 100 : 10 };
  return [warmup, newBlock("repeat", sport, zones), cooldown];
}

export const EMPTY_TEMPLATE: TemplateInput = {
  role: "run_quality",
  title: "",
  blocks: [],
  phases: [],
  races: [],
  gear: [],
  usage: "auto",
  favorite: false,
  hard: null,
};

/** Les seuls champs que l'API attend : une séance lue en porte davantage. */
export function toInput(template: TemplateInput): TemplateInput {
  const { role, title, blocks, phases, races, gear, usage, favorite, hard } = template;
  return { role, title, blocks, phases, races, gear, usage, favorite, hard };
}

/** "45 min", ou "45 min à 1 h 10" pour une fourchette. */
export function durationRange({ min_duration: low, max_duration: high }: Pick<SessionTemplate, "min_duration" | "max_duration">): string {
  return low === high ? durationText(low) : `${durationText(low)} à ${durationText(high)}`;
}

export function metersRange({ min_meters: low, max_meters: high }: Pick<SessionTemplate, "min_meters" | "max_meters">): string {
  if (low === null || high === null) return "";
  const text = (meters: number) => meters.toLocaleString("fr-FR");
  return low === high ? `${text(low)} m` : `${text(low)} à ${text(high)} m`;
}
