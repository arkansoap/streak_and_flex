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

import type { BriefDay, CoreSport, FixedSlot, PlanPreview, RaceKind, SideRace, TrainingBrief } from "../api/types";
import { useBriefDefaults, useCreatePlan, useCurrentPlan, usePreview } from "../hooks/useTraining";
import { addDays, formatDay, formatShort, mondayOf, shortTime, todayIso } from "../lib/dates";
import { errorMessage } from "../lib/status";
import { CORE_SPORTS, PHASES, RACE_KINDS, SPORTS, TIMED_RACES, durationText } from "../lib/training";
import { Checks, PlanLinks, VolumeBar } from "./TrainingPages";

const STEPS = ["Échéances", "Semaine", "Niveau", "Envies", "Aperçu"] as const;
const DAY_NAMES = ["Lundi", "Mardi", "Mercredi", "Jeudi", "Vendredi", "Samedi", "Dimanche"];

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
  if (current.data?.plan) {
    return (
      <div className="empty">
        <h2>Un plan est déjà en cours</h2>
        <p>Archive « {current.data.plan.title} » pour en construire un autre.</p>
        <Link to="/entrainement/plan" className="btn btn-primary">
          Voir le plan
        </Link>
      </div>
    );
  }
  return <Builder initial={defaults.data} />;
}

function Builder({ initial }: { initial: TrainingBrief }) {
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
      <h1>Construire un plan</h1>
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
      {step === 1 && <WeekStep {...props} />}
      {step === 2 && <LevelStep {...props} />}
      {step === 3 && <WishStep {...props} />}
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
        <button type="submit" className="btn btn-primary" disabled={isPreview && (!preview.isSuccess || create.isPending)}>
          {isPreview ? "Créer ce plan" : step === STEPS.length - 2 ? "Voir l'aperçu" : "Continuer"}
        </button>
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
  const hasRace = brief.race_kind !== "";
  const setSide = (index: number, changes: Partial<SideRace>) =>
    patch({ side_races: brief.side_races.map((race, i) => (i === index ? { ...race, ...changes } : race)) });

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

      <fieldset>
        <legend>Course principale</legend>
        <div className="row">
          <label className="field">
            Type
            <select
              className="input"
              value={brief.race_kind}
              onChange={(e) => patch({ race_kind: e.target.value as RaceKind | "", ...(e.target.value === "" && { race_date: null, goal_time: "" }) })}
            >
              <option value="">Aucune : entretien</option>
              {RACE_KINDS.map(({ kind, label }) => (
                <option key={kind} value={kind}>
                  {label}
                </option>
              ))}
            </select>
          </label>
          {hasRace ? (
            <>
              <label className="field">
                Date
                <input type="date" className="input" required min={brief.start} value={brief.race_date ?? ""} onChange={(e) => patch({ race_date: e.target.value || null })} />
              </label>
              <label className="field grow">
                Nom (facultatif)
                <input className="input" maxLength={80} value={brief.race_name} onChange={(e) => patch({ race_name: e.target.value })} />
              </label>
            </>
          ) : (
            <label className="field">
              Durée (semaines)
              <input type="number" className="input" required min={4} max={52} value={brief.weeks} onChange={(e) => patch({ weeks: Number(e.target.value) })} />
            </label>
          )}
          {TIMED_RACES.includes(brief.race_kind) && (
            <label className="field">
              Chrono visé (facultatif)
              <input className="input" maxLength={12} value={brief.goal_time} onChange={(e) => patch({ goal_time: e.target.value })} placeholder="2h59 ou 38:30" />
            </label>
          )}
        </div>
      </fieldset>

      <fieldset>
        <legend>Courses secondaires</legend>
        <p className="muted small">Elles remplacent la sortie longue de leur semaine ; la veille et le lendemain restent calmes.</p>
        {brief.side_races.map((race, index) => (
          <div className="row" key={index}>
            <label className="field">
              Date
              <input type="date" className="input" required min={brief.start} value={race.date} onChange={(e) => setSide(index, { date: e.target.value })} />
            </label>
            <label className="field">
              Type
              <select className="input" value={race.kind} onChange={(e) => setSide(index, { kind: e.target.value as RaceKind })}>
                {RACE_KINDS.map(({ kind, label }) => (
                  <option key={kind} value={kind}>
                    {label}
                  </option>
                ))}
              </select>
            </label>
            <label className="field grow">
              Nom
              <input className="input" maxLength={80} value={race.name} onChange={(e) => setSide(index, { name: e.target.value })} />
            </label>
            <button type="button" className="btn" onClick={() => patch({ side_races: brief.side_races.filter((_, i) => i !== index) })}>
              Retirer
            </button>
          </div>
        ))}
        <button
          type="button"
          className="btn btn-left"
          disabled={brief.side_races.length >= 12}
          onClick={() => patch({ side_races: [...brief.side_races, { date: "", kind: "run10", name: "" }] })}
        >
          + Ajouter une course
        </button>
      </fieldset>
    </>
  );
}

/* --- Étape 2 : semaine ------------------------------------------------------------------ */

function WeekStep({ brief, patch }: StepProps) {
  const setDay = (index: number, changes: Partial<BriefDay>) =>
    patch({ days: brief.days.map((day, i) => (i === index ? { ...day, ...changes } : day)) });

  return (
    <fieldset>
      <legend>Ma semaine</legend>
      <label className="field">
        Jour de récupération
        <select className="input" value={brief.rest_day} onChange={(e) => patch({ rest_day: Number(e.target.value) })}>
          {DAY_NAMES.map((name, index) => (
            <option key={name} value={index}>
              {name}
            </option>
          ))}
        </select>
      </label>
      <p className="muted small">
        Ce jour-là, 15 à 30 min seulement : étirements, renfo doux, mini footing ou natation souple. Les autres jours, il faut caser au moins 2 natations, 2 vélos et 3
        courses à pied : les doublés aident.
      </p>
      <div className="builder-days">
        {brief.days.map((day, index) => (
          <DayFields key={index} name={DAY_NAMES[index]} day={day} rest={index === brief.rest_day} onChange={(changes) => setDay(index, changes)} />
        ))}
      </div>
    </fieldset>
  );
}

function DayFields({ name, day, rest, onChange }: { name: string; day: BriefDay; rest: boolean; onChange: (changes: Partial<BriefDay>) => void }) {
  const setSlot = (index: number, changes: Partial<FixedSlot>) =>
    onChange({ fixed: day.fixed.map((slot, i) => (i === index ? { ...slot, ...changes } : slot)) });
  const addSlot = () => onChange({ sessions: Math.max(day.sessions, day.fixed.length + 1), fixed: [...day.fixed, { sport: "swim", label: "", minutes: 60, time: null, hard: false }] });

  return (
    <div className="builder-day" role="group" aria-label={name}>
      <div className="builder-day-head">
        <strong>{name}</strong>
        {(day.busy ?? []).map((label) => (
          <span key={label} className="badge badge-neutral">
            déjà prévu : {label}
          </span>
        ))}
      </div>
      {rest ? (
        <p className="muted small">Récupération.</p>
      ) : (
        <>
          <div className="row">
            <label className="field">
              Séances
              <select className="input" value={day.sessions} onChange={(e) => onChange({ sessions: Number(e.target.value) })}>
                <option value={0}>Aucune</option>
                <option value={1}>1</option>
                <option value={2}>2 (doublé)</option>
              </select>
            </label>
            <label className="field">
              Durée totale max (min)
              <input type="number" className="input" min={0} max={1440} step={5} value={day.minutes} disabled={day.sessions === 0} onChange={(e) => onChange({ minutes: Number(e.target.value) })} />
            </label>
            {day.fixed.length < 2 && (
              <button type="button" className="btn" onClick={addSlot}>
                + Créneau fixe
              </button>
            )}
          </div>
          {day.fixed.map((slot, index) => (
            <div className="row builder-slot" key={index}>
              <label className="field">
                Sport
                <select className="input" value={slot.sport} onChange={(e) => setSlot(index, { sport: e.target.value as FixedSlot["sport"] })}>
                  {([...CORE_SPORTS, "strength"] as const).map((sport) => (
                    <option key={sport} value={sport}>
                      {SPORTS[sport].label}
                    </option>
                  ))}
                </select>
              </label>
              <label className="field grow">
                Nom
                <input className="input" maxLength={80} value={slot.label} onChange={(e) => setSlot(index, { label: e.target.value })} placeholder="Club natation" />
              </label>
              <label className="field">
                Heure
                <input type="time" className="input" value={slot.time ? shortTime(slot.time) : ""} onChange={(e) => setSlot(index, { time: e.target.value ? `${e.target.value}:00` : null })} />
              </label>
              <label className="field">
                Durée (min)
                <input type="number" className="input" required min={10} max={600} step={5} value={slot.minutes} onChange={(e) => setSlot(index, { minutes: Number(e.target.value) })} />
              </label>
              <label className="check">
                <input type="checkbox" checked={slot.hard} onChange={(e) => setSlot(index, { hard: e.target.checked })} />
                dure
              </label>
              <button type="button" className="btn" onClick={() => onChange({ fixed: day.fixed.filter((_, i) => i !== index) })}>
                Retirer
              </button>
            </div>
          ))}
        </>
      )}
    </div>
  );
}

/* --- Étape 3 : niveau ------------------------------------------------------------------- */

function LevelStep({ brief, patch }: StepProps) {
  const total = CORE_SPORTS.reduce((sum, sport) => sum + brief.minutes[sport], 0);
  return (
    <fieldset>
      <legend>Mon niveau</legend>
      <p className="muted small">Ton volume hebdomadaire actuel, en minutes : le plan part de là et monte de 10 % par semaine au plus. Reste honnête, c'est ce qui protège des blessures.</p>
      <div className="row">
        {CORE_SPORTS.map((sport: CoreSport) => (
          <label className="field" key={sport}>
            {SPORTS[sport].emoji} {SPORTS[sport].label} (min/sem.)
            <input
              type="number"
              className="input"
              min={0}
              max={3000}
              step={10}
              value={brief.minutes[sport]}
              onChange={(e) => patch({ minutes: { ...brief.minutes, [sport]: Number(e.target.value) } })}
            />
          </label>
        ))}
      </div>
      <p className="muted small">Total : {durationText(total)} par semaine.</p>
      <label className="field">
        Chrono récent sur 10 km (facultatif)
        <input className="input" maxLength={12} value={brief.ref_10k} onChange={(e) => patch({ ref_10k: e.target.value })} placeholder="38:00" />
      </label>
      <p className="muted small">Il donne les allures de toutes les séances. Sans lui, elles parlent en effort.</p>
    </fieldset>
  );
}

/* --- Étape 4 : envies ------------------------------------------------------------------- */

function WishStep({ brief, patch }: StepProps) {
  return (
    <>
      <fieldset>
        <legend>Mes envies</legend>
        <div className="row">
          <label className="field">
            Insister sur
            <select className="input" value={brief.emphasis} onChange={(e) => patch({ emphasis: e.target.value as CoreSport | "" })}>
              <option value="">Rien en particulier</option>
              {CORE_SPORTS.map((sport) => (
                <option key={sport} value={sport}>
                  {SPORTS[sport].label} : une séance de plus
                </option>
              ))}
            </select>
          </label>
          <label className="field">
            Renfo par semaine
            <select className="input" value={brief.strength} onChange={(e) => patch({ strength: Number(e.target.value) })}>
              <option value={0}>Aucun</option>
              <option value={1}>1 séance</option>
              <option value={2}>2 séances</option>
            </select>
          </label>
        </div>
        <label className="check">
          <input type="checkbox" checked={brief.trail} onChange={(e) => patch({ trail: e.target.checked })} />
          Sorties longues en trail
        </label>
        <p className="muted small">Ces envies passent après le reste : si la semaine est trop pleine, elles sont laissées de côté.</p>
      </fieldset>
      <fieldset>
        <legend>Liens</legend>
        <PlanLinks streakId={brief.streak_id} contractId={brief.contract_id} onChange={patch} />
      </fieldset>
    </>
  );
}

/* --- Étape 5 : aperçu ------------------------------------------------------------------- */

function PreviewView({ preview }: { preview: PlanPreview }) {
  const { weeks, checks, advice } = preview;
  const peak = Math.max(...weeks.map((w) => w.minutes), 1);
  const last = weeks[weeks.length - 1];
  return (
    <div className="section">
      <p>
        <strong>{weeks.length} semaines</strong>, du {formatDay(weeks[0].monday)} au {formatDay(addDays(last.monday, 6))}. Semaine la plus chargée : {durationText(peak)}.
      </p>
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
              </summary>
              <p className="small muted">{week.focus}</p>
              <ul className="plain">
                {week.sessions.map((session) => (
                  <li key={`${session.date}-${session.title}`} className="preview-session">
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
      <p className="muted small">Rien n'est encore enregistré. Une fois créé, le plan se modifie séance par séance.</p>
    </div>
  );
}
