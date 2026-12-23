/**
 * Les clés du cache React Query, toutes au même endroit.
 *
 * Une clé identifie une ressource dans le cache (comme un nom de store en Vue). Elles sont
 * hiérarchiques : invalider ["streaks"] rafraîchit aussi ["streaks", 3] et ["streaks", 3,
 * "history"]. Les hooks d'un domaine invalident souvent les clés d'un autre (cocher un
 * streak change la page d'un contrat, une synchronisation change les tâches) : réunir les
 * clés ici évite que les fichiers de hooks s'importent les uns les autres en rond.
 */

export const authKeys = {
  /** Qui est connecté : lue par toute l'app (components/RequireAuth.tsx). */
  me: ["auth", "me"] as const,
};

export const streakKeys = {
  all: ["streaks"] as const,
  list: (archived: boolean) => ["streaks", "list", archived] as const,
  one: (id: number) => ["streaks", id] as const,
  history: (id: number, periods: number) => ["streaks", id, "history", periods] as const,
  checkins: (id: number, from?: string, to?: string) => ["streaks", id, "checkins", from, to] as const,
};

export const contractKeys = {
  all: ["contracts"] as const,
  list: (archived: boolean) => ["contracts", "list", archived] as const,
  one: (id: number) => ["contracts", id] as const,
  alerts: ["contracts", "alerts"] as const,
};

export const taskKeys = {
  all: ["tasks"] as const,
  list: (done: boolean, contractId?: number) => ["tasks", "list", done, contractId ?? null] as const,
};

export const agendaKeys = {
  /** État de la connexion Google, avec le compteur de ce qui reste à synchroniser. */
  status: ["google", "status"] as const,
  /** Racine des événements lus dans Google Agenda. */
  events: ["agenda"] as const,
  range: (start: string, end: string) => ["agenda", start, end] as const,
};

export const trainingKeys = {
  all: ["training"] as const,
  current: ["training", "current"] as const,
  today: ["training", "today"] as const,
  archived: ["training", "archived"] as const,
  one: (id: number) => ["training", "plan", id] as const,
  defaults: ["training", "defaults"] as const,
  library: ["training", "library"] as const,
  templatePreview: (input: unknown) => ["training-preview", input] as const,
  races: ["training", "races"] as const,
  season: ["training", "season"] as const,
  proposals: ["training", "proposals"] as const,
  special: (monday: string) => ["training", "special", monday] as const,
  refresh: ["training", "refresh"] as const,
  specialPreview: (monday: string, input: unknown) => ["training", "special", monday, "preview", input] as const,
  settings: (planId: number) => ["training", "settings", planId] as const,
  racePreview: (id: number | null, input: unknown) => ["training-race-preview", id, input] as const,
  options: (id: number) => ["training", "options", id] as const,
  sessionTemplate: (id: number) => ["training", "session-template", id] as const,
  sessionWatch: (id: number) => ["training", "session-watch", id] as const,
  sessionPreview: (id: number, input: unknown) => ["training-session-preview", id, input] as const,
  garminExercises: ["garmin-exercises"] as const,
};
