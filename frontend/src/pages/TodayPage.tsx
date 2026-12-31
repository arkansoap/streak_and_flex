/**
 * Page de pilotage (accueil) : ce qui compte pour la journée, validable sans changer de page.
 *
 * Le serveur range chaque streak dans la journée (`stats.today_status`) ; ici on ne fait
 * que répartir les cartes dans trois groupes. La règle (jour planifié, marge restante dans
 * la semaine…) vit côté backend, dans streaks/services.py.
 *
 * Chaque bloc a sa propre requête React Query : si Google ne répond pas, les streaks
 * s'affichent quand même. C'est l'intérêt d'un cache par ressource plutôt que d'un gros
 * appel « tableau de bord » : chaque morceau charge, échoue et se rafraîchit seul.
 * Cocher un niveau invalide la clé ["streaks"], la liste revient avec le nouveau
 * `today_status` et la carte change de groupe d'elle-même.
 *
 * Streaks et séances arrivent repliés : la journée se lit d'un coup d'œil,
 * et on déplie ce qu'on veut valider.
 *
 * La colonne de droite rassemble ce qui vient d'ailleurs : ce que les contrats demandent
 * aujourd'hui (bilan, décision, jalon, échéance, revue) et l'agenda du jour.
 */

import { useState } from "react";
import { Link } from "react-router-dom";

import type { Streak, TodayStatus } from "../api/types";
import { EventList } from "../components/EventList";
import { FoldedStreakCard } from "../components/StreakCard";
import { TodayTraining } from "../components/TodayTraining";
import { TaskList, TaskQuickAdd } from "../components/TaskRow";
import { useAgenda, useGoogleStatus } from "../hooks/useAgenda";
import { useContractAlerts } from "../hooks/useContracts";
import { useStreaks } from "../hooks/useStreaks";
import { useTasks } from "../hooks/useTasks";
import { alertText } from "../lib/contracts";
import { addDays, formatLong, todayIso } from "../lib/dates";
import { loadHidden } from "../lib/hiddenCalendars";
import { errorMessage } from "../lib/status";

/**
 * Les streaks qui ont une heure viennent d'abord, dans l'ordre de la journée. "HH:MM:SS"
 * se compare comme du texte ; "99" range ceux sans heure à la fin. `sort` est stable :
 * à égalité, l'ordre de l'API est conservé.
 */
function byTime(a: Streak, b: Streak): number {
  return (a.schedule_time ?? "99").localeCompare(b.schedule_time ?? "99");
}

function plural(count: number, one: string, many: string): string {
  return `${count} ${count > 1 ? many : one}`;
}

export function TodayPage() {
  const today = todayIso();
  const streaks = useStreaks();

  if (streaks.isPending) return <p className="muted">Chargement…</p>;
  if (streaks.isError) return <p className="error">{errorMessage(streaks.error)}</p>;

  // `Record<TodayStatus, Streak[]>` : un objet qui a exactement les trois clés du type.
  // Si le backend ajoute un statut, TypeScript signale ici qu'il manque un groupe.
  const groups: Record<TodayStatus, Streak[]> = { due: [], optional: [], done: [] };
  for (const streak of streaks.data) groups[streak.stats.today_status].push(streak);
  const due = [...groups.due].sort(byTime);
  const { optional, done } = groups;

  return (
    <div className="today">
      <header className="page-head">
        <div>
          <h1>Aujourd'hui</h1>
          <p className="muted today-date">{formatLong(today)}</p>
        </div>
        {streaks.data.length > 0 && (
          <p className="today-count">
            <span className={`badge ${due.length > 0 ? "badge-warning" : "badge-good"}`}>
              {due.length > 0 ? `${due.length} à faire` : "Rien en attente"}
            </span>
            {done.length > 0 && <span className="badge badge-good">{plural(done.length, "fait", "faits")}</span>}
          </p>
        )}
      </header>

      <div className="today-grid">
        <div className="today-main">
          <TodayTraining />

          {streaks.data.length === 0 ? (
            <div className="empty today-due">
              <h2>Pas encore de streak</h2>
              <p>Crée ton premier suivi : une habitude, un projet, avec trois niveaux pour tenir même les jours difficiles.</p>
              <Link to="/streaks/new" className="btn btn-primary">
                Créer un streak
              </Link>
            </div>
          ) : (
            <section className="today-section today-due" aria-labelledby="today-due">
              <h2 id="today-due">À faire aujourd'hui</h2>
              {due.length > 0 ? (
                <div className="cards">
                  {due.map((streak) => (
                    <FoldedStreakCard key={streak.id} streak={streak} />
                  ))}
                </div>
              ) : (
                <p className="notice notice-good">Tout ce qui était attendu aujourd'hui est validé.</p>
              )}
            </section>
          )}

          <TodayTasks today={today} />

          {optional.length > 0 && (
            <section className="today-section today-optional" aria-labelledby="today-optional">
              <h2 id="today-optional">Possible cette semaine</h2>
              <p className="muted small">Pas attendu aujourd'hui : il reste de la marge dans la semaine.</p>
              <div className="cards">
                {optional.map((streak) => (
                  <FoldedStreakCard key={streak.id} streak={streak} />
                ))}
              </div>
            </section>
          )}

          {done.length > 0 && (
            <section className="today-section today-done" aria-labelledby="today-done">
              <h2 id="today-done">Fait</h2>
              <div className="cards">
                {done.map((streak) => (
                  <FoldedStreakCard key={streak.id} streak={streak} />
                ))}
              </div>
            </section>
          )}
        </div>

        <aside className="today-aside">
          <ContractAlerts />
          <TodayAgenda today={today} />
        </aside>
      </div>
    </div>
  );
}

/**
 * Les tâches du jour : celles dont la date est aujourd'hui ou passée, et celles marquées
 * urgentes (`task.today`, calculé par le serveur). Le champ d'ajout crée une tâche datée
 * d'aujourd'hui : elle apparaît aussitôt dans la liste.
 */
function TodayTasks({ today }: { today: string }) {
  const tasks = useTasks();
  const mine = (tasks.data ?? []).filter((task) => task.today);
  return (
    <section className="today-section today-tasks" aria-labelledby="today-tasks">
      <h2 id="today-tasks">
        Tâches du jour {mine.length > 0 && <span className="muted small">{mine.length}</span>}
      </h2>
      <div className="panel section">
        {tasks.isError && <p className="error">{errorMessage(tasks.error)}</p>}
        {mine.length > 0 && <TaskList tasks={mine} />}
        <TaskQuickAdd defaults={{ due_date: today }} placeholder="Ajouter une tâche pour aujourd'hui…" />
      </div>
    </section>
  );
}

/**
 * Ce que les contrats demandent aujourd'hui. La liste est calculée par le serveur
 * (contracts/services.py, `alerts`). Ne rend rien s'il n'y a rien à signaler.
 */
function ContractAlerts() {
  const alerts = useContractAlerts();
  if (!alerts.data || alerts.data.length === 0) return null;
  return (
    <section className="panel" aria-labelledby="today-contracts">
      <div className="today-aside-head">
        <h2 id="today-contracts">Contrats</h2>
        <Link to="/contrats" className="link-inline small">
          Tous les contrats
        </Link>
      </div>
      <ul className="plain alerts">
        {alerts.data.map((alert) => (
          <li key={`${alert.contract_id}-${alert.kind}-${alert.text}`}>
            <Link to={`/contrats/${alert.contract_id}`} className={`alert alert-${alert.kind}`}>
              <span className="alert-what">{alertText(alert)}</span>
              <span className="muted small">
                {alert.emoji || "📜"} {alert.title}
              </span>
            </Link>
          </li>
        ))}
      </ul>
    </section>
  );
}

/**
 * Les événements Google du jour. Ne rend rien tant que Google n'est pas configuré
 * (`return null` : le composant existe mais n'ajoute aucun élément à la page). Si ni les
 * contrats ni l'agenda n'ont rien à montrer, la colonne est vide et le CSS, via `:has()`,
 * donne toute la largeur aux streaks.
 */
function TodayAgenda({ today }: { today: string }) {
  const status = useGoogleStatus();
  const usable = Boolean(status.data?.connected && !status.data.reconnect_required);
  const agenda = useAgenda(today, addDays(today, 1), usable);
  // Lu une seule fois au montage : `useState(fn)` appelle `fn` au premier rendu seulement.
  const [hidden] = useState(loadHidden);

  if (!status.data?.configured) return null;
  const events = (agenda.data?.events ?? []).filter((event) => !hidden.has(event.calendar_id));

  return (
    <section className="panel" aria-labelledby="today-agenda">
      <div className="today-aside-head">
        <h2 id="today-agenda">Agenda du jour</h2>
        <Link to="/taches/agenda" className="link-inline small">
          Tout l'agenda
        </Link>
      </div>
      {!status.data.connected && <p className="muted small">Google Agenda n'est pas connecté : la connexion se fait depuis Tâches › Agenda.</p>}
      {status.data.reconnect_required && (
        <p className="notice notice-warning small">La connexion Google a expiré : reconnecte le compte depuis Tâches › Agenda.</p>
      )}
      {usable && agenda.isPending && <p className="muted small">Chargement…</p>}
      {usable && agenda.isError && <p className="error">{errorMessage(agenda.error)}</p>}
      {usable && agenda.data && (events.length > 0 ? <EventList events={events} /> : <p className="muted small">Rien de prévu aujourd'hui.</p>)}
    </section>
  );
}
