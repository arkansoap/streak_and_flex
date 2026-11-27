/**
 * Les blocs vivants de la page d'un contrat : engagements (streaks rattachés), jalons,
 * tâches, journal de suivi.
 *
 * Engagements, jalons et journal passent par `useContractAction` : chaque appel renvoie le contrat à jour, que le
 * hook range dans le cache, et la page se redessine avec les nouvelles données.
 */

import type { FormEvent } from "react";
import { useState } from "react";
import { Link } from "react-router-dom";

import * as contractsApi from "../api/contracts";
import type { ContractDetail, Milestone } from "../api/types";
import { useContractAction } from "../hooks/useContracts";
import { useStreaks } from "../hooks/useStreaks";
import { useTasks } from "../hooks/useTasks";
import { formatDay, todayIso } from "../lib/dates";
import { errorMessage } from "../lib/status";
import { TaskList, TaskQuickAdd } from "./TaskRow";

interface Props {
  contract: ContractDetail;
}

/* --- Engagements ------------------------------------------------------------ */

export function Engagements({ contract }: Props) {
  const streaks = useStreaks();
  const [picked, setPicked] = useState("");
  const [detaching, setDetaching] = useState<number | null>(null);
  const [reason, setReason] = useState("");
  const attach = useContractAction((streakId: number) => contractsApi.attachStreak(contract.id, streakId));
  const detach = useContractAction((streakId: number) => contractsApi.detachStreak(contract.id, streakId, reason));

  // Sur un contrat signé et en cours, retirer un engagement change les termes : il faut un motif.
  const needsReason = !contract.actions.edit_terms && (contract.status === "active" || contract.status === "to_assess");
  const free = (streaks.data ?? []).filter((s) => !s.contract);

  function onDetach(streakId: number) {
    if (needsReason && detaching !== streakId) {
      setDetaching(streakId);
      setReason("");
      return;
    }
    detach.mutate(streakId, { onSuccess: () => setDetaching(null) });
  }

  return (
    <section className="panel section">
      <h2>Engagements</h2>
      <p className="muted small">Les streaks rattachés sont les rendez-vous réguliers avec ce contrat.</p>
      {contract.streaks.length === 0 && <p className="muted">Aucun streak rattaché.</p>}
      <ul className="plain rows">
        {contract.streaks.map((streak) => (
          <li key={streak.id}>
            <div className="line">
              <Link to={`/streaks/${streak.id}`} className="link-inline">
                {streak.emoji || "•"} {streak.name}
              </Link>
              <span className="muted small">
                🔥 {streak.current_streak} {streak.period === "week" ? "sem." : "j"}
                {streak.archived && " · archivé"}
              </span>
              {!contract.archived && (
                <button type="button" className="link" onClick={() => onDetach(streak.id)} disabled={detach.isPending}>
                  Retirer
                </button>
              )}
            </div>
            {detaching === streak.id && (
              <div className="row">
                <label className="field grow">
                  Motif (ce retrait est un avenant)
                  <input className="input" value={reason} onChange={(e) => setReason(e.target.value)} />
                </label>
                <button type="button" className="btn" onClick={() => onDetach(streak.id)} disabled={!reason.trim() || detach.isPending}>
                  Retirer par avenant
                </button>
                <button type="button" className="btn" onClick={() => setDetaching(null)}>
                  Annuler
                </button>
              </div>
            )}
          </li>
        ))}
      </ul>
      {detach.isError && <p className="error">{errorMessage(detach.error)}</p>}

      {!contract.archived && (
        <div className="row">
          {free.length > 0 && (
            <>
              <label className="field grow">
                Rattacher un streak existant
                <select className="input" value={picked} onChange={(e) => setPicked(e.target.value)}>
                  <option value="">Choisir…</option>
                  {free.map((streak) => (
                    <option key={streak.id} value={streak.id}>
                      {streak.emoji} {streak.name}
                    </option>
                  ))}
                </select>
              </label>
              <button type="button" className="btn" disabled={!picked || attach.isPending} onClick={() => attach.mutate(Number(picked), { onSuccess: () => setPicked("") })}>
                Rattacher
              </button>
            </>
          )}
          <Link to={`/streaks/new?contract=${contract.id}`} className="btn">
            + Créer un streak
          </Link>
        </div>
      )}
      {attach.isError && <p className="error">{errorMessage(attach.error)}</p>}
    </section>
  );
}

/* --- Jalons ----------------------------------------------------------------- */

type MilestonePatch = { title?: string; due_date?: string | null; done?: boolean };

export function Milestones({ contract }: Props) {
  const editable = contract.actions.milestones;
  const [title, setTitle] = useState("");
  const [due, setDue] = useState("");
  const add = useContractAction(() => contractsApi.addMilestone(contract.id, title, due || null));
  const update = useContractAction(({ id, patch }: { id: number; patch: MilestonePatch }) => contractsApi.updateMilestone(contract.id, id, patch));
  const remove = useContractAction((id: number) => contractsApi.deleteMilestone(contract.id, id));
  const milestones = contract.attempt.milestones;
  const error = add.error ?? update.error ?? remove.error;

  function onAdd(event: FormEvent) {
    event.preventDefault();
    add.mutate(undefined, {
      onSuccess: () => {
        setTitle("");
        setDue("");
      },
    });
  }

  return (
    <section className="panel section">
      <h2>
        Jalons
        {milestones.length > 0 && (
          <span className="muted small">
            {contract.milestones_done}/{contract.milestones_total}
          </span>
        )}
      </h2>
      <p className="muted small">
        Les étapes clés. Elles se réajustent librement{contract.attempt.signed_at ? " : chaque changement est noté dans le journal." : "."}
      </p>
      {milestones.length === 0 && <p className="muted">Aucun jalon.</p>}
      <ul className="plain milestones">
        {milestones.map((milestone) => (
          <MilestoneRow
            key={milestone.id}
            milestone={milestone}
            editable={editable}
            onPatch={(patch) => update.mutate({ id: milestone.id, patch })}
            onRemove={() => remove.mutate(milestone.id)}
          />
        ))}
      </ul>
      {error ? <p className="error">{errorMessage(error)}</p> : null}
      {editable && (
        <form className="row" onSubmit={onAdd}>
          <label className="field grow">
            Nouveau jalon
            <input className="input" maxLength={200} value={title} onChange={(e) => setTitle(e.target.value)} placeholder="Test VMA, première version en ligne…" />
          </label>
          <label className="field">
            Pour le (facultatif)
            <input type="date" className="input" value={due} onChange={(e) => setDue(e.target.value)} />
          </label>
          <button type="submit" className="btn" disabled={!title.trim() || add.isPending}>
            Ajouter
          </button>
        </form>
      )}
    </section>
  );
}

interface RowProps {
  milestone: Milestone;
  editable: boolean;
  onPatch: (patch: MilestonePatch) => void;
  onRemove: () => void;
}

/**
 * Une ligne de jalon. Titre et date sont des champs « non contrôlés » (`defaultValue`) :
 * le navigateur garde la saisie, et on n'enregistre qu'à la sortie du champ (`onBlur`), si
 * la valeur a changé. Enregistrer à chaque frappe écrirait une trace au journal par caractère.
 * La `key` contient la valeur du serveur : quand elle change, React recrée le champ à jour.
 */
function MilestoneRow({ milestone, editable, onPatch, onRemove }: RowProps) {
  const done = milestone.done_on !== null;
  const late = !done && milestone.due_date !== null && milestone.due_date < todayIso();

  if (!editable) {
    return (
      <li className={`milestone ${done ? "done" : ""}`}>
        <span aria-hidden="true">{done ? "✓" : "○"}</span>
        <span className="milestone-text">{milestone.title}</span>
        <span className="muted small">
          {done ? `atteint le ${formatDay(milestone.done_on ?? "")}` : milestone.due_date ? `prévu le ${formatDay(milestone.due_date)}` : "non atteint"}
        </span>
      </li>
    );
  }
  return (
    <li className={`milestone ${done ? "done" : ""}`}>
      <input type="checkbox" checked={done} onChange={(e) => onPatch({ done: e.target.checked })} aria-label={`Jalon atteint : ${milestone.title}`} />
      <input
        key={`title-${milestone.title}`}
        className="input milestone-title"
        defaultValue={milestone.title}
        maxLength={200}
        aria-label="Intitulé du jalon"
        onBlur={(e) => {
          const value = e.target.value.trim();
          if (value && value !== milestone.title) onPatch({ title: value });
          else e.target.value = milestone.title;
        }}
      />
      <input
        key={`due-${milestone.due_date}`}
        type="date"
        className="input milestone-date"
        defaultValue={milestone.due_date ?? ""}
        aria-label={`Date du jalon ${milestone.title}`}
        onBlur={(e) => {
          const value = e.target.value || null;
          if (value !== milestone.due_date) onPatch({ due_date: value });
        }}
      />
      <span className={`small milestone-state ${late ? "error" : "muted"}`}>{done ? "atteint" : late ? "en retard" : ""}</span>
      <button type="button" className="link" onClick={onRemove} aria-label={`Retirer le jalon ${milestone.title}`}>
        Retirer
      </button>
    </li>
  );
}

/* --- Tâches ----------------------------------------------------------------- */

/** Les tâches ouvertes rattachées à ce contrat. Elles vivent dans la todo : ici on ne voit que les siennes. */
export function ContractTasks({ contract }: Props) {
  const tasks = useTasks({ contractId: contract.id });
  return (
    <section className="panel section">
      <h2>
        Tâches
        {tasks.data && tasks.data.length > 0 && <span className="muted small">{tasks.data.length}</span>}
        <Link to="/taches" className="link-inline small">
          Toute la todo
        </Link>
      </h2>
      <p className="muted small">Ce qu'il ne faut pas oublier pour ce contrat. Les étapes clés, elles, sont des jalons.</p>
      {tasks.isError && <p className="error">{errorMessage(tasks.error)}</p>}
      {tasks.data && tasks.data.length > 0 && <TaskList tasks={tasks.data} showContract={false} />}
      {!contract.archived && <TaskQuickAdd defaults={{ contract_id: contract.id }} placeholder="Ajouter une tâche pour ce contrat…" />}
    </section>
  );
}

/* --- Journal ---------------------------------------------------------------- */

export function Journal({ contract }: Props) {
  const [text, setText] = useState("");
  const add = useContractAction(() => contractsApi.addNote(contract.id, text));
  const remove = useContractAction((entryId: number) => contractsApi.deleteNote(contract.id, entryId));

  function onAdd(event: FormEvent) {
    event.preventDefault();
    add.mutate(undefined, { onSuccess: () => setText("") });
  }

  return (
    <section className="panel section">
      <h2>Journal de suivi</h2>
      <form className="section" onSubmit={onAdd}>
        <label className="field">
          Note du jour
          <textarea className="input" rows={2} value={text} onChange={(e) => setText(e.target.value)} placeholder="Ce que j'ai fait, ce qui bloque, ce que je réajuste." />
        </label>
        {add.isError && <p className="error">{errorMessage(add.error)}</p>}
        <div className="actions">
          <button type="submit" className="btn" disabled={!text.trim() || add.isPending}>
            Ajouter au journal
          </button>
        </div>
      </form>
      {contract.journal.length === 0 && <p className="muted">Le journal est vide.</p>}
      <ul className="plain journal">
        {contract.journal.map((entry) => (
          <li key={entry.id} className={entry.automatic ? "journal-auto" : ""}>
            <span className="journal-date">{formatDay(entry.date)}</span>
            <span className="journal-text">{entry.text}</span>
            {!entry.automatic && (
              <button type="button" className="link" onClick={() => remove.mutate(entry.id)} aria-label="Supprimer cette note">
                Supprimer
              </button>
            )}
          </li>
        ))}
      </ul>
    </section>
  );
}
