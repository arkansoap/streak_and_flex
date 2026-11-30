/**
 * Types miroir des schémas de l'API (backend/streaks/schemas.py).
 *
 * En TypeScript, un `type` ou une `interface` n'existe qu'à la compilation : il ne
 * reste rien dans le JS final. Ils servent à ce que l'éditeur et `tsc` nous
 * préviennent quand on se trompe de champ. Si le backend change, on change ici.
 */

/** État de la connexion (backend/accounts/schemas.py). `username` est vide si non connecté. */
export interface Me {
  authenticated: boolean;
  username: string;
}

export type Period = "day" | "week";

/** Les trois niveaux, ordonnés : 3 = objectif réel, 1 = minimum. */
export type Level = 1 | 2 | 3;

export interface PeriodStatus {
  start: string;
  end: string;
  count: number;
  required: number;
  validated: boolean;
  level: Level | null;
  is_current: boolean;
}

/**
 * Place d'un streak dans la journée, calculée par le serveur (règle dans
 * backend/streaks/services.py) : attendu aujourd'hui, possible sans être attendu
 * (hebdo avec de la marge), ou déjà fait.
 */
export type TodayStatus = "due" | "optional" | "done";

export interface Stats {
  current_streak: number;
  best_streak: number;
  total_checkins: number;
  periods_done: number;
  periods_validated: number;
  completion_rate: number | null;
  level_counts: Record<string, number>;
  current_period: PeriodStatus | null;
  last_checkin: string | null;
  today_level: Level | null;
  days_left_in_period: number;
  at_risk: boolean;
  today_status: TodayStatus;
}

export interface Streak {
  id: number;
  name: string;
  description: string;
  emoji: string;
  color: string;
  period: Period;
  required_count: number;
  full_label: string;
  simplified_label: string;
  minimum_label: string;
  start_date: string;
  /** Jours planifiés, 0 = lundi … 6 = dimanche (hebdo). Vide en quotidien = tous les jours. */
  schedule_weekdays: number[];
  /** "HH:MM:SS" ou null (journée entière). */
  schedule_time: string | null;
  schedule_duration: number;
  reminder_minutes: number;
  has_schedule: boolean;
  google_event_id: string;
  google_synced_at: string | null;
  needs_sync: boolean;
  archived: boolean;
  /** Le contrat dont ce streak est un engagement, ou null pour un streak libre. */
  contract: ContractRef | null;
  created_at: string;
  stats: Stats;
}

/** Champs calculés par le serveur, jamais envoyés. */
type ServerOnly = "id" | "archived" | "created_at" | "stats" | "start_date" | "has_schedule" | "google_event_id" | "google_synced_at" | "needs_sync" | "contract";

/** Corps envoyé pour créer un streak (POST). `Omit` retire les champs calculés par le serveur. */
export type StreakInput = Omit<Streak, ServerOnly> & {
  start_date: string | null;
  /** À la création seulement : rattache le streak à ce contrat. Ensuite, cela se gère depuis le contrat. */
  contract_id?: number | null;
};

/** PATCH : tous les champs optionnels, plus le bouton d'archivage. */
export type StreakPatch = Partial<StreakInput> & { archived?: boolean };

export interface CheckIn {
  date: string;
  level: Level;
  note: string;
  created_at: string;
  updated_at: string;
}

/* --- Agenda --------------------------------------------------------------- */

export interface GoogleStatus {
  configured: boolean;
  connected: boolean;
  /** Google n'accepte plus l'autorisation : le compte est connu mais il faut repasser par l'écran Google. */
  reconnect_required: boolean;
  email: string;
  calendar_name: string;
  calendar_id: string;
  last_sync_at: string | null;
  last_sync_summary: Partial<SyncResult>;
  /** Ce qui attend le bouton Synchroniser : streaks, et tâches si elles sont autorisées. */
  pending_sync: number;
  /** Vrai si la connexion Google autorise aussi Google Tasks ; sinon il faut se reconnecter. */
  tasks_enabled: boolean;
}

export interface SyncResult {
  created: number;
  updated: number;
  deleted: number;
  unchanged: number;
  errors: string[];
  /** Résumé côté Google Tasks ; null si la connexion ne l'autorise pas. */
  tasks?: { pushed: number; removed: number; checked: number; errors: string[] } | null;
}

export interface AgendaCalendar {
  id: string;
  name: string;
  color: string;
  is_streak_calendar: boolean;
}

export interface AgendaEvent {
  id: string;
  calendar_id: string;
  calendar_name: string;
  color: string;
  title: string;
  /** "YYYY-MM-DD" si journée entière, sinon RFC 3339 avec fuseau. */
  start: string;
  end: string;
  all_day: boolean;
  streak_id: number | null;
  link: string;
}

export interface Agenda {
  start: string;
  end: string;
  calendars: AgendaCalendar[];
  events: AgendaEvent[];
}

/* --- Contrats -------------------------------------------------------------- */

export type ContractKind = "objective" | "seasonal" | "habit" | "timeless";
export type ContractStatus = "draft" | "active" | "to_assess" | "to_decide" | "archived";
export type ContractResult = "success" | "partial" | "failure";

export interface ContractRef {
  id: number;
  title: string;
  emoji: string;
}

export interface AmendmentChange {
  field: string;
  label: string;
  before: string;
  after: string;
}

export interface Amendment {
  id: number;
  reason: string;
  changes: AmendmentChange[];
  created_at: string;
}

export interface Milestone {
  id: number;
  title: string;
  due_date: string | null;
  /** Jour où le jalon a été coché, null tant qu'il est ouvert. */
  done_on: string | null;
}

/** Une tentative : les termes du contrat pour une période, sa signature et son bilan. */
export interface Attempt {
  id: number;
  number: number;
  objective: string;
  level_base: string;
  level_ambitious: string;
  level_eldorado: string;
  reward: string;
  start_date: string | null;
  end_date: string | null;
  signed_at: string | null;
  signature: string;
  /** Chaîne vide tant que le bilan n'est pas écrit. */
  result: ContractResult | "";
  assessment: string;
  assessed_at: string | null;
  amendments: Amendment[];
  milestones: Milestone[];
}

export interface ContractStreak {
  id: number;
  name: string;
  emoji: string;
  color: string;
  period: Period;
  current_streak: number;
  archived: boolean;
}

/**
 * Ce que le serveur autorise maintenant sur ce contrat. L'interface affiche les boutons
 * d'après ces drapeaux au lieu de rejouer les règles (signé ? au terme ? atemporel ?).
 */
export interface ContractActions {
  edit_terms: boolean;
  sign: boolean;
  amend: boolean;
  assess: boolean;
  relaunch: boolean;
  archive: boolean;
  unarchive: boolean;
  follow_up: boolean;
  review: boolean;
  delete: boolean;
  milestones: boolean;
}

export interface Contract extends ContractRef {
  kind: ContractKind;
  why: string;
  means: string;
  /** Le contrat dont celui-ci est le prolongement. */
  parent: ContractRef | null;
  next_review: string | null;
  archived: boolean;
  archive_note: string;
  created_at: string;
  status: ContractStatus;
  /** La tentative en cours (la dernière). */
  attempt: Attempt;
  days_left: number | null;
  days_total: number | null;
  /** Part du temps écoulé, de 0 à 1 ; null sans dates. */
  time_ratio: number | null;
  milestones_done: number;
  milestones_total: number;
  streaks: ContractStreak[];
  actions: ContractActions;
}

export interface JournalEntry {
  id: number;
  date: string;
  text: string;
  /** Trace écrite par l'app (signature, avenant, jalon…) : non supprimable. */
  automatic: boolean;
  created_at: string;
}

/** `extends` : un ContractDetail a tous les champs d'un Contract, plus son historique. */
export interface ContractDetail extends Contract {
  attempts: Attempt[];
  journal: JournalEntry[];
  follow_ups: (ContractRef & { status: ContractStatus })[];
}

export interface ContractInput {
  kind: ContractKind;
  title: string;
  emoji: string;
  why: string;
  means: string;
  objective: string;
  level_base: string;
  level_ambitious: string;
  level_eldorado: string;
  reward: string;
  start_date: string | null;
  end_date: string | null;
  next_review: string | null;
  parent_id?: number | null;
}

/** Les termes qu'un avenant peut changer. `Pick` garde seulement ces clés de ContractInput. */
export type AmendableTerms = Pick<ContractInput, "objective" | "level_base" | "level_ambitious" | "level_eldorado" | "reward" | "end_date">;

export interface ContractAlert {
  contract_id: number;
  title: string;
  emoji: string;
  kind: "assess" | "decide" | "review" | "milestone" | "deadline";
  date: string | null;
  /** Jours jusqu'à la date concernée ; négatif si elle est passée. */
  days: number | null;
  text: string;
}

/* --- Tâches ---------------------------------------------------------------- */

/** Case de la matrice d'Eisenhower, calculée par le serveur (backend/tasks/services.py). */
export type TaskQuadrant = "do" | "plan" | "quick" | "later";

export interface Task {
  id: number;
  title: string;
  notes: string;
  contract: ContractRef | null;
  important: boolean;
  /** Urgence forcée à la main. `urgent` est l'urgence réelle : forcée, ou déduite de la date. */
  urgent_flag: boolean;
  urgent: boolean;
  quadrant: TaskQuadrant;
  due_date: string | null;
  /** Jours jusqu'à la date ; négatif si elle est passée, null sans date. */
  days: number | null;
  /** À montrer sur la page Aujourd'hui. */
  today: boolean;
  done: boolean;
  done_at: string | null;
  send_to_google: boolean;
  in_google: boolean;
  needs_sync: boolean;
  created_at: string;
}

export interface TaskInput {
  title: string;
  notes?: string;
  contract_id?: number | null;
  /** Absent à la création : le serveur choisit (important si la tâche sert un contrat signé). */
  important?: boolean;
  urgent_flag?: boolean;
  due_date?: string | null;
  send_to_google?: boolean;
}

/** `Partial<T>` rend tous les champs facultatifs ; on y ajoute `done` pour cocher ou rouvrir. */
export type TaskPatch = Partial<TaskInput> & { done?: boolean };

