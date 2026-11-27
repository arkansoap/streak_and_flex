/**
 * Une tâche : case à cocher, intitulé, date, drapeaux, et un éditeur qui se déplie.
 * `TaskQuickAdd` est le champ d'ajout rapide (l'intitulé seul suffit) ; `TaskList` les
 * assemble. Utilisés par la page Tâches, la matrice, la page Aujourd'hui et la page d'un contrat.
 */

import type { FormEvent } from "react";
import { useState } from "react";
import { Link } from "react-router-dom";

import type { ContractRef, Task, TaskInput, TaskPatch } from "../api/types";
import { useGoogleStatus } from "../hooks/useAgenda";
import { useContracts } from "../hooks/useContracts";
import { useCreateTask, useDeleteTask, useUpdateTask } from "../hooks/useTasks";
import { errorMessage } from "../lib/status";
import { dueOf } from "../lib/tasks";

interface RowProps {
  task: Task;
  /** Masque le lien vers le contrat quand on est déjà sur sa page. */
  showContract?: boolean;
}

export function TaskRow({ task, showContract = true }: RowProps) {
  const [open, setOpen] = useState(false);
  const update = useUpdateTask();
  const due = dueOf(task);
  const patch = (changes: TaskPatch) => update.mutate({ id: task.id, patch: changes });
  // Une urgence qui vient de la date ne se retire pas à la main : il faut changer la date.
  const urgentByDate = task.urgent && !task.urgent_flag;

  return (
    <li className={`task ${task.done ? "done" : ""}`}>
      <div className="task-line">
        <input type="checkbox" checked={task.done} onChange={(e) => patch({ done: e.target.checked })} aria-label={`Fait : ${task.title}`} />
        <button type="button" className="task-title" onClick={() => setOpen(!open)} aria-expanded={open} title="Ouvrir pour modifier">
          {task.title}
        </button>
        <span className="task-meta">
          {due && <span className={`badge badge-${due.tone}`}>{due.label}</span>}
          {showContract && task.contract && (
            <Link to={`/contrats/${task.contract.id}`} className="contract-link small">
              {task.contract.emoji || "📜"} {task.contract.title}
            </Link>
          )}
          {task.send_to_google && <span className="muted small">{task.needs_sync ? "Google : en attente" : "dans Google"}</span>}
          {!task.done && (
            <>
              <button type="button" className={`flag ${task.important ? "on" : ""}`} aria-pressed={task.important} onClick={() => patch({ important: !task.important })} title={task.important ? "Important : cliquer pour retirer" : "Marquer comme important"}>
                ★<span className="sr-only">Important</span>
              </button>
              <button
                type="button"
                className={`flag ${task.urgent ? "on" : ""}`}
                aria-pressed={task.urgent}
                disabled={urgentByDate}
                onClick={() => patch({ urgent_flag: !task.urgent_flag })}
                title={urgentByDate ? "Urgent par sa date" : task.urgent_flag ? "Urgent : cliquer pour retirer" : "Marquer comme urgent"}
              >
                ⚡<span className="sr-only">Urgent</span>
              </button>
            </>
          )}
        </span>
      </div>
      {update.isError && <p className="error">{errorMessage(update.error)}</p>}
      {open && <TaskEditor task={task} onClose={() => setOpen(false)} />}
    </li>
  );
}

function TaskEditor({ task, onClose }: { task: Task; onClose: () => void }) {
  const contracts = useContracts();
  const google = useGoogleStatus();
  const update = useUpdateTask();
  const remove = useDeleteTask();
  const [form, setForm] = useState({
    title: task.title,
    notes: task.notes,
    due_date: task.due_date,
    contract_id: task.contract?.id ?? null,
    send_to_google: task.send_to_google,
  });
  // `typeof form` : le type de l'objet ci-dessus, sans l'écrire une seconde fois.
  function set<K extends keyof typeof form>(key: K, value: (typeof form)[K]) {
    setForm((prev) => ({ ...prev, [key]: value }));
  }

  function onSubmit(event: FormEvent) {
    event.preventDefault();
    update.mutate({ id: task.id, patch: form }, { onSuccess: onClose });
  }

  function onDelete() {
    if (window.confirm(`Supprimer la tâche « ${task.title} » ?`)) remove.mutate(task.id);
  }

  // La liste ne propose que les contrats actifs ; on garde celui de la tâche s'il est archivé.
  // `ContractRef[]` : on n'a besoin que de l'id, du titre et de l'emoji, que les deux sources ont.
  const options: ContractRef[] = [...(contracts.data ?? [])];
  if (task.contract && !options.some((c) => c.id === task.contract?.id)) options.push(task.contract);
  const googleReady = google.data?.connected && google.data.tasks_enabled;

  return (
    <form className="task-editor" onSubmit={onSubmit}>
      <label className="field">
        Intitulé
        <input className="input" required maxLength={200} value={form.title} onChange={(e) => set("title", e.target.value)} />
      </label>
      <label className="field">
        Notes
        <textarea className="input" rows={2} value={form.notes} onChange={(e) => set("notes", e.target.value)} />
      </label>
      <div className="row">
        <label className="field">
          À faire le
          <input type="date" className="input" value={form.due_date ?? ""} onChange={(e) => set("due_date", e.target.value || null)} />
        </label>
        <label className="field grow">
          Contrat
          <select className="input" value={form.contract_id ?? ""} onChange={(e) => set("contract_id", e.target.value ? Number(e.target.value) : null)}>
            <option value="">Aucun : tâche libre</option>
            {options.map((c) => (
              <option key={c.id} value={c.id}>
                {c.emoji || "📜"} {c.title}
              </option>
            ))}
          </select>
        </label>
      </div>
      {google.data?.configured && (
        <label className="check">
          <input type="checkbox" checked={form.send_to_google} disabled={!googleReady && !form.send_to_google} onChange={(e) => set("send_to_google", e.target.checked)} />
          <span>
            Envoyer dans Google Tasks
            <span className="muted small">
              {" "}
              {googleReady ? (
                "envoyée automatiquement, avec la date mais sans heure"
              ) : (
                <>
                  : il faut d'abord (re)connecter Google depuis{" "}
                  <Link to="/taches/agenda" className="link-inline">
                    l'onglet Agenda
                  </Link>
                </>
              )}
            </span>
          </span>
        </label>
      )}
      {(update.error ?? remove.error) ? <p className="error">{errorMessage(update.error ?? remove.error)}</p> : null}
      <div className="actions">
        <button type="submit" className="btn btn-primary" disabled={update.isPending}>
          Enregistrer
        </button>
        <button type="button" className="btn" onClick={onClose}>
          Fermer
        </button>
        <button type="button" className="btn btn-danger" onClick={onDelete} disabled={remove.isPending}>
          Supprimer
        </button>
      </div>
    </form>
  );
}

/**
 * Ajout rapide : un intitulé, Entrée. `defaults` préremplit le reste (la date du jour
 * sur la page Aujourd'hui, le contrat sur sa page) sans rien demander de plus.
 */
export function TaskQuickAdd({ defaults = {}, placeholder = "Ajouter une tâche…" }: { defaults?: Omit<TaskInput, "title">; placeholder?: string }) {
  const [title, setTitle] = useState("");
  const create = useCreateTask();

  function onSubmit(event: FormEvent) {
    event.preventDefault();
    if (!title.trim()) return;
    create.mutate({ ...defaults, title }, { onSuccess: () => setTitle("") });
  }

  return (
    <form className="quick-add" onSubmit={onSubmit}>
      <input className="input" maxLength={200} value={title} onChange={(e) => setTitle(e.target.value)} placeholder={placeholder} aria-label="Nouvelle tâche" />
      <button type="submit" className="btn" disabled={!title.trim() || create.isPending}>
        Ajouter
      </button>
      {create.isError && <p className="error">{errorMessage(create.error)}</p>}
    </form>
  );
}

export function TaskList({ tasks, showContract = true }: { tasks: Task[]; showContract?: boolean }) {
  return (
    <ul className="plain tasks">
      {tasks.map((task) => (
        <TaskRow key={task.id} task={task} showContract={showContract} />
      ))}
    </ul>
  );
}
