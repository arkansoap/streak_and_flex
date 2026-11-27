/**
 * Liste des événements d'une journée (page Agenda et page Aujourd'hui).
 *
 * Un événement créé par l'app pour un streak porte `streak_id` : il s'affiche avec 🔥
 * et mène à la page du streak. Les autres ouvrent Google Agenda dans un nouvel onglet.
 */

import type { CSSProperties } from "react";
import { Link } from "react-router-dom";

import type { AgendaEvent } from "../api/types";
import { formatTime } from "../lib/dates";

export function EventList({ events }: { events: AgendaEvent[] }) {
  if (events.length === 0) return <p className="muted small">—</p>;
  return (
    <ul className="events">
      {events.map((e) => (
        <li key={e.id} className={`event ${e.streak_id ? "event-streak" : ""}`} style={{ "--c": e.color } as CSSProperties}>
          <span className="event-time">{e.all_day ? "journée" : formatTime(e.start)}</span>
          {e.streak_id ? (
            <Link to={`/streaks/${e.streak_id}`} className="event-title" title="Ouvrir le streak">
              🔥 {e.title}
            </Link>
          ) : (
            <a className="event-title" href={e.link || undefined} target="_blank" rel="noreferrer" title={e.calendar_name}>
              {e.title}
            </a>
          )}
        </li>
      ))}
    </ul>
  );
}
