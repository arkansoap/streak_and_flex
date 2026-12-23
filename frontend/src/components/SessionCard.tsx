/**
 * Une séance du plan : ce qu'il y a à faire, les quatre réponses, et, une fois ouverte,
 * de quoi la déplacer, la modifier ou la retirer.
 *
 * Même composant sur la page Aujourd'hui (`open` d'office : on est là pour répondre) et dans
 * la semaine (fermé : on parcourt). Les règles restent au serveur : il refuse de toucher à
 * une séance déjà traitée, l'interface se contente de ne pas proposer les boutons.
 */

import type { FormEvent } from "react";
import { useState } from "react";
import { Link, useLocation } from "react-router-dom";

import type { SessionInput, SessionResult, TrainingPlan, TrainingSession } from "../api/types";
import { useDeleteSession, useSetResult, useSwapOptions, useSwapSession, useUpdateSession } from "../hooks/useTraining";
import { WEEKDAY_SHORT, addDays, formatShort, mondayOf, shortTime, todayIso } from "../lib/dates";
import { durationRange, isBankRole } from "../lib/blocks";
import { SessionStepsForm, SessionWatch } from "./SessionSteps";
import { errorMessage } from "../lib/status";
import { RESULTS, ROLES, SPORTS, durationText } from "../lib/training";

interface Props {
  session: TrainingSession;
  plan: Pick<TrainingPlan, "streak" | "start_date" | "end_date">;
  open?: boolean;
  /** Montre le jour : utile hors de la vue semaine (séances en retard). */
  showDate?: boolean;
}

/** Les modes du bas de carte s'excluent : une seule valeur plutôt que trois booléens. */
type Mode = "none" | "move" | "edit" | "swap" | "delete";

export function SessionCard({ session, plan, open: initiallyOpen = false, showDate = false }: Props) {
  const [open, setOpen] = useState(initiallyOpen);
  const sport = SPORTS[session.sport];
  const result = RESULTS[session.result];
  const moved = session.date !== session.planned_date;

  return (
    <article className={`session session-${session.sport} ${session.result !== "todo" ? "treated" : ""}`}>
      <button type="button" className="session-line" aria-expanded={open} onClick={() => setOpen(!open)}>
        <span className="emoji" aria-hidden="true">
          {sport.emoji}
        </span>
        <span className="session-title">
          <span className="sr-only">{sport.label} : </span>
          {session.title}
        </span>
        <span className="session-meta small muted">
          {showDate && <span>{formatShort(session.date)}</span>}
          {session.time && <span>{shortTime(session.time)}</span>}
          {session.duration > 0 && <span>{durationText(session.duration)}</span>}
          {session.hard && session.sport !== "race" && <span className="badge badge-neutral">dure</span>}
          {moved && <span className="badge badge-neutral">prévue {formatShort(session.planned_date)}</span>}
          {session.late && <span className="badge badge-warning">à traiter</span>}
          {session.result !== "todo" && <span className={`badge badge-${result.tone}`}>{result.label}</span>}
        </span>
      </button>
      {open && <SessionBody session={session} plan={plan} />}
    </article>
  );
}

function SessionBody({ session, plan }: Pick<Props, "session" | "plan">) {
  const [mode, setMode] = useState<Mode>("none");
  const setResult = useSetResult(session.id);
  const { pathname, search } = useLocation();
  const inBank = session.sport !== "race" && session.sport !== "recovery";
  const todo = session.result === "todo";
  const future = session.date > todayIso();
  const toggle = (next: Mode) => setMode(mode === next ? "none" : next);

  return (
    <div className="session-body">
      {session.content && <p className="session-content">{session.content}</p>}
      <SessionWatch session={session} />
      {session.note && <p className="small muted">Note : {session.note}</p>}

      {!future && <ResultPicker session={session} plan={plan} pending={setResult.isPending} onPick={(value) => setResult.mutate({ result: value })} />}
      {setResult.isError && <p className="error">{errorMessage(setResult.error)}</p>}

      {todo ? (
        <div className="actions">
          <button type="button" className="btn" aria-pressed={mode === "move"} onClick={() => toggle("move")}>
            Déplacer
          </button>
          <button type="button" className="btn" aria-pressed={mode === "edit"} onClick={() => toggle("edit")}>
            Modifier
          </button>
          {inBank && (
            <button type="button" className="btn" aria-pressed={mode === "swap"} onClick={() => toggle("swap")}>
              Remplacer
            </button>
          )}
          {session.sport !== "race" && (
            <button type="button" className="btn btn-danger" aria-pressed={mode === "delete"} onClick={() => toggle("delete")}>
              Retirer
            </button>
          )}
        </div>
      ) : (
        <NoteForm session={session} />
      )}

      {todo && mode === "move" && <MovePanel session={session} plan={plan} onDone={() => setMode("none")} />}
      {todo && mode === "edit" && <EditForm session={session} onDone={() => setMode("none")} />}
      {todo && mode === "swap" && <SwapPanel session={session} onDone={() => setMode("none")} />}
      {todo && mode === "delete" && <DeletePanel session={session} onCancel={() => setMode("none")} />}
      {inBank && (
        <Link to={`/entrainement/banque/nouvelle?seance=${session.id}`} state={{ back: `${pathname}${search}` }} className="link link-left small">
          Ajouter cette séance à la banque
        </Link>
      )}
    </div>
  );
}

interface PickerProps extends Pick<Props, "session" | "plan"> {
  pending: boolean;
  onPick: (result: SessionResult) => void;
}

/** Les quatre réponses. Recliquer sur celle qui est choisie l'annule, comme pour un streak. */
function ResultPicker({ session, plan, pending, onPick }: PickerProps) {
  const { streak } = plan;
  const choices = [
    { value: "done", label: "Comme prévu", hint: "" },
    { value: "adapted", label: "Version allégée", hint: streak?.simplified_label ?? "" },
    { value: "minimum", label: "Le minimum", hint: streak?.minimum_label ?? "" },
    { value: "skipped", label: "Pas faite", hint: "" },
  ] as const satisfies readonly { value: SessionResult; label: string; hint: string }[];

  return (
    <div className="results" role="group" aria-label={`Résultat de la séance ${session.title}`}>
      {choices.map(({ value, label, hint }) => {
        const selected = session.result === value;
        return (
          <button
            key={value}
            type="button"
            className={`result ${selected ? "selected" : ""}`}
            aria-pressed={selected}
            disabled={pending}
            onClick={() => onPick(selected ? "todo" : value)}
          >
            <span className="result-label">{label}</span>
            {hint && <span className="result-hint">{hint}</span>}
          </button>
        );
      })}
    </div>
  );
}

/** Deux appuis : Déplacer, puis le jour. Les autres semaines passent par le calendrier. */
function MovePanel({ session, plan, onDone }: Pick<Props, "session" | "plan"> & { onDone: () => void }) {
  const update = useUpdateSession(session.id);
  const monday = mondayOf(session.date);
  const move = (date: string) => update.mutate({ date }, { onSuccess: onDone });

  return (
    <div className="session-panel">
      <p className="small muted">Nouveau jour, dans la semaine :</p>
      <div className="move-days" role="group" aria-label="Jour de la séance">
        {WEEKDAY_SHORT.map((name, index) => {
          const date = addDays(monday, index);
          return (
            <button key={date} type="button" className="btn" disabled={date === session.date || update.isPending} onClick={() => move(date)}>
              <span>
                {name} {Number(date.slice(8))}
              </span>
            </button>
          );
        })}
      </div>
      <label className="field">
        Ou une autre date du plan
        <input
          type="date"
          className="input"
          min={plan.start_date}
          max={plan.end_date}
          defaultValue=""
          onChange={(event) => event.target.value && event.target.value !== session.date && move(event.target.value)}
        />
      </label>
      {update.isError && <p className="error">{errorMessage(update.error)}</p>}
    </div>
  );
}

/**
 * Modifier : en étapes pour tout ce qui va sur la montre, en texte libre pour une course ou une
 * récupération, ou si on le choisit (le texte remplace alors les étapes).
 */
function EditForm({ session, onDone }: { session: TrainingSession; onDone: () => void }) {
  const update = useUpdateSession(session.id);
  const [steps, setSteps] = useState(isBankRole(session.role));
  const { title, content, duration, hard, time, role } = session;
  if (steps) return <SessionStepsForm session={session} onDone={onDone} onText={() => setSteps(false)} />;
  return (
    <SessionForm
      initial={{ date: session.date, title, content, duration, hard, time, role }}
      submitLabel="Enregistrer"
      lockRole={session.sport === "race"}
      pending={update.isPending}
      error={update.error}
      onSubmit={(input) => {
        // La date se change par « Déplacer » : on n'envoie que le reste.
        const { date: _date, ...patch } = input;
        update.mutate(patch, { onSuccess: onDone });
      }}
      onCancel={onDone}
      onSteps={isBankRole(session.role) ? () => setSteps(true) : undefined}
    />
  );
}

interface FormProps {
  initial: SessionInput;
  submitLabel: string;
  lockRole?: boolean;
  pending: boolean;
  error: Error | null;
  onSubmit: (input: SessionInput) => void;
  onCancel: () => void;
  /** Passer à l'écriture en étapes ; absent quand la séance ne s'y prête pas. */
  onSteps?: () => void;
}

/** Formulaire d'une séance, pour modifier comme pour ajouter. */
export function SessionForm({ initial, submitLabel, lockRole, pending, error, onSubmit, onCancel, onSteps }: FormProps) {
  const [form, setForm] = useState(initial);
  function set<K extends keyof SessionInput>(key: K, value: SessionInput[K]) {
    setForm((prev) => ({ ...prev, [key]: value }));
  }
  function submit(event: FormEvent) {
    event.preventDefault();
    onSubmit(form);
  }

  return (
    <form className="session-panel" onSubmit={submit}>
      <div className="row">
        {!lockRole && (
          <label className="field">
            Type
            <select className="input" value={form.role} onChange={(e) => set("role", e.target.value as SessionInput["role"])}>
              {ROLES.map(({ role, label }) => (
                <option key={role} value={role}>
                  {label}
                </option>
              ))}
            </select>
          </label>
        )}
        <label className="field grow">
          Titre
          <input className="input" required maxLength={120} value={form.title} onChange={(e) => set("title", e.target.value)} />
        </label>
      </div>
      <label className="field">
        Contenu
        <textarea className="input" rows={3} value={form.content} onChange={(e) => set("content", e.target.value)} />
      </label>
      <div className="row">
        <label className="field">
          Durée (min)
          <input type="number" className="input" min={0} max={1440} step={5} value={form.duration} onChange={(e) => set("duration", Number(e.target.value))} />
        </label>
        <label className="field">
          Heure (facultatif)
          <input type="time" className="input" value={form.time ? shortTime(form.time) : ""} onChange={(e) => set("time", e.target.value ? `${e.target.value}:00` : null)} />
        </label>
      </div>
      <label className="check">
        <input type="checkbox" checked={form.hard} onChange={(e) => set("hard", e.target.checked)} />
        Séance dure (jamais deux d'affilée)
      </label>
      {error && <p className="error">{errorMessage(error)}</p>}
      <div className="actions">
        <button type="submit" className="btn btn-primary" disabled={pending}>
          {submitLabel}
        </button>
        <button type="button" className="btn" onClick={onCancel}>
          Annuler
        </button>
        {onSteps && (
          <button type="button" className="btn" onClick={onSteps}>
            Écrire en étapes
          </button>
        )}
      </div>
    </form>
  );
}

/**
 * Changer le contenu sans toucher au jour : « Autre proposition » laisse l'app choisir une séance
 * équivalente (on peut recliquer), la liste laisse choisir n'importe quelle séance du même sport.
 */
function SwapPanel({ session, onDone }: { session: TrainingSession; onDone: () => void }) {
  const swap = useSwapSession(session.id);
  const options = useSwapOptions(session.id);
  const [text, setText] = useState("");
  const [longer, setLonger] = useState(false);
  const words = text.toLowerCase().split(/\s+/).filter(Boolean);
  const found = (options.data ?? []).filter(({ fits, template }) => {
    const haystack = [template.title, ...template.lines].join(" ").toLowerCase();
    return (fits || longer) && words.every((word) => haystack.includes(word));
  });

  return (
    <div className="session-panel">
      <div className="actions">
        <button type="button" className="btn btn-primary" disabled={swap.isPending} onClick={() => swap.mutate(null)}>
          Autre proposition
        </button>
        <button type="button" className="btn" onClick={onDone}>
          Garder celle-ci
        </button>
      </div>
      {swap.isError && <p className="error">{errorMessage(swap.error)}</p>}
      <p className="small muted">Ou choisis dans la banque ({durationText(session.duration)} prévues) :</p>
      <div className="row">
        <label className="field grow">
          Chercher
          <input type="search" className="input" value={text} onChange={(e) => setText(e.target.value)} />
        </label>
        <label className="check">
          <input type="checkbox" checked={longer} onChange={(e) => setLonger(e.target.checked)} />
          Montrer aussi les plus longues
        </label>
      </div>
      {options.isPending && <p className="muted">Chargement…</p>}
      {options.isError && <p className="error">{errorMessage(options.error)}</p>}
      {options.data && found.length === 0 && <p className="muted small">Aucune séance avec ces critères.</p>}
      <ul className="plain swap-options">
        {found.map(({ template }) => (
          <li key={template.key}>
            <div>
              <strong>{template.title}</strong>
              {template.favorite && <span aria-label="favorite"> ★</span>}
              <span className="small muted swap-detail">
                {durationRange(template)} · {template.is_hard ? "dure · " : ""}
                {template.lines.join(" · ")}
              </span>
            </div>
            <button type="button" className="btn" aria-label={`Choisir ${template.title}`} disabled={swap.isPending} onClick={() => swap.mutate(template.key, { onSuccess: onDone })}>
              Choisir
            </button>
          </li>
        ))}
      </ul>
    </div>
  );
}

function DeletePanel({ session, onCancel }: { session: TrainingSession; onCancel: () => void }) {
  const remove = useDeleteSession(session.id);
  return (
    <div className="session-panel">
      <p>Retirer cette séance du plan ? Si le jour se vide, une récupération prend sa place.</p>
      {remove.isError && <p className="error">{errorMessage(remove.error)}</p>}
      <div className="actions">
        <button type="button" className="btn btn-danger" disabled={remove.isPending} onClick={() => remove.mutate()}>
          Retirer
        </button>
        <button type="button" className="btn" onClick={onCancel}>
          Garder
        </button>
      </div>
    </div>
  );
}

/** Une note sur une séance traitée : renvoie le même résultat avec le texte. */
function NoteForm({ session }: { session: TrainingSession }) {
  const save = useSetResult(session.id);
  const [note, setNote] = useState(session.note);
  return (
    <form
      className="quick-add"
      onSubmit={(event) => {
        event.preventDefault();
        save.mutate({ result: session.result, note });
      }}
    >
      <input className="input" aria-label="Note sur la séance" placeholder="Ressenti, détails…" value={note} onChange={(e) => setNote(e.target.value)} />
      <button type="submit" className="btn" disabled={save.isPending || note === session.note}>
        Noter
      </button>
      {save.isError && <p className="error">{errorMessage(save.error)}</p>}
    </form>
  );
}
