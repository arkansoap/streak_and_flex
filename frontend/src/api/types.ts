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


/* --- Entraînement (backend/training/schemas.py) ---------------------------------------- */

export type CoreSport = "swim" | "bike" | "run";
export type Sport = CoreSport | "strength" | "recovery" | "race";
export type Phase = "base" | "develop" | "specific" | "taper" | "race" | "recover";
export type RaceKind =
  | "run10"
  | "half"
  | "marathon"
  | "long_road"
  | "trail"
  | "ultra"
  | "tri_xs"
  | "tri_s"
  | "tri_m"
  | "tri_half"
  | "tri_l"
  | "tri_xl"
  | "tri_xxl"
  | "swimrun";
export type SessionRole =
  | "run_long"
  | "run_quality"
  | "run_easy"
  | "bike_long"
  | "bike_quality"
  | "bike_easy"
  | "swim"
  | "strength"
  | "recovery"
  | "race";
export type SessionResult = "todo" | "done" | "adapted" | "minimum" | "skipped";

/** Type d'un créneau fixe ; `""` : déduit par le serveur (longue dès 1 h 30 à pied, 2 h à vélo). */
export type SlotKind = "" | "easy" | "quality" | "long";

export interface FixedSlot {
  sport: CoreSport | "strength";
  label: string;
  minutes: number;
  time: string | null;
  /** Ancienne case « dure » : vaut `kind: "quality"` tant que `kind` est vide. */
  hard: boolean;
  kind: SlotKind;
  /** `club` : le club décide du contenu ; `bank` : le plan y met une séance de la banque. */
  content: "club" | "bank";
}

export interface BriefDay {
  minutes: number;
  /** Séances au plus ce jour-là. `null` : seul le temps limite. */
  limit: number | null;
  fixed: FixedSlot[];
  /** Streaks hebdomadaires déjà planifiés ce jour-là : pour information, l'API ne le relit pas. */
  busy?: string[];
}

/** Les réglages d'un plan continu, modifiables à tout moment. */
export interface PlanSettings {
  ref_10k: string;
  days: BriefDay[];
  rest_day: number;
  /** `Record<CoreSport, number>` : un objet avec exactement une clé par sport. */
  minutes: Record<CoreSport, number>;
  emphasis: CoreSport | "";
  strength: number;
  /** Courses à pied visées une semaine de base. */
  runs: number;
  trail: boolean;
  /** Rendu par le serveur seulement : ce que les créneaux fixes coûtent au reste de la semaine. */
  notes?: string[];
}

/** Les réponses de l'assistant : mêmes réponses, mêmes dossards, même plan. */
export interface TrainingBrief extends PlanSettings {
  title: string;
  goal: string;
  start: string;
  /** Seulement pour l'aperçu : simule les dossards envisagés. */
  with_maybe: boolean;
  streak_id: number | null;
  contract_id: number | null;
}

/** Une semaine de la saison. `number` est `null` tant qu'elle n'est pas détaillée. */
export interface SeasonWeek {
  monday: string;
  number: number | null;
  special: boolean;
  phase: Phase;
  light: boolean;
  shock: boolean;
  focus: string;
  minutes: number;
  sessions: number;
  races: { date: string; name: string; weight: RaceWeight; main: boolean }[];
}

export interface PlanCheck {
  code: string;
  ok: boolean;
  text: string;
  weeks: number[];
  /** Un objectif se tient quand le temps le permet ; une règle ne se trahit jamais. */
  goal: boolean;
}

/** Ce qu'une séance d'aperçu et une séance enregistrée ont en commun. */
export interface SessionCore {
  date: string;
  time: string | null;
  sport: Sport;
  role: SessionRole;
  title: string;
  content: string;
  duration: number;
  hard: boolean;
}

interface WeekCore {
  number: number;
  monday: string;
  phase: Phase;
  light: boolean;
  exempt: boolean;
  focus: string;
  minutes: number;
}

export interface DraftWeek extends WeekCore {
  sessions: SessionCore[];
}

export interface PlanPreview {
  weeks: DraftWeek[];
  checks: PlanCheck[];
  advice: string[];
  /** Les dossards dont l'aperçu tient compte. */
  marks: { date: string; name: string; weight: RaceWeight; main: boolean }[];
}

export interface TrainingSession extends SessionCore {
  id: number;
  planned_date: string;
  race_kind: string;
  result: SessionResult;
  note: string;
  late: boolean;
  /** Ses étapes ; vide si la séance est un texte écrit à la main. */
  blocks: Block[];
}

export interface Completion {
  due: number;
  done: number;
  full: number;
  rate: number | null;
}

export interface TrainingWeek extends WeekCore {
  /** Semaine à part : un sport ou du temps manque. */
  special: boolean;
  counts: Record<CoreSport, number>;
  /** Séances visées par sport cette semaine. */
  targets: Record<CoreSport, number>;
  /** `Partial<…>` : seules les clés des sports qui manquent sont présentes. */
  missing: Partial<Record<CoreSport, number>>;
  completion: Completion;
  sessions: TrainingSession[];
}

export interface TrainingPlan {
  id: number;
  title: string;
  goal: string;
  race_kind: string;
  race_date: string | null;
  start_date: string;
  end_date: string;
  /** Sans date de fin. `false` : un plan d'avant, à convertir. */
  continuous: boolean;
  days_to_race: number | null;
  archived: boolean;
  deletable: boolean;
  streak: Pick<Streak, "id" | "name" | "emoji" | "full_label" | "simplified_label" | "minimum_label"> | null;
  contract: ContractRef | null;
  completion: Completion;
}

export interface TrainingPlanDetail extends TrainingPlan {
  weeks: TrainingWeek[];
  checks: PlanCheck[];
}

export interface TrainingToday {
  plan: TrainingPlan | null;
  week: number | null;
  sessions: TrainingSession[];
  late: TrainingSession[];
}

export type PlanPatch = Partial<{ title: string; goal: string; streak_id: number | null; contract_id: number | null; archived: boolean }>;
/** `blocks` : la séance en étapes ; durée et texte s'en déduisent alors côté serveur. */
export type SessionInput = Pick<SessionCore, "date" | "role" | "title" | "content" | "duration" | "hard" | "time"> & { blocks?: Block[] | null };

/* --- Banque de séances --- */

export type BankSport = CoreSport | "strength";
export type BlockKind = "effort" | "repeat" | "exercise" | "text" | "group";
/** Type d'étape Garmin. Vide : une étape d'effort. */
export type StepType = "" | "warmup" | "recovery" | "rest" | "cooldown" | "other";
/** Cible de l'étape. Vide : celle du sport (allure, puissance, consigne de nage). */
export type StepTarget = "" | "pace" | "hr" | "power" | "cadence" | "feel" | "none";
export type Stroke = "" | "free" | "back" | "breast" | "fly" | "im" | "mixed" | "any" | "drill" | "kick";
export type Equipment = "" | "none" | "pull_buoy" | "kickboard" | "paddles" | "fins" | "snorkel";
/** Récupération : fixe (vide), départ fixe, ou à l'appui du bouton tour. */
export type RestMode = "" | "sendoff" | "lap";
export type BlockUnit = "s" | "min" | "m" | "km" | "reps";
export type RestUnit = "s" | "min" | "m";
export type TemplateUsage = "auto" | "manual" | "off";

/**
 * Un bloc de séance, à plat : selon `kind`, seuls certains champs comptent.
 * `value_max` et `reps_max` ouvrent une fourchette (`null` : valeur fixe).
 */
export interface Block {
  kind: BlockKind;
  /** Vide : le sport de la séance. Renseigné : l'autre sport d'un enchaînement. */
  sport: CoreSport | "";
  zone: string;
  value: number;
  value_max: number | null;
  unit: BlockUnit;
  /** Répétitions ; pour un exercice, nombre de séries. */
  reps: number;
  reps_max: number | null;
  sets: number;
  rest: number;
  rest_unit: RestUnit;
  /** Récupération entre les séries, en minutes. */
  set_rest: number;
  name: string;
  note: string;
  /* Champs Garmin : vides, ils se déduisent de l'intensité (voir l'aperçu « Sur la montre »). */
  step: StepType;
  /** Fin à l'appui du bouton tour ; `value` reste l'estimation qui compte dans le plan. */
  lap: boolean;
  target: StepTarget;
  /** Cadence à vélo, en tours par minute (`null` : celle de l'intensité). */
  cadence: number | null;
  cadence_max: number | null;
  stroke: Stroke;
  equipment: Equipment;
  rest_mode: RestMode;
  /** Paire « CATÉGORIE/EXERCICE » du catalogue Garmin ; vide : d'après le nom. */
  exercise: string;
  /** Poids en kg. */
  weight: number | null;
  /** Ce que répète un groupe (`kind` = "group") ; vide sinon. */
  steps: Block[];
}

/** Fin d'une étape : secondes, mètres ou répétitions ; estimation pour `lap`. */
export interface WatchEnd {
  kind: "time" | "distance" | "reps" | "lap" | "sendoff";
  value: number;
  max: number | null;
  text: string;
}

export interface WatchTarget {
  kind: "none" | "pace" | "hr" | "power" | "cadence" | "feel";
  low: number | string | null;
  high: number | string | null;
  text: string;
}

/** Une étape (`kind` = "step") ou un groupe de répétitions (`kind` = "repeat"). */
export interface WatchItem {
  kind: "step" | "repeat";
  text: string;
  times: number | null;
  times_max: number | null;
  steps: WatchItem[];
  type: string;
  sport: string;
  label: string;
  end: WatchEnd | null;
  target: WatchTarget | null;
  target2: WatchTarget | null;
  stroke: string;
  equipment: string;
  exercise: string;
  weight: number | null;
  /** Nage, matériel, exercice Garmin, poids : déjà en mots. */
  details: string[];
  note: string;
}

/** La séance telle que la montre la verra, et ce qu'elle ne saura pas afficher. */
export interface Watch {
  steps: WatchItem[];
  warnings: string[];
}

export interface SessionPreview {
  duration: number;
  intensity: "easy" | "moderate" | "hard";
  lines: string[];
  watch: Watch;
}

/** Catalogue Garmin : `exercises` = [catégorie, exercice, nom français]. */
export interface GarminExercises {
  categories: Record<string, string>;
  exercises: [string, string, string][];
}

export interface TemplateInput {
  role: SessionRole;
  title: string;
  blocks: Block[];
  phases: Phase[];
  races: RaceKind[];
  gear: string[];
  usage: TemplateUsage;
  favorite: boolean;
  /** `null` : difficulté déduite des blocs. */
  hard: boolean | null;
}

/** Une séance de la banque, avec ce que le serveur déduit de ses blocs. */
export interface SessionTemplate extends TemplateInput {
  key: string;
  origin: boolean;
  edited: boolean;
  sport: BankSport;
  is_hard: boolean;
  intensity: "easy" | "moderate" | "hard";
  min_duration: number;
  max_duration: number;
  min_meters: number | null;
  max_meters: number | null;
  lines: string[];
  watch: Watch;
}

export interface Zone {
  key: string;
  label: string;
  feel: string;
}

export interface Benchmarks {
  run_10k: string;
  swim_400: string;
  ftp: number | null;
}

export interface TrainingLibrary {
  templates: SessionTemplate[];
  gaps: string[];
  zones: Record<BankSport, Zone[]>;
  gear: Record<string, string>;
  benchmarks: Benchmarks;
}

/** Une séance lue dans un texte collé. `preview` est `null` quand `error` dit pourquoi. */
export interface ImportDraft {
  input: TemplateInput;
  source: string;
  unread: string[];
  guessed: string[];
  preview: SessionTemplate | null;
  error: string;
}

export interface SwapOption {
  fits: boolean;
  template: SessionTemplate;
}

/* --- Dossards --- */

export type RaceDiscipline = "road" | "trail" | "tri" | "swimrun";
export type RaceStatus = "main" | "side" | "maybe";
export type RaceWeight = "light" | "medium" | "big" | "huge";
export type RaceFormKey =
  | "run10"
  | "half"
  | "marathon"
  | "other"
  | "trail"
  | "tri_xs"
  | "tri_s"
  | "tri_m"
  | "tri_half"
  | "tri_l"
  | "tri_xl"
  | "tri_xxl"
  | "swimrun";

/** La fiche. Seuls les champs de la discipline comptent, le serveur vide les autres. */
export interface RaceInput {
  name: string;
  date: string;
  discipline: RaceDiscipline;
  status: RaceStatus;
  form: RaceFormKey | "";
  distance_km: number | null;
  /** `null` : inconnu. 0 : plat. */
  elevation: number | null;
  swim_m: number | null;
  bike_km: number | null;
  run_km: number | null;
  /** Swimrun : nombre de sections, pour information. */
  sections: number | null;
  goal: string;
  /** Vide : poids déduit. */
  weight: RaceWeight | "";
  weekend_minutes: number | null;
  note: string;
}

/** Une fiche et ce que le serveur en déduit. */
export interface RaceShown extends RaceInput {
  label: string;
  shape: string;
  weight_auto: RaceWeight;
  weight_used: RaceWeight;
  reason: string;
  ultra: boolean;
  incomplete: boolean;
  prep: string;
  before: string;
  after: string;
  alerts: string[];
}

export interface Race extends RaceShown {
  id: number;
  days_left: number;
}

export interface RacePreview extends RaceShown {
  /** Pourquoi il ne peut pas être principal. Vide s'il le peut. */
  conflict: string;
  same_day: string;
}

/** Un format proposé, avec ses distances : la fiche les remplit d'office. */
export interface RaceForm {
  form: RaceFormKey;
  label: string;
  discipline: RaceDiscipline;
  distance_km: number | null;
  swim_m: number | null;
  bike_km: number | null;
  run_km: number | null;
}

export interface RaceList {
  races: Race[];
  forms: RaceForm[];
}

/* --- Propositions --- */

/** `kept` : validée ou retouchée, la nouvelle version la garde. */
export interface ProposedSession extends SessionCore {
  kept: boolean;
}

export interface ProposedVersion {
  phase: Phase;
  light: boolean;
  focus: string;
  minutes: number;
  sessions: ProposedSession[];
}

/** Une semaine à mettre à jour. `signature` se renvoie telle quelle avec la décision. */
export interface Proposal {
  number: number;
  monday: string;
  signature: string;
  reasons: string[];
  warnings: string[];
  current: ProposedVersion;
  proposed: ProposedVersion;
}

export interface ProposalChoice {
  monday: string;
  signature: string;
  accept: boolean;
}

/* --- Semaine à part --- */

/** Par sport, les jours (0 = lundi) où il est impossible. */
export type SpecialOut = Partial<Record<BankSport, number[]>>;

export interface SpecialWeek {
  monday: string;
  /** `null` : semaine pas encore détaillée. */
  number: number | null;
  active: boolean;
  out: SpecialOut;
  minutes: number[];
  /** Le temps d'habitude, jour par jour. */
  usual: number[];
  rest_day: number;
}

export interface SpecialInput {
  out: SpecialOut;
  /** `null` : le temps d'habitude. */
  minutes: number[] | null;
  /** Séances à soi, dont le sport manque, qu'on accepte de retirer. */
  drop: number[];
}

export interface SpecialPreview {
  signature: string;
  conflicts: TrainingSession[];
  warnings: string[];
  current: ProposedVersion;
  proposed: ProposedVersion;
}

/** La fin de la semaine en cours refaite avec les réglages du moment. */
export interface WeekRefresh extends SpecialPreview {
  /** Les réglages du moment donnent la même fin de semaine : rien à faire. */
  unchanged: boolean;
}
