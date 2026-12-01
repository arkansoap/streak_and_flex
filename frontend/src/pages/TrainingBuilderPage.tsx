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

import type { BriefDay, CoreSport, FixedSlot, PlanPreview, TrainingBrief } from "../api/types";
import { WeightBadge } from "../components/RaceWeight";
import { useBriefDefaults, useCreatePlan, useCurrentPlan, usePreview, useRaces } from "../hooks/useTraining";
import { addDays, formatDay, formatShort, mondayOf, shortTime, todayIso } from "../lib/dates";
import { WEIGHTS, emojiOf } from "../lib/races";
import { errorMessage } from "../lib/status";
import { CORE_SPORTS, PHASES, SPORTS, durationText } from "../lib/training";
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

/**
 * Le dossard principal se choisit ; les autres comptent d'office s'ils tombent dans le plan. La
 * liste exacte retenue vient du serveur, avec l'aperçu.
 */
function RacesField({ brief, patch }: StepProps) {
  const races = useRaces();
  if (races.isPending) return <p className="muted">Chargement des dossards…</p>;
  if (races.isError) return <p className="error">{errorMessage(races.error)}</p>;

  const coming = races.data.races.filter((race) => race.date >= brief.start);
  const maybes = coming.filter((race) => race.status === "maybe").length;
  const choices = coming.filter((race) => race.status === "main" || (brief.with_maybe && race.status === "maybe"));
  const main = coming.find((race) => race.id === brief.race_id);
  const end = main ? addDays(mondayOf(main.date), 13) : addDays(brief.start, brief.weeks * 7 - 1);
  const others = coming.filter((race) => race.id !== main?.id && race.date <= end && (race.status !== "maybe" || brief.with_maybe));

  return (
    <fieldset>
      <legend>Dossards</legend>
      <div className="row">
        <label className="field grow">
          Course principale
          <select className="input" value={brief.race_id ?? ""} onChange={(e) => patch({ race_id: e.target.value ? Number(e.target.value) : null })}>
            <option value="">Aucune : entretien</option>
            {/* Un envisagé choisi puis décoché reste affiché : sinon la liste montrerait autre chose que le choix. */}
            {[...choices, ...(main && !choices.includes(main) ? [main] : [])].map((race) => (
              <option key={race.id} value={race.id}>
                {formatDay(race.date)} · {race.label}
              </option>
            ))}
          </select>
        </label>
        {!main && (
          <label className="field">
            Durée (semaines)
            <input type="number" className="input" required min={4} max={52} value={brief.weeks} onChange={(e) => patch({ weeks: Number(e.target.value) })} />
          </label>
        )}
      </div>
      {maybes > 0 && (
        <label className="check">
          <input
            type="checkbox"
            checked={brief.with_maybe}
            onChange={(e) => patch({ with_maybe: e.target.checked, ...(!e.target.checked && main?.status === "maybe" && { race_id: null }) })}
          />
          Simuler avec mes dossards envisagés ({maybes})
        </label>
      )}
      {others.length > 0 && (
        <ul className="plain race-list small">
          {others.map((race) => (
            <li key={race.id}>
              <span aria-hidden="true">{emojiOf(race.discipline)}</span> {formatDay(race.date)} · {race.label} <WeightBadge race={race} />
              {race.status === "maybe" && <span className="badge badge-neutral">envisagé</span>}
            </li>
          ))}
        </ul>
      )}
      <p className="muted small">
        {others.length > 0 ? "Le plan allège avant ces courses et récupère après, selon leur poids. " : "Aucune autre course pendant ce plan. "}
        <Link to="/entrainement/dossards" className="link-inline">
          Gérer mes dossards
        </Link>
      </p>
    </fieldset>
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
        Ce jour-là, 15 à 30 min seulement : étirements, renfo doux, mini footing ou natation souple. Les autres jours, donne le temps dont tu disposes : l'app choisit le
        nombre de séances, de 3 à 15 par semaine selon ton volume. 0 min : jour fermé.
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
  const addSlot = () => onChange({ fixed: [...day.fixed, { sport: "swim", label: "", minutes: 60, time: null, hard: false }] });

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
              Temps disponible (min)
              <input type="number" className="input" min={0} max={1440} step={5} value={day.minutes} onChange={(e) => onChange({ minutes: Number(e.target.value) })} />
            </label>
            <label className="field">
              Séances
              <select className="input" value={day.limit ?? ""} disabled={day.minutes === 0} onChange={(e) => onChange({ limit: e.target.value === "" ? null : Number(e.target.value) })}>
                <option value="">Sans limite</option>
                <option value={1}>1 au plus</option>
                <option value={2}>2 au plus</option>
                <option value={3}>3 au plus</option>
              </select>
            </label>
            {day.fixed.length < 3 && day.minutes > 0 && (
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
                  {SPORTS[sport].label}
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
          Sorties longues en trail, une semaine sur deux
        </label>
        <p className="muted small">Ces envies passent après l'essentiel. L'aperçu dit ce qui n'a pas tenu dans tes journées.</p>
      </fieldset>
      <fieldset>
        <legend>Liens</legend>
        <PlanLinks streakId={brief.streak_id} contractId={brief.contract_id} onChange={patch} />
      </fieldset>
    </>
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
        <strong>{weeks.length} semaines</strong>, du {formatDay(weeks[0].monday)} au {formatDay(addDays(last.monday, 6))}. Semaine la plus chargée : {durationText(peak)}.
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
      <p className="muted small">Rien n'est encore enregistré. Une fois créé, le plan se modifie séance par séance.</p>
    </div>
  );
}
