/**
 * L'onglet Entraînement : un gabarit (titre + cinq vues), la vue semaine, et ce que la vue
 * saison (SeasonPage) partage avec elle. Les autres vues sont les dossards (RacesPage), la banque
 * (TrainingLibraryPage) et le guide (GuidePage) ; l'assistant a sa propre page (TrainingBuilderPage).
 *
 * La semaine affichée est dans l'adresse (`?semaine=4`) : le bouton Retour et un lien depuis
 * la vue Saison fonctionnent sans état à gérer. En Vue, ce serait `route.query.semaine`.
 */

import { useState } from "react";
import { Link, NavLink, Outlet, useNavigate, useSearchParams } from "react-router-dom";

import type { PlanCheck, TrainingPlanDetail, TrainingWeek } from "../api/types";
import { HelpLink } from "../components/HelpLink";
import { ProposalsBanner } from "../components/ProposalsBanner";
import { SessionCard, SessionForm } from "../components/SessionCard";
import { useContracts } from "../hooks/useContracts";
import { useStreaks } from "../hooks/useStreaks";
import { useAddSession, useArchivedPlans, useCurrentPlan, useDeletePlan, useUpdatePlan } from "../hooks/useTraining";
import { addDays, formatDay, formatLong, formatShort, todayIso } from "../lib/dates";
import { errorMessage } from "../lib/status";
import { CORE_SPORTS, PHASES, SPORTS, durationText, percent } from "../lib/training";

const tabClass = ({ isActive }: { isActive: boolean }) => `btn ${isActive ? "btn-active" : ""}`;

export function TrainingLayout() {
  return (
    <>
      <header className="page-head">
        <h1>Entraînement</h1>
        <div className="btn-group" role="group" aria-label="Vue">
          <NavLink to="/entrainement" end className={tabClass}>
            Semaine
          </NavLink>
          <NavLink to="/entrainement/saison" className={tabClass}>
            Saison
          </NavLink>
          <NavLink to="/entrainement/dossards" className={tabClass}>
            Dossards
          </NavLink>
          <NavLink to="/entrainement/banque" className={tabClass}>
            Banque
          </NavLink>
          <NavLink to="/entrainement/guide" className={tabClass}>
            Guide
          </NavLink>
        </div>
      </header>
      <Outlet />
    </>
  );
}

export function NoPlan() {
  return (
    <div className="empty">
      <h2>Pas de plan en cours</h2>
      <p>L'assistant construit un plan à partir de tes échéances, de tes disponibilités et de tes envies.</p>
      <Link to="/entrainement/nouveau" className="btn btn-primary">
        Construire un plan
      </Link>
    </div>
  );
}

/** Semaine demandée au-delà des semaines détaillées : la saison prend le relais. */
function Beyond({ plan, week }: { plan: TrainingPlanDetail; week: TrainingWeek }) {
  if (!plan.continuous || week.number !== plan.weeks[plan.weeks.length - 1].number) return null;
  return (
    <p className="muted small">
      Dernière semaine détaillée : une nouvelle s'ajoute chaque lundi. La suite est dans la{" "}
      <Link to="/entrainement/saison" className="link-inline">
        saison
      </Link>
      .
    </p>
  );
}

/** La semaine d'aujourd'hui ; avant le plan la première, après le plan la dernière. */
function currentWeek(weeks: TrainingWeek[]): TrainingWeek {
  const today = todayIso();
  return weeks.find((w) => today <= addDays(w.monday, 6)) ?? weeks[weeks.length - 1];
}

export function TrainingWeekPage() {
  const current = useCurrentPlan();
  const [search] = useSearchParams();

  if (current.isPending) return <p className="muted">Chargement…</p>;
  if (current.isError) return <p className="error">{errorMessage(current.error)}</p>;
  const { plan } = current.data;
  if (!plan) return <NoPlan />;

  const asked = Number(search.get("semaine"));
  const week = plan.weeks.find((w) => w.number === asked) ?? currentWeek(plan.weeks);
  return <WeekView plan={plan} week={week} />;
}

function WeekView({ plan, week }: { plan: TrainingPlanDetail; week: TrainingWeek }) {
  const last = plan.weeks.length;
  const isCurrent = week.number === currentWeek(plan.weeks).number;
  const started = todayIso() >= plan.start_date;

  return (
    <div className="section training-week">
      <div className="agenda-toolbar">
        <div className="btn-group">
          <WeekLink to={week.number - 1} disabled={week.number === 1} label="Semaine précédente">
            ‹
          </WeekLink>
          <Link to="/entrainement" className={`btn ${isCurrent ? "btn-active" : ""}`}>
            {started ? "Cette semaine" : "Début"}
          </Link>
          <WeekLink to={week.number + 1} disabled={week.number === last} label="Semaine suivante">
            ›
          </WeekLink>
        </div>
        <h2 className="agenda-title">
          Semaine {week.number}
          {!plan.continuous && `/${last}`}
          <span className="muted small">
            {formatShort(week.monday)} – {formatShort(addDays(week.monday, 6))}
          </span>
        </h2>
        {plan.days_to_race !== null && plan.days_to_race >= 0 && (
          <span className="badge badge-neutral">{plan.days_to_race === 0 ? "Jour J" : `J-${plan.days_to_race}`}</span>
        )}
      </div>

      <ProposalsBanner />

      <div className="panel section">
        <p>
          <strong>{PHASES[week.phase]}</strong>
          {week.light && " · allégée"} — {week.focus}
        </p>
        <WeekCounts week={week} />
        {/* Une semaine passée ne change plus. */}
        {plan.continuous && todayIso() <= addDays(week.monday, 6) && (
          <div className="actions">
            {/* `with-help` garde le « ? » collé à son bouton quand la ligne se coupe sur téléphone. */}
            <span className="with-help">
              <Link to={`/entrainement/a-part/${week.monday}`} className="btn">
                {week.special ? "Semaine à part : modifier" : "Semaine à part"}
              </Link>
              <HelpLink section="special" label="semaine à part" />
            </span>
            {!week.special && <span className="muted small special-hint">Pas de vélo, pas de piscine, moins de temps…</span>}
            {/* Seulement la semaine en cours : les suivantes reçoivent des propositions. */}
            {!week.special && todayIso() >= week.monday && (
              <span className="with-help">
                <Link to="/entrainement/recalcul" className="btn">
                  Recalculer la fin de semaine
                </Link>
                <HelpLink section="refresh" label="recalculer la fin de semaine" />
              </span>
            )}
          </div>
        )}
      </div>

      <ol className="plain training-days">
        {Array.from({ length: 7 }, (_, index) => addDays(week.monday, index)).map((day) => (
          <DayRow key={day} day={day} plan={plan} week={week} />
        ))}
      </ol>
      <Beyond plan={plan} week={week} />
    </div>
  );
}

function WeekLink({ to, disabled, label, children }: { to: number; disabled: boolean; label: string; children: string }) {
  if (disabled) {
    return (
      <button type="button" className="btn" disabled aria-label={label}>
        {children}
      </button>
    );
  }
  return (
    <Link to={`/entrainement?semaine=${to}`} className="btn" aria-label={label}>
      {children}
    </Link>
  );
}

/** L'objectif par sport de la semaine, le volume et ce qui est fait. Tout est calculé par le serveur. */
function WeekCounts({ week }: { week: TrainingWeek }) {
  const gaps = CORE_SPORTS.filter((sport) => week.missing[sport]);
  return (
    <>
      <ul className="plain week-counts">
        {CORE_SPORTS.map((sport) => (
          <li key={sport} className={`badge ${week.missing[sport] ? "badge-warning" : "badge-neutral"}`}>
            {SPORTS[sport].emoji} {SPORTS[sport].label} {week.counts[sport]}
            {!week.exempt && `/${week.targets[sport]}`}
          </li>
        ))}
        <li className="badge badge-neutral">⏱️ {durationText(week.minutes)}</li>
        {week.completion.due > 0 && (
          <li className="badge badge-good">
            ✓ {week.completion.done}/{week.completion.due} faites
          </li>
        )}
      </ul>
      {gaps.length > 0 && (
        <p className="notice notice-warning small">
          Sous l'objectif : il manque {gaps.map((sport) => `${week.missing[sport]} × ${SPORTS[sport].label.toLowerCase()}`).join(", ")}.
        </p>
      )}
      {week.exempt && <p className="muted small">L'objectif de séances par sport est suspendu cette semaine.</p>}
    </>
  );
}

function DayRow({ day, plan, week }: { day: string; plan: TrainingPlanDetail; week: TrainingWeek }) {
  const [adding, setAdding] = useState(false);
  const add = useAddSession(plan.id);
  const today = day === todayIso();
  const sessions = week.sessions.filter((session) => session.date === day);

  return (
    <li className={`training-day ${today ? "is-today" : ""}`}>
      <div className="training-day-head">
        <h3>
          <span className="day-name">{formatLong(day)}</span>
          {today && <span className="badge badge-neutral">aujourd'hui</span>}
        </h3>
        <button type="button" className="btn btn-small" aria-expanded={adding} aria-label={`Ajouter une séance le ${formatLong(day)}`} onClick={() => setAdding(!adding)}>
          +
        </button>
      </div>
      <div className="sessions">
        {sessions.map((session) => (
          <SessionCard key={session.id} session={session} plan={plan} />
        ))}
        {sessions.length === 0 && <p className="muted small">Rien de prévu.</p>}
      </div>
      {adding && (
        <SessionForm
          initial={{ date: day, role: "run_easy", title: "", content: "", duration: 45, hard: false, time: null }}
          submitLabel="Ajouter"
          pending={add.isPending}
          error={add.error}
          onSubmit={(input) => add.mutate(input, { onSuccess: () => setAdding(false) })}
          onCancel={() => setAdding(false)}
        />
      )}
    </li>
  );
}

export function VolumeBar({ minutes, peak, light }: { minutes: number; peak: number; light: boolean }) {
  return (
    <span className="volume">
      <span className="volume-track" aria-hidden="true">
        <span style={{ width: `${Math.round((minutes / peak) * 100)}%` }} />
      </span>
      <span className="small muted">
        {durationText(minutes)}
        {light && " · allégée"}
      </span>
    </span>
  );
}

export function Checks({ checks }: { checks: PlanCheck[] }) {
  const rules = checks.filter((check) => !check.goal);
  const broken = rules.filter((check) => !check.ok);
  const unmet = checks.filter((check) => check.goal && !check.ok);
  return (
    <details className="panel section" open={broken.length > 0}>
      <summary>
        {broken.length === 0 ? `✓ Les ${rules.length} règles sont tenues` : `⚠ ${broken.length} règle${broken.length > 1 ? "s" : ""} à regarder`}
        {unmet.length > 0 && <span className="muted small"> · un objectif pas toujours tenu</span>}
      </summary>
      <ul className="plain checks">
        {checks.map((check) => (
          <li key={check.code} className={check.ok || check.goal ? "muted" : "check-broken"}>
            {check.ok ? "✓" : check.goal ? "ℹ" : "⚠"} {check.goal && "Objectif : "}
            {check.text}
            {!check.ok && ` — ${check.goal ? "pas tenu " : ""}semaine${check.weeks.length > 1 ? "s" : ""} ${check.weeks.join(", ")}`}
          </li>
        ))}
      </ul>
    </details>
  );
}

export function PlanHeader({ plan }: { plan: TrainingPlanDetail }) {
  const navigate = useNavigate();
  const update = useUpdatePlan(plan.id);
  const remove = useDeletePlan(plan.id);
  const [mode, setMode] = useState<"none" | "edit" | "archive" | "delete">("none");
  const { completion } = plan;

  return (
    <section className="panel section">
      <h2>{plan.title}</h2>
      {plan.goal && <p>{plan.goal}</p>}
      <p className="contract-facts small">
        {plan.race_date && (
          <span>
            🏁 {formatDay(plan.race_date)}
            {plan.days_to_race !== null && plan.days_to_race > 0 && ` · dans ${plan.days_to_race} jours`}
          </span>
        )}
        <span>
          {plan.continuous ? `Depuis le ${formatDay(plan.start_date)}, sans date de fin` : `${formatShort(plan.start_date)} → ${formatDay(plan.end_date)}`}
        </span>
        {plan.streak && (
          <Link to={`/streaks/${plan.streak.id}`} className="link-inline">
            🔥 {plan.streak.name}
          </Link>
        )}
        {plan.contract && (
          <Link to={`/contrats/${plan.contract.id}`} className="link-inline">
            {plan.contract.emoji || "📜"} {plan.contract.title}
          </Link>
        )}
      </p>
      {completion.rate !== null && (
        <p>
          <strong>{percent(completion.rate)}</strong> des séances tenues ({completion.done} sur {completion.due}), dont {completion.full} comme prévu.
        </p>
      )}
      {!plan.streak && <p className="notice notice-warning small">Aucun streak relié : valider une séance ne coche rien.</p>}

      <div className="actions">
        <button type="button" className="btn" aria-pressed={mode === "edit"} onClick={() => setMode(mode === "edit" ? "none" : "edit")}>
          Modifier
        </button>
        <button type="button" className="btn" aria-pressed={mode === "archive"} onClick={() => setMode(mode === "archive" ? "none" : "archive")}>
          Archiver
        </button>
        {plan.deletable && (
          <button type="button" className="btn btn-danger" aria-pressed={mode === "delete"} onClick={() => setMode(mode === "delete" ? "none" : "delete")}>
            Supprimer
          </button>
        )}
      </div>

      {mode === "edit" && <PlanEditForm plan={plan} onDone={() => setMode("none")} />}
      {mode === "archive" && (
        <div className="session-panel">
          <p>Le plan sort de l'app au quotidien, ses séances et tes résultats sont gardés.</p>
          <div className="actions">
            <button type="button" className="btn btn-primary" disabled={update.isPending} onClick={() => update.mutate({ archived: true })}>
              Archiver le plan
            </button>
            <button type="button" className="btn" onClick={() => setMode("none")}>
              Annuler
            </button>
          </div>
        </div>
      )}
      {mode === "delete" && (
        <div className="session-panel">
          <p>Rien n'a été validé dans ce plan : il peut être supprimé définitivement.</p>
          <div className="actions">
            <button type="button" className="btn btn-danger" disabled={remove.isPending} onClick={() => remove.mutate(undefined, { onSuccess: () => navigate("/entrainement") })}>
              Supprimer le plan
            </button>
            <button type="button" className="btn" onClick={() => setMode("none")}>
              Annuler
            </button>
          </div>
        </div>
      )}
      {(update.error || remove.error) && <p className="error">{errorMessage(update.error ?? remove.error)}</p>}
    </section>
  );
}

function PlanEditForm({ plan, onDone }: { plan: TrainingPlanDetail; onDone: () => void }) {
  const update = useUpdatePlan(plan.id);
  const [form, setForm] = useState({ title: plan.title, goal: plan.goal, streak_id: plan.streak?.id ?? null, contract_id: plan.contract?.id ?? null });
  return (
    <form
      className="session-panel"
      onSubmit={(event) => {
        event.preventDefault();
        update.mutate(form, { onSuccess: onDone });
      }}
    >
      <label className="field">
        Nom
        <input className="input" required maxLength={120} value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} />
      </label>
      <label className="field">
        Objectif
        <input className="input" maxLength={200} value={form.goal} onChange={(e) => setForm({ ...form, goal: e.target.value })} />
      </label>
      <PlanLinks streakId={form.streak_id} contractId={form.contract_id} onChange={(links) => setForm({ ...form, ...links })} />
      {update.isError && <p className="error">{errorMessage(update.error)}</p>}
      <div className="actions">
        <button type="submit" className="btn btn-primary" disabled={update.isPending}>
          Enregistrer
        </button>
        <button type="button" className="btn" onClick={onDone}>
          Annuler
        </button>
      </div>
    </form>
  );
}

interface PlanLinksProps {
  streakId: number | null;
  contractId: number | null;
  onChange: (links: { streak_id?: number | null; contract_id?: number | null }) => void;
}

/** Choix du streak coché par les séances et du contrat servi par le plan. */
export function PlanLinks({ streakId, contractId, onChange }: PlanLinksProps) {
  const streaks = useStreaks();
  const contracts = useContracts();
  const toId = (value: string) => (value ? Number(value) : null);
  return (
    <div className="row">
      <label className="field grow">
        Streak coché par les séances
        <select className="input" value={streakId ?? ""} onChange={(e) => onChange({ streak_id: toId(e.target.value) })}>
          <option value="">Aucun</option>
          {(streaks.data ?? []).map((s) => (
            <option key={s.id} value={s.id}>
              {s.emoji} {s.name}
            </option>
          ))}
        </select>
      </label>
      <label className="field grow">
        Contrat (facultatif)
        <select className="input" value={contractId ?? ""} onChange={(e) => onChange({ contract_id: toId(e.target.value) })}>
          <option value="">Aucun</option>
          {(contracts.data ?? []).map((c) => (
            <option key={c.id} value={c.id}>
              {c.emoji || "📜"} {c.title}
            </option>
          ))}
        </select>
      </label>
    </div>
  );
}

export function ArchivedPlans() {
  const archived = useArchivedPlans();
  if (!archived.data || archived.data.length === 0) return null;
  return (
    <details className="panel section">
      <summary>Plans archivés ({archived.data.length})</summary>
      <ul className="plain rows">
        {archived.data.map((plan) => (
          <ArchivedPlan key={plan.id} id={plan.id} title={plan.title} text={plan.completion.rate === null ? "aucune séance due" : `${percent(plan.completion.rate)} des séances tenues`} />
        ))}
      </ul>
    </details>
  );
}

/** Un composant par ligne : un hook ne peut pas s'appeler dans une boucle. */
function ArchivedPlan({ id, title, text }: { id: number; title: string; text: string }) {
  const update = useUpdatePlan(id);
  return (
    <li>
      <span className="line">
        <strong>{title}</strong>
        <span className="muted small">{text}</span>
        <button type="button" className="link" disabled={update.isPending} onClick={() => update.mutate({ archived: false })}>
          Reprendre ce plan
        </button>
      </span>
      {update.isError && <p className="error">{errorMessage(update.error)}</p>}
    </li>
  );
}
