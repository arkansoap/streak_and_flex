/**
 * Vocabulaire des contrats côté interface : libellés des types, des résultats, phrase
 * d'état d'une carte, texte d'une alerte. Fonctions pures, sans React.
 */

import type { Attempt, Contract, ContractAlert, ContractKind, ContractResult } from "../api/types";
import { formatDay } from "./dates";
import type { Tone } from "./status";

export const KINDS = [
  { kind: "objective", label: "Objectif", hint: "Un livrable et une date butoir, avec trois niveaux de réalisation." },
  { kind: "seasonal", label: "Saisonnier", hint: "Des engagements à tenir pendant une période, puis un bilan." },
  { kind: "habit", label: "Habitude", hint: "Une habitude à prendre ou à perdre : 90 jours au moins, portée par un streak." },
  { kind: "timeless", label: "Atemporel", hint: "Un grand chantier sans échéance, revu à date régulière." },
] as const satisfies readonly { kind: ContractKind; label: string; hint: string }[];

export const HABIT_MIN_DAYS = 90;

export function kindLabel(kind: ContractKind): string {
  return KINDS.find((k) => k.kind === kind)?.label ?? kind;
}

export const RESULTS = [
  { result: "success", label: "Réussi", tone: "good", hint: "L'objectif est tenu. Le contrat sera archivé ; tu pourras lui donner un prolongement." },
  { result: "partial", label: "Partiel", tone: "warning", hint: "Une partie est tenue. Tu pourras relancer, archiver ou prolonger." },
  { result: "failure", label: "Échec", tone: "neutral", hint: "L'objectif n'est pas tenu. Tu pourras relancer une tentative ou archiver." },
] as const satisfies readonly { result: ContractResult; label: string; tone: Tone; hint: string }[];

export function resultOf(result: ContractResult | "") {
  return RESULTS.find((r) => r.result === result) ?? null;
}

/** « du 16 nov. 2026 au 28 févr. 2027 », « depuis le … », ou rien tant qu'il n'y a pas de date. */
export function periodText(attempt: Attempt): string {
  if (attempt.start_date && attempt.end_date) return `du ${formatDay(attempt.start_date)} au ${formatDay(attempt.end_date)}`;
  if (attempt.end_date) return `jusqu'au ${formatDay(attempt.end_date)}`;
  if (attempt.start_date) return `depuis le ${formatDay(attempt.start_date)}`;
  return "";
}

/** Phrase d'état d'un contrat pour son badge (jamais une couleur seule). */
export function statusOfContract(contract: Contract): { label: string; tone: Tone } {
  const { status, attempt, days_left: left } = contract;
  if (status === "draft") return { label: attempt.number > 1 ? `Tentative ${attempt.number} en préparation` : "Brouillon", tone: "neutral" };
  if (status === "to_assess") return { label: "Bilan à écrire", tone: "warning" };
  if (status === "to_decide") return { label: "Décision à prendre", tone: "warning" };
  if (status === "archived") {
    const result = resultOf(attempt.result);
    return { label: result ? `Archivé · ${result.label.toLowerCase()}` : "Archivé", tone: result?.tone ?? "neutral" };
  }
  if (left === null) return { label: "En cours", tone: "good" };
  if (left === 0) return { label: "Dernier jour", tone: "warning" };
  if (left <= 7) return { label: `Échéance dans ${left} j`, tone: "warning" };
  return { label: `En cours · encore ${left} j`, tone: "good" };
}

function when(days: number | null): string {
  if (days === null) return "";
  if (days === 0) return "aujourd'hui";
  return days < 0 ? `en retard de ${-days} j` : `dans ${days} j`;
}

/** Ce qu'une alerte de contrat demande, en une ligne, pour la page Aujourd'hui. */
export function alertText(alert: ContractAlert): string {
  switch (alert.kind) {
    case "assess":
      return alert.days !== null && alert.days < 0 ? `Bilan à écrire (terme dépassé de ${-alert.days} j)` : "Bilan à écrire";
    case "decide":
      return "Bilan écrit : relancer ou archiver";
    case "review":
      return "Revue à faire";
    case "milestone":
      return `Jalon ${when(alert.days)} : ${alert.text}`;
    case "deadline":
      return alert.days === 0 ? "Dernier jour du contrat" : `Échéance ${when(alert.days)}`;
  }
}
