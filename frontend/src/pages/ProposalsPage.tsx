/**
 * Propositions : les semaines détaillées que le plan construirait autrement, avec avant et après.
 * On choisit semaine par semaine. Chaque décision renvoie l'empreinte de ce qui a été vu : si la
 * proposition a changé entre-temps, le serveur refuse et rien n'est écrit.
 */

import { useState } from "react";
import { Link } from "react-router-dom";

import type { Proposal, ProposedSession, ProposedVersion } from "../api/types";
import { useDecideProposals, useProposals } from "../hooks/useTraining";
import { addDays, formatShort } from "../lib/dates";
import { errorMessage } from "../lib/status";
import { DAY_NAMES, PHASES, SPORTS, durationText } from "../lib/training";

const BACK = "/entrainement/saison";
const key = (s: ProposedSession) => `${s.date}|${s.role}|${s.title}|${s.duration}|${s.hard}`;

export function ProposalsPage() {
  const proposals = useProposals();
  const decide = useDecideProposals();
  const [confirming, setConfirming] = useState(false);

  if (proposals.isPending) return <p className="muted">Chargement…</p>;
  if (proposals.isError) return <p className="error">{errorMessage(proposals.error)}</p>;
  const list = proposals.data.proposals;
  const choose = (chosen: Proposal[], accept: boolean) =>
    decide.mutate(
      chosen.map(({ monday, signature }) => ({ monday, signature, accept })),
      // En erreur aussi : la liste affichée n'est plus la bonne, on la relit.
      { onSettled: () => setConfirming(false), onError: () => void proposals.refetch() },
    );

  return (
    <div className="section proposals">
      <header className="page-head">
        <h1>Semaines à mettre à jour</h1>
        <Link to={BACK} className="btn">
          Retour à la saison
        </Link>
      </header>
      {decide.isError && <p className="error">{errorMessage(decide.error)}</p>}

      {list.length === 0 ? (
        <div className="empty">
          <h2>Tout est à jour</h2>
          <p>Le plan correspond à tes dossards, à tes réglages et à ce que tu as fait.</p>
        </div>
      ) : (
        <>
          <p className="muted small">
            Le passé et la semaine en cours ne changent jamais. Tes séances validées ou retouchées sont gardées, marquées 📌. Écarter une proposition la fait disparaître
            tant que rien d'autre ne change.
          </p>
          <div className="actions">
            {confirming ? (
              <button type="button" className="btn btn-primary" disabled={decide.isPending} onClick={() => choose(list, true)}>
                Confirmer : prendre les {list.length} semaines
              </button>
            ) : (
              <button type="button" className="btn btn-primary" disabled={decide.isPending} onClick={() => setConfirming(true)}>
                Tout prendre
              </button>
            )}
            {confirming && (
              <button type="button" className="btn" onClick={() => setConfirming(false)}>
                Annuler
              </button>
            )}
          </div>
          {list.map((proposal, index) => (
            <ProposalCard key={proposal.monday} proposal={proposal} open={index === 0} pending={decide.isPending} onChoose={(accept) => choose([proposal], accept)} />
          ))}
        </>
      )}
    </div>
  );
}

interface CardProps {
  proposal: Proposal;
  /** Détail jour par jour déplié d'emblée. */
  open: boolean;
  pending: boolean;
  onChoose: (accept: boolean) => void;
}

function ProposalCard({ proposal, open, pending, onChoose }: CardProps) {
  const { monday, number, reasons, warnings, current, proposed } = proposal;
  const range = `${formatShort(monday)} – ${formatShort(addDays(monday, 6))}`;
  const days = DAY_NAMES.map((name, index) => {
    const date = addDays(monday, index);
    const before = current.sessions.filter((s) => s.date === date);
    const after = proposed.sessions.filter((s) => s.date === date);
    return { name, date, before, after, same: before.map(key).sort().join() === after.map(key).sort().join() };
  });
  const kept = proposed.sessions.filter((s) => s.kept);
  const same = days.filter((day) => day.same).map((day) => day.name.toLowerCase());

  return (
    <section className="panel section" aria-label={`Semaine ${number}`}>
      <h2>
        Semaine {number} <span className="muted small">{range}</span>
      </h2>
      <p className="small muted">À cause de : {reasons.join(" et ")}.</p>
      {kept.length > 0 && <p className="small">📌 Gardée{kept.length > 1 ? "s" : ""} : {kept.map((s) => s.title).join(", ")}.</p>}
      {warnings.map((text) => (
        <p key={text} className="notice notice-warning small">
          Avec tes séances gardées, cette règle ne tiendrait pas : {text.toLowerCase()}.
        </p>
      ))}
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
      <div className="actions">
        <button type="button" className="btn btn-primary" disabled={pending} onClick={() => onChoose(true)}>
          Prendre la nouvelle
        </button>
        <button type="button" className="btn" disabled={pending} onClick={() => onChoose(false)}>
          Garder l'actuelle
        </button>
      </div>
    </section>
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
