/**
 * Assistant de construction d'un plan : quatre étapes de réponses, puis l'aperçu complet.
 *
 * Un seul objet `brief` porte toutes les réponses ; chaque étape en modifie une partie. Le
 * plan n'est jamais construit ici : on envoie le brief au serveur, qui renvoie l'aperçu, puis
 * le même brief pour créer. Le serveur étant déterministe, on crée ce qu'on a vu.
 *
 * Les étapes sont de simples composants affichés selon `step` : passer de l'une à l'autre ne
 * perd rien, puisque l'état vit ici, dans le parent. En Vue, ce serait un `reactive` partagé.
 */

import type { FormEvent } from "react";
import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";

import type { PlanPreview, TrainingBrief } from "../api/types";
import { LevelStep, WeekStep, WishStep } from "../components/PlanSteps";
import { WeightBadge } from "../components/RaceWeight";
import { useBriefDefaults, useCreatePlan, useCurrentPlan, usePreview, useRaces } from "../hooks/useTraining";
import { addDays, formatDay, formatShort, mondayOf, shortTime, todayIso } from "../lib/dates";
import { WEIGHTS, emojiOf, statusLabel } from "../lib/races";
import { errorMessage } from "../lib/status";
import { DAY_NAMES, PHASES, SPORTS, durationText } from "../lib/training";
import { Checks, PlanLinks, VolumeBar } from "./TrainingPages";

const STEPS = ["Dossards", "Semaine", "Niveau", "Envies", "Aperçu"] as const;

interface StepProps {
  brief: TrainingBrief;
  /** Modifie une partie des réponses : `patch({ trail: true })`. */
  patch: (changes: Partial<TrainingBrief>) => void;
}

export function TrainingBuilderPage() {
  const defaults = useBriefDefaults();
  const current = useCurrentPlan();

  if (defaults.isPending || current.isPending) return <p className="muted">Chargement…</p>;
  if (defaults.isError) return <p className="error">{errorMessage(defaults.error)}</p>;
  return <Builder initial={defaults.data} running={current.data?.plan?.title ?? null} />;
}

/** `running` : le plan en cours, s'il y en a un. On peut alors tout simuler, mais pas créer. */
function Builder({ initial, running }: { initial: TrainingBrief; running: string | null }) {
  const navigate = useNavigate();
  const [brief, setBrief] = useState(initial);
  const [step, setStep] = useState(0);
  const preview = usePreview();
  const create = useCreatePlan();
  const patch = (changes: Partial<TrainingBrief>) => setBrief((prev) => ({ ...prev, ...changes }));
  const isPreview = step === STEPS.length - 1;

  function goTo(next: number) {
    setStep(next);
    create.reset();
    // L'aperçu est redemandé à chaque passage : les réponses ont pu changer entre-temps.
    if (next === STEPS.length - 1) preview.mutate(brief);
    window.scrollTo({ top: 0 });
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    if (!isPreview) goTo(step + 1);
    else create.mutate(brief, { onSuccess: () => navigate("/entrainement") });
  }

  const props: StepProps = { brief, patch };
  return (
    <form className="form builder" onSubmit={submit}>
      <h1>{running ? "Simuler un plan" : "Construire un plan"}</h1>
      {running && (
        <p className="notice notice-good small">« {running} » est en cours : tu peux voir l'aperçu d'un autre plan, rien ne sera changé.</p>
      )}
      <ol className="plain stepper">
        {STEPS.map((name, index) => (
          <li key={name}>
            <button type="button" className={`btn ${index === step ? "btn-active" : ""}`} aria-current={index === step ? "step" : undefined} disabled={index > step} onClick={() => goTo(index)}>
              {index + 1}. {name}
            </button>
          </li>
        ))}
      </ol>

      {step === 0 && <GoalStep {...props} />}
      {step === 1 && <WeekStep settings={brief} patch={patch} />}
      {step === 2 && <LevelStep settings={brief} patch={patch} />}
      {step === 3 && (
        <>
          <WishStep settings={brief} patch={patch} />
          <fieldset>
            <legend>Liens</legend>
            <PlanLinks streakId={brief.streak_id} contractId={brief.contract_id} onChange={patch} />
          </fieldset>
        </>
      )}
      {isPreview && (
        <>
          {preview.isPending && <p className="muted">Construction du plan…</p>}
          {preview.isError && (
            <p className="notice notice-warning" role="alert">
              {errorMessage(preview.error)}
            </p>
          )}
          {preview.data && <PreviewView preview={preview.data} />}
        </>
      )}

      {create.isError && <p className="error">{errorMessage(create.error)}</p>}
      <div className="actions">
        {step > 0 && (
          <button type="button" className="btn" onClick={() => goTo(step - 1)}>
            Retour
          </button>
        )}
        {!(isPreview && running) && (
          <button type="submit" className="btn btn-primary" disabled={isPreview && (!preview.isSuccess || create.isPending)}>
            {isPreview ? "Créer ce plan" : step === STEPS.length - 2 ? "Voir l'aperçu" : "Continuer"}
          </button>
        )}
        <Link to="/entrainement" className="btn">
          Annuler
        </Link>
      </div>
    </form>
  );
}

/* --- Étape 1 : échéances ---------------------------------------------------------------- */

/** Les lundis proposés : le prochain et les suivants, un plan commence toujours un lundi. */
function mondays(): string[] {
  const today = todayIso();
  const first = mondayOf(today) === today ? today : addDays(mondayOf(today), 7);
  return Array.from({ length: 8 }, (_, index) => addDays(first, index * 7));
}

function GoalStep({ brief, patch }: StepProps) {
  return (
    <>
      <fieldset>
        <legend>Le plan</legend>
        <div className="row">
          <label className="field grow">
            Nom
            <input className="input" required maxLength={120} value={brief.title} onChange={(e) => patch({ title: e.target.value })} placeholder="Marathon de printemps" />
          </label>
          <label className="field">
            Début
            <select className="input" value={brief.start} onChange={(e) => patch({ start: e.target.value })}>
              {mondays().map((monday) => (
                <option key={monday} value={monday}>
                  lundi {formatShort(monday)}
                </option>
              ))}
            </select>
          </label>
        </div>
        <label className="field">
          Ce que je vise (facultatif)
          <input className="input" maxLength={200} value={brief.goal} onChange={(e) => patch({ goal: e.target.value })} />
        </label>
      </fieldset>

      <RacesField brief={brief} patch={patch} />
    </>
  );
}

/** Les dossards comptent d'office ; la liste exacte retenue vient du serveur, avec l'aperçu. */
function RacesField({ brief, patch }: StepProps) {
  const races = useRaces();
  if (races.isPending) return <p className="muted">Chargement des dossards…</p>;
  if (races.isError) return <p className="error">{errorMessage(races.error)}</p>;

  const coming = races.data.races.filter((race) => race.date >= brief.start);
  const maybes = coming.filter((race) => race.status === "maybe").length;
  const shown = coming.filter((race) => race.status !== "maybe" || brief.with_maybe);

  return (
    <fieldset>
      <legend>Dossards</legend>
      {shown.length > 0 && (
        <ul className="plain race-list small">
          {shown.map((race) => (
            <li key={race.id}>
              <span aria-hidden="true">{emojiOf(race.discipline)}</span> {formatDay(race.date)} · {race.label} <WeightBadge race={race} />
              {race.status !== "side" && <span className={`badge ${race.status === "main" ? "badge-good" : "badge-neutral"}`}>{statusLabel(race.status).toLowerCase()}</span>}
            </li>
          ))}
        </ul>
      )}
      {maybes > 0 && (
        <label className="check">
          <input type="checkbox" checked={brief.with_maybe} onChange={(e) => patch({ with_maybe: e.target.checked })} />
          Simuler avec mes dossards envisagés ({maybes})
        </label>
      )}
      <p className="muted small">
        {shown.length > 0 ? "Le plan prépare les principaux, allège avant les autres et récupère après, selon leur poids. " : "Aucun dossard à venir : le plan entretient la forme. "}
        <Link to="/entrainement/dossards" className="link-inline">
          Gérer mes dossards
        </Link>
      </p>
    </fieldset>
  );
}

/** « 9 séances », sans compter la récupération ni les courses. */
function sessionCount(sessions: { role: string }[]): string {
  const count = sessions.filter(({ role }) => role !== "recovery" && role !== "race").length;
  return `${count} séance${count > 1 ? "s" : ""}`;
}

/* --- Étape 5 : aperçu ------------------------------------------------------------------- */

function PreviewView({ preview }: { preview: PlanPreview }) {
  const { weeks, checks, advice, marks } = preview;
  const peak = Math.max(...weeks.map((w) => w.minutes), 1);
  const last = weeks[weeks.length - 1];
  return (
    <div className="section">
      <p>
        Plan continu, sans date de fin. Voici ses <strong>{weeks.length} premières semaines</strong>, jusqu'au {formatDay(addDays(last.monday, 6))}. Semaine la plus chargée : {durationText(peak)}.
      </p>
      {marks.length > 0 && (
        <ul className="plain race-list small">
          {marks.map((mark) => (
            <li key={mark.date}>
              🏁 {formatDay(mark.date)} · {mark.name}{" "}
              <span className={`badge badge-${WEIGHTS[mark.weight].tone}`}>{WEIGHTS[mark.weight].label.toLowerCase()}</span>
              {mark.main && <span className="badge badge-good">principal</span>}
            </li>
          ))}
        </ul>
      )}
      {advice.map((text) => (
        <p key={text} className="notice notice-warning small">
          {text}
        </p>
      ))}
      <Checks checks={checks} />
      <section className="panel section">
        <h2>Semaines</h2>
        {weeks.map((week, index) => (
          <div key={week.number}>
            {weeks[index - 1]?.phase !== week.phase && <h3 className="plan-phase">{PHASES[week.phase]}</h3>}
            <details className="preview-week">
              <summary className="plan-week">
                <span className="plan-week-name">
                  S{week.number} <span className="muted small">{formatShort(week.monday)}</span>
                </span>
                <VolumeBar minutes={week.minutes} peak={peak} light={week.light} />
                <span className="small muted preview-count">
                  {week.sessions.some((s) => s.role === "race") && "🏁 "}
                  {sessionCount(week.sessions)}
                </span>
              </summary>
              <p className="small muted">{week.focus}</p>
              <ul className="plain">
                {week.sessions.map((session) => (
                  <li key={`${session.date}-${session.role}-${session.title}`} className="preview-session">
                    <span className="preview-day">{DAY_NAMES[(new Date(`${session.date}T12:00`).getDay() + 6) % 7].slice(0, 3)}.</span>
                    <span>
                      <span className="emoji">{SPORTS[session.sport].emoji}</span> <strong>{session.title}</strong>
                      {session.duration > 0 && ` · ${durationText(session.duration)}`}
                      {session.time && ` · ${shortTime(session.time)}`}
                      {session.sport !== "recovery" && session.content && <span className="small muted preview-content">{session.content}</span>}
                    </span>
                  </li>
                ))}
              </ul>
            </details>
          </div>
        ))}
      </section>
      <p className="muted small">Rien n'est encore enregistré. Une fois créé, le plan détaille huit semaines d'avance et continue tout seul ; chaque séance se modifie.</p>
    </div>
  );
}
