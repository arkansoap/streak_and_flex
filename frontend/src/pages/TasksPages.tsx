/**
 * L'onglet Tâches : un gabarit commun (titre + trois vues) et deux de ses vues, la liste
 * et la matrice d'Eisenhower. La troisième vue est l'agenda Google (pages/AgendaPage.tsx).
 *
 * `TasksLayout` est une « route parente » : elle rend l'en-tête, puis `<Outlet />` à
 * l'endroit où React Router place la vue choisie (/taches, /taches/matrice, /taches/agenda).
 * C'est le même mécanisme que `Layout` pour toute l'app, un niveau plus bas : l'équivalent
 * des routes imbriquées (`children`) de Vue Router.
 *
 * Liste et matrice affichent les mêmes tâches : seule la répartition change. La case de la
 * matrice (`task.quadrant`) est calculée par le serveur ; le groupe de la liste (en retard,
 * aujourd'hui…) ne dépend que de `task.days`, il est donc fait ici.
 */

import { useState } from "react";
import { NavLink, Outlet } from "react-router-dom";

import type { Task, TaskQuadrant } from "../api/types";
import { TaskList, TaskQuickAdd } from "../components/TaskRow";
import { useTasks } from "../hooks/useTasks";
import { errorMessage } from "../lib/status";
import type { TaskGroup } from "../lib/tasks";
import { GROUPS, QUADRANTS, groupOf } from "../lib/tasks";

const tabClass = ({ isActive }: { isActive: boolean }) => `btn ${isActive ? "btn-active" : ""}`;

export function TasksLayout() {
  return (
    <>
      <header className="page-head">
        <h1>Tâches</h1>
        <div className="btn-group" role="group" aria-label="Vue">
          <NavLink to="/taches" end className={tabClass}>
            Liste
          </NavLink>
          <NavLink to="/taches/matrice" className={tabClass}>
            Matrice
          </NavLink>
          <NavLink to="/taches/agenda" className={tabClass}>
            Agenda
          </NavLink>
        </div>
      </header>
      <Outlet />
    </>
  );
}

export function TasksListPage() {
  const tasks = useTasks();
  const [showDone, setShowDone] = useState(false);
  // `enabled: showDone` : les tâches terminées ne sont demandées qu'une fois le bloc ouvert.
  const done = useTasks({ done: true, enabled: showDone });

  // `Record<TaskGroup, Task[]>` : un tableau par groupe, les quatre clés sont obligatoires.
  const groups: Record<TaskGroup, Task[]> = { late: [], today: [], upcoming: [], undated: [] };
  for (const task of tasks.data ?? []) groups[groupOf(task)].push(task);

  return (
    <div className="section tasks-page">
      <TaskQuickAdd />
      {tasks.isPending && <p className="muted">Chargement…</p>}
      {tasks.isError && <p className="error">{errorMessage(tasks.error)}</p>}
      {tasks.data && tasks.data.length === 0 && (
        <div className="empty">
          <h2>Rien à faire</h2>
          <p>Note ici ce qu'il ne faut pas oublier. L'intitulé suffit ; la date, le contrat et l'importance s'ajoutent en ouvrant la tâche.</p>
        </div>
      )}
      {GROUPS.map(({ key, title }) =>
        groups[key].length === 0 ? null : (
          <section key={key} className="panel section">
            <h2>
              {title} <span className="muted small">{groups[key].length}</span>
            </h2>
            <TaskList tasks={groups[key]} />
          </section>
        ),
      )}
      <details className="panel done-tasks" onToggle={(e) => setShowDone(e.currentTarget.open)}>
        <summary>Terminées</summary>
        {done.isPending && showDone && <p className="muted">Chargement…</p>}
        {done.data && done.data.length === 0 && <p className="muted">Aucune tâche terminée.</p>}
        {done.data && done.data.length > 0 && <TaskList tasks={done.data} />}
      </details>
    </div>
  );
}

export function TasksMatrixPage() {
  const tasks = useTasks();
  const cells: Record<TaskQuadrant, Task[]> = { do: [], plan: [], quick: [], later: [] };
  for (const task of tasks.data ?? []) cells[task.quadrant].push(task);

  return (
    <div className="section tasks-page">
      <TaskQuickAdd />
      <p className="muted small">
        L'importance se choisit (★). L'urgence vient de la date : à faire dans les deux jours ou en retard. ⚡ la force pour une tâche sans date proche.
      </p>
      {tasks.isPending && <p className="muted">Chargement…</p>}
      {tasks.isError && <p className="error">{errorMessage(tasks.error)}</p>}
      <div className="matrix">
        {QUADRANTS.map(({ key, title, hint }) => (
          <section key={key} className={`panel section quadrant quadrant-${key}`}>
            <h2>
              {title} <span className="muted small">{hint}</span>
            </h2>
            {cells[key].length === 0 ? <p className="muted small">—</p> : <TaskList tasks={cells[key]} />}
          </section>
        ))}
      </div>
    </div>
  );
}
