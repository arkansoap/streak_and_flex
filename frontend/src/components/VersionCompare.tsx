/** Avant et après d'une semaine, jour par jour. Sert aux propositions et aux semaines à part. */

import type { ProposedSession, ProposedVersion } from "../api/types";
import { addDays } from "../lib/dates";
import { DAY_NAMES, PHASES, SPORTS, durationText } from "../lib/training";

const key = (s: ProposedSession) => `${s.date}|${s.role}|${s.title}|${s.duration}|${s.hard}`;

interface Props {
  monday: string;
  current: ProposedVersion;
  proposed: ProposedVersion;
  /** Détail jour par jour déplié d'emblée. */
  open: boolean;
}

export function VersionCompare({ monday, current, proposed, open }: Props) {
  const days = DAY_NAMES.map((name, index) => {
    const date = addDays(monday, index);
    const before = current.sessions.filter((s) => s.date === date);
    const after = proposed.sessions.filter((s) => s.date === date);
    return { name, date, before, after, same: before.map(key).sort().join() === after.map(key).sort().join() };
  });
  const same = days.filter((day) => day.same).map((day) => day.name.toLowerCase());

  return (
    <>
      <div className="proposal-grid">
        <VersionHead label="Actuelle" version={current} />
        <VersionHead label="Nouvelle" version={proposed} />
      </div>
      <details open={open}>
        <summary className="small">Jour par jour</summary>
        <ul className="plain proposal-days">
          {days
            .filter((day) => !day.same)
            .map((day) => (
              <li key={day.date}>
                <h3 className="proposal-day">{day.name}</h3>
                <div className="proposal-grid">
                  <DaySessions label="Actuelle" sessions={day.before} />
                  <DaySessions label="Nouvelle" sessions={day.after} />
                </div>
              </li>
            ))}
        </ul>
        {same.length > 0 && <p className="muted small">Sans changement : {same.join(", ")}.</p>}
      </details>
    </>
  );
}

function VersionHead({ label, version }: { label: string; version: ProposedVersion }) {
  const count = version.sessions.filter((s) => s.role !== "race").length;
  return (
    <div>
      <strong>{label}</strong>
      <p className="small">
        {durationText(version.minutes)} · {count} séance{count > 1 ? "s" : ""}
      </p>
      <p className="small muted">
        {PHASES[version.phase]}
        {version.light && " · allégée"} — {version.focus}
      </p>
    </div>
  );
}

function DaySessions({ label, sessions }: { label: string; sessions: ProposedSession[] }) {
  return (
    <ul className="plain small proposal-sessions" aria-label={label}>
      {sessions.length === 0 && <li className="muted">{SPORTS.recovery.emoji} Récupération</li>}
      {sessions.map((session) => (
        <li key={key(session)}>
          <span aria-hidden="true">{SPORTS[session.sport].emoji}</span> {session.title}
          {session.duration > 0 && ` · ${durationText(session.duration)}`}
          {session.hard && session.role !== "race" && <span className="badge badge-neutral">dure</span>}
          {session.kept && <span title="Gardée : validée ou retouchée"> 📌</span>}
        </li>
      ))}
    </ul>
  );
}
