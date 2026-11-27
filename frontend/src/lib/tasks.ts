/** Vocabulaire de la todo côté interface : cases de la matrice, libellé d'une date, groupes de la liste. */

import type { Task, TaskQuadrant } from "../api/types";
import { formatShort } from "./dates";
import type { Tone } from "./status";

/** Les quatre cases de la matrice d'Eisenhower, dans l'ordre de lecture (et d'empilement au téléphone). */
export const QUADRANTS = [
  { key: "do", title: "Faire", hint: "Important et urgent" },
  { key: "plan", title: "Planifier", hint: "Important, pas urgent" },
  { key: "quick", title: "Expédier", hint: "Urgent, peu important" },
  { key: "later", title: "Plus tard", hint: "Ni urgent ni important" },
] as const satisfies readonly { key: TaskQuadrant; title: string; hint: string }[];

/** Date d'une tâche en clair, avec le ton du badge. Rien si la tâche n'a pas de date. */
export function dueOf(task: Task): { label: string; tone: Tone } | null {
  if (task.due_date === null || task.days === null) return null;
  if (task.done) return { label: formatShort(task.due_date), tone: "neutral" };
  if (task.days < 0) return { label: `en retard de ${-task.days} j`, tone: "warning" };
  if (task.days === 0) return { label: "aujourd'hui", tone: "warning" };
  if (task.days === 1) return { label: "demain", tone: "neutral" };
  return { label: formatShort(task.due_date), tone: "neutral" };
}

export const GROUPS = [
  { key: "late", title: "En retard" },
  { key: "today", title: "Aujourd'hui" },
  { key: "upcoming", title: "À venir" },
  { key: "undated", title: "Sans date" },
] as const;

/** `(typeof GROUPS)[number]["key"]` : l'union des clés du tableau, "late" | "today" | … */
export type TaskGroup = (typeof GROUPS)[number]["key"];

export function groupOf(task: Task): TaskGroup {
  if (task.days === null) return "undated";
  if (task.days < 0) return "late";
  return task.days === 0 ? "today" : "upcoming";
}
