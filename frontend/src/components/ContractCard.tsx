/**
 * Carte d'un contrat sur la page liste : type, état, objectif, avancement dans le temps
 * et dans les jalons, engagements (streaks) rattachés.
 */

import { Link } from "react-router-dom";

import type { Contract } from "../api/types";
import { kindLabel, periodText, statusOfContract } from "../lib/contracts";

/** Barre « temps écoulé ». Le texte à côté dit la même chose : jamais la couleur seule. */
export function TimeBar({ contract }: { contract: Contract }) {
  const { time_ratio: ratio, days_total: total, days_left: left } = contract;
  if (ratio === null || total === null || left === null) return null;
  const day = Math.min(Math.max(total - left, 0), total);
  return (
    <div className="timebar">
      <div className="timebar-track" role="progressbar" aria-valuemin={0} aria-valuemax={total} aria-valuenow={day} aria-label="Temps écoulé">
        <span style={{ width: `${Math.round(ratio * 100)}%` }} />
      </div>
      <span className="muted small">
        jour {day} sur {total}
      </span>
    </div>
  );
}

export function ContractCard({ contract }: { contract: Contract }) {
  const { label, tone } = statusOfContract(contract);
  const { attempt } = contract;
  const period = periodText(attempt);

  return (
    <article className="card contract-card">
      <header className="card-head">
        <Link to={`/contrats/${contract.id}`} className="card-title">
          <span className="emoji">{contract.emoji || "📜"}</span>
          <span>{contract.title}</span>
        </Link>
        <span className={`badge badge-${tone}`}>{label}</span>
      </header>
      <p className="muted small">
        {kindLabel(contract.kind)}
        {attempt.number > 1 && ` · tentative ${attempt.number}`}
        {period && ` · ${period}`}
      </p>
      {attempt.objective && <p className="clamp">{attempt.objective}</p>}
      {contract.status === "active" && <TimeBar contract={contract} />}
      {(contract.milestones_total > 0 || contract.streaks.length > 0) && (
        <p className="contract-facts small">
          {contract.milestones_total > 0 && (
            <span>
              {contract.milestones_done}/{contract.milestones_total} jalons
            </span>
          )}
          {contract.streaks.map((streak) => (
            <span key={streak.id} title="Streak rattaché : nombre de périodes tenues d'affilée">
              {streak.emoji || "•"} {streak.name} · 🔥 {streak.current_streak}
            </span>
          ))}
        </p>
      )}
    </article>
  );
}
