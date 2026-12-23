/**
 * Une séance du plan en étapes Garmin : la voir telle que la montre la verra, et la modifier
 * étape par étape.
 *
 * Une séance du plan est figée (pas de fourchette) : sa durée et son texte se déduisent des
 * étapes, côté serveur, avec les repères du plan (allure visée, FTP, 400 m). L'aperçu se
 * recalcule pendant la saisie, comme dans la banque.
 */

import type { FormEvent } from "react";
import { useMemo, useState } from "react";

import type { Block, SessionRole, TrainingSession } from "../api/types";
import { useLibrary, useSessionPreview, useSessionWatch, useUpdateSession } from "../hooks/useTraining";
import { INTENSITIES, isBankRole, sportOf, starterBlocks } from "../lib/blocks";
import { shortTime } from "../lib/dates";
import { errorMessage } from "../lib/status";
import { ROLES, durationText } from "../lib/training";
import { BlockEditor } from "./BlockEditor";
import { WatchSteps } from "./WatchSteps";

/** Volet replié « Sur la montre » : la vue n'est demandée au serveur qu'à l'ouverture. */
export function SessionWatch({ session }: { session: TrainingSession }) {
  const [open, setOpen] = useState(false);
  const watch = useSessionWatch(session.id, open);
  if (session.blocks.length === 0) return null;
  return (
    // `onToggle` : l'équivalent de `@toggle` en Vue ; on lit l'état réel de l'élément.
    <details className="session-watch" onToggle={(e) => setOpen(e.currentTarget.open)}>
      <summary className="small">Sur la montre</summary>
      {watch.isError ? <p className="error">{errorMessage(watch.error)}</p> : watch.data ? <WatchSteps watch={watch.data} /> : <p className="muted small">Calcul…</p>}
    </details>
  );
}

interface FormProps {
  session: TrainingSession;
  onDone: () => void;
  /** Revenir au texte libre (le formulaire d'avant). */
  onText: () => void;
}

interface StepsInput {
  role: SessionRole;
  title: string;
  blocks: Block[];
  hard: boolean;
  time: string | null;
}

export function SessionStepsForm({ session, onDone, onText }: FormProps) {
  const library = useLibrary();
  const update = useUpdateSession(session.id);
  if (library.isPending) return <p className="muted small">Chargement…</p>;
  if (library.isError) return <p className="error">{errorMessage(library.error)}</p>;
  const zones = library.data.zones;
  // Une séance écrite à la main n'a pas d'étapes : on part de la trame habituelle du sport.
  const blocks = session.blocks.length > 0 ? session.blocks : starterBlocks(sportOf(session.role), zones);
  return (
    <StepsForm
      initial={{ role: session.role, title: session.title, blocks, hard: session.hard, time: session.time }}
      session={session}
      zones={zones}
      pending={update.isPending}
      error={update.error}
      onSubmit={(input) => update.mutate(input, { onSuccess: onDone })}
      onCancel={onDone}
      onText={onText}
    />
  );
}

interface InnerProps {
  initial: StepsInput;
  session: TrainingSession;
  zones: Parameters<typeof starterBlocks>[1];
  pending: boolean;
  error: Error | null;
  onSubmit: (input: StepsInput) => void;
  onCancel: () => void;
  onText: () => void;
}

function StepsForm({ initial, session, zones, pending, error, onSubmit, onCancel, onText }: InnerProps) {
  const [form, setForm] = useState(initial);
  const sport = sportOf(form.role);
  // `useMemo` : le même objet tant que le type et les étapes ne changent pas, pour l'attente avant envoi.
  const asked = useMemo(() => ({ role: form.role, blocks: form.blocks }), [form.role, form.blocks]);
  const preview = useSessionPreview(session.id, asked);
  const set = (patch: Partial<StepsInput>) => setForm((prev) => ({ ...prev, ...patch }));

  function submit(event: FormEvent) {
    event.preventDefault();
    onSubmit(form);
  }

  return (
    <form className="session-panel session-steps" onSubmit={submit}>
      <div className="row">
        <label className="field">
          Type
          <select
            className="input"
            value={form.role}
            onChange={(e) => {
              const role = e.target.value as SessionRole;
              // Changer de sport repart de la trame du nouveau sport : les intensités ne se traduisent pas.
              set(sportOf(role) === sport ? { role } : { role, blocks: starterBlocks(sportOf(role), zones) });
            }}
          >
            {ROLES.filter(({ role }) => isBankRole(role)).map(({ role, label }) => (
              <option key={role} value={role}>
                {label}
              </option>
            ))}
          </select>
        </label>
        <label className="field grow">
          Titre
          <input className="input" required maxLength={120} value={form.title} onChange={(e) => set({ title: e.target.value })} />
        </label>
      </div>
      <BlockEditor blocks={form.blocks} sport={sport} zones={zones} onChange={(blocks) => set({ blocks })} />
      <section className="session-preview" aria-live="polite">
        {preview.isError ? (
          <p className="error">{errorMessage(preview.error)}</p>
        ) : preview.data ? (
          <>
            <p className="facts small muted">
              <span>{durationText(preview.data.duration)}</span>
              <span>{INTENSITIES[preview.data.intensity]}</span>
            </p>
            <h3 className="small">Sur la montre</h3>
            <WatchSteps watch={preview.data.watch} />
          </>
        ) : (
          <p className="muted small">Calcul…</p>
        )}
      </section>
      <div className="row">
        <label className="field">
          Heure (facultatif)
          <input type="time" className="input" value={form.time ? shortTime(form.time) : ""} onChange={(e) => set({ time: e.target.value ? `${e.target.value}:00` : null })} />
        </label>
      </div>
      <label className="check">
        <input type="checkbox" checked={form.hard} onChange={(e) => set({ hard: e.target.checked })} />
        Séance dure (jamais deux d'affilée)
      </label>
      {error && <p className="error">{errorMessage(error)}</p>}
      <div className="actions">
        <button type="submit" className="btn btn-primary" disabled={pending}>
          Enregistrer
        </button>
        <button type="button" className="btn" onClick={onCancel}>
          Annuler
        </button>
        <button type="button" className="btn" onClick={onText}>
          Écrire en texte libre
        </button>
      </div>
    </form>
  );
}
