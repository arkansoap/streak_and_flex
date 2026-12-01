/** Dossards : les courses à venir, celles qui sont envisagées, et les passées, repliées. */

import { useState } from "react";
import { Link } from "react-router-dom";

import type { Race } from "../api/types";
import { ProposalsBanner } from "../components/ProposalsBanner";
import { RaceAlerts, RaceCost, WeightBadge } from "../components/RaceWeight";
import { useDeleteRace, useRaces } from "../hooks/useTraining";
import { formatDay, formatLong } from "../lib/dates";
import { countdown, emojiOf, statusLabel } from "../lib/races";
import { errorMessage } from "../lib/status";
import { durationText } from "../lib/training";

export function RacesPage() {
  const races = useRaces();
  if (races.isPending) return <p className="muted">Chargement…</p>;
  if (races.isError) return <p className="error">{errorMessage(races.error)}</p>;

  const all = races.data.races;
  const coming = all.filter((race) => race.days_left >= 0);
  const firm = coming.filter((race) => race.status !== "maybe");
  const maybe = coming.filter((race) => race.status === "maybe");
  // La liste arrive par date croissante ; pour le passé, le plus récent d'abord.
  const past = all.filter((race) => race.days_left < 0).reverse();

  return (
    <div className="section training-week">
      <div className="actions">
        <Link to="/entrainement/dossards/nouveau" className="btn btn-primary">
          + Ajouter un dossard
        </Link>
        {all.length > 0 && (
          <Link to="/entrainement/nouveau" className="btn">
            Simuler un plan
          </Link>
        )}
      </div>
      <p className="muted small">
        Le plan suit tes dossards. Pour les semaines déjà détaillées, l'app te propose la mise à jour et rien ne change sans ton accord.
      </p>
      <ProposalsBanner />

      {all.length === 0 && (
        <div className="empty">
          <h2>Aucun dossard</h2>
          <p>Ajoute les courses où tu es inscrit, et celles que tu envisages.</p>
        </div>
      )}
      <RaceGroup title="À venir" races={firm} />
      <RaceGroup title="Envisagés" races={maybe} />
      {past.length > 0 && (
        <details className="section">
          <summary>
            Passés <span className="muted small">{past.length}</span>
          </summary>
          <RaceList races={past} />
        </details>
      )}
    </div>
  );
}

function RaceGroup({ title, races }: { title: string; races: Race[] }) {
  if (races.length === 0) return null;
  return (
    <section className="section">
      <h2 className="bank-role">
        {title} <span className="muted small">{races.length}</span>
      </h2>
      <RaceList races={races} />
    </section>
  );
}

function RaceList({ races }: { races: Race[] }) {
  return (
    <ul className="plain sessions">
      {races.map((race) => (
        <RaceCard key={race.id} race={race} />
      ))}
    </ul>
  );
}

function RaceCard({ race }: { race: Race }) {
  const [open, setOpen] = useState(false);
  return (
    <li className={`session ${race.status === "main" ? "session-race" : ""} ${race.days_left < 0 ? "treated" : ""}`}>
      <button type="button" className="session-line" aria-expanded={open} onClick={() => setOpen(!open)}>
        <span className="session-title">
          <span aria-hidden="true">{emojiOf(race.discipline)}</span> {race.label}
          <span className="race-date small muted">
            {formatDay(race.date)}
            {race.name && ` · ${race.shape}`}
          </span>
        </span>
        <span className="session-meta small muted">
          {race.days_left >= 0 && <span>{countdown(race.days_left)}</span>}
          {race.incomplete && <span className="badge badge-warning">D+ à préciser</span>}
          <span className={`badge ${race.status === "main" ? "badge-good" : "badge-neutral"}`}>{statusLabel(race.status).toLowerCase()}</span>
          <WeightBadge race={race} />
        </span>
      </button>
      {race.days_left >= 0 && race.alerts.length > 0 && (
        <div className="session-body">
          <RaceAlerts alerts={race.alerts} />
        </div>
      )}
      {open && <RaceBody race={race} />}
    </li>
  );
}

function RaceBody({ race }: { race: Race }) {
  const remove = useDeleteRace();
  const [confirming, setConfirming] = useState(false);
  return (
    <div className="session-body">
      <p>{formatLong(race.date)}</p>
      <RaceCost race={race} />
      {race.goal && <p>Temps visé : {race.goal}</p>}
      {race.weekend_minutes !== null && <p className="small">Week-ends chocs : {durationText(race.weekend_minutes)} au plus</p>}
      {race.note && <p className="session-content">{race.note}</p>}
      <div className="actions">
        <Link to={`/entrainement/dossards/${race.id}`} className="btn">
          Modifier
        </Link>
        {confirming ? (
          <button type="button" className="btn btn-danger" disabled={remove.isPending} onClick={() => remove.mutate(race.id)}>
            Confirmer : supprimer
          </button>
        ) : (
          <button type="button" className="btn btn-danger" onClick={() => setConfirming(true)}>
            Supprimer
          </button>
        )}
      </div>
      {remove.isError && <p className="error">{errorMessage(remove.error)}</p>}
    </div>
  );
}
