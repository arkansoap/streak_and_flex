/**
 * Bloc Entraînement de la page Aujourd'hui : les séances du jour, prêtes à valider, et celles
 * des sept derniers jours restées sans réponse. Ne rend rien sans plan en cours.
 */

import { Link } from "react-router-dom";

import { useTrainingToday } from "../hooks/useTraining";
import { errorMessage } from "../lib/status";
import { SessionCard } from "./SessionCard";

export function TodayTraining() {
  const training = useTrainingToday();
  if (training.isError) return <p className="error today-training">{errorMessage(training.error)}</p>;
  const { plan, week, sessions, late } = training.data ?? { plan: null, week: null, sessions: [], late: [] };
  if (!plan || (sessions.length === 0 && late.length === 0)) return null;

  return (
    <section className="today-section today-training" aria-labelledby="today-training">
      <div className="today-aside-head">
        <h2 id="today-training">Séance du jour</h2>
        <Link to="/entrainement" className="link-inline small">
          {week ? `Semaine ${week}` : plan.title}
          {plan.days_to_race !== null && plan.days_to_race > 0 && ` · J-${plan.days_to_race}`}
        </Link>
      </div>
      <div className="sessions">
        {sessions.map((session) => (
          <SessionCard key={session.id} session={session} plan={plan} open={session.result === "todo"} />
        ))}
      </div>
      {late.length > 0 && (
        <div className="sessions">
          <p className="muted small">Restées sans réponse : faites, à déplacer ou sautées ?</p>
          {late.map((session) => (
            <SessionCard key={session.id} session={session} plan={plan} showDate />
          ))}
        </div>
      )}
    </section>
  );
}
