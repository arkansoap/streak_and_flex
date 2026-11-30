/** Ce que le serveur déduit d'un dossard : poids, d'où il vient, ce qu'il demande, alertes. */

import type { RaceShown } from "../api/types";
import { WEIGHTS } from "../lib/races";

export function WeightBadge({ race }: { race: RaceShown }) {
  const { label, tone } = WEIGHTS[race.weight_used];
  return <span className={`badge badge-${tone}`}>{label.toLowerCase()}</span>;
}

export function RaceCost({ race }: { race: RaceShown }) {
  const imposed = race.weight !== "" && race.weight !== race.weight_auto;
  return (
    <>
      <p className="small muted">
        {race.reason}
        {imposed && ` · poids choisi par toi, l'app disait ${WEIGHTS[race.weight_auto].label.toLowerCase()}`}
      </p>
      <dl className="race-cost small">
        <dt>Préparation</dt>
        {/* Le plan entier prépare l'objectif principal : le poids n'y change rien. */}
        <dd>{race.status === "main" ? "tout le plan" : race.prep}</dd>
        <dt>Avant</dt>
        <dd>{race.before}</dd>
        <dt>Après</dt>
        <dd>{race.after}</dd>
      </dl>
    </>
  );
}

export function RaceAlerts({ alerts }: { alerts: string[] }) {
  return alerts.map((alert) => (
    <p key={alert} className="notice notice-warning small">
      {alert}
    </p>
  ));
}
