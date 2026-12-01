/**
 * Saison : le plan en cours et ses douze prochains mois. Les semaines détaillées s'ouvrent dans la
 * vue Semaine ; les suivantes sont ce que le plan construirait aujourd'hui, et peuvent changer.
 */

import { useState } from "react";
import { Link } from "react-router-dom";

import type { SeasonWeek, TrainingPlanDetail } from "../api/types";
import { ProposalsBanner } from "../components/ProposalsBanner";
import { useConvertPlan, useCurrentPlan, useSeason } from "../hooks/useTraining";
import { addDays, formatShort, mondayOf, todayIso } from "../lib/dates";
import { WEIGHTS } from "../lib/races";
import { errorMessage } from "../lib/status";
import { PHASES } from "../lib/training";
import { ArchivedPlans, Checks, NoPlan, PlanHeader, VolumeBar } from "./TrainingPages";

export function SeasonPage() {
  const current = useCurrentPlan();
  if (current.isPending) return <p className="muted">Chargement…</p>;
  if (current.isError) return <p className="error">{errorMessage(current.error)}</p>;
  const { plan } = current.data;
  return (
    <div className="section training-week">
      {plan ? (
        <>
          <PlanHeader plan={plan} />
          {plan.continuous ? (
            <div className="actions">
              <Link to="/entrainement/reglages" className="btn">
                Réglages du plan
              </Link>
            </div>
          ) : (
            <ConvertPanel plan={plan} />
          )}
          <ProposalsBanner />
          <Checks checks={plan.checks} />
          <SeasonList />
        </>
      ) : (
        <NoPlan />
      )}
      <ArchivedPlans />
    </div>
  );
}

function ConvertPanel({ plan }: { plan: TrainingPlanDetail }) {
  const convert = useConvertPlan(plan.id);
  const [restart, setRestart] = useState(true);
  const [open, setOpen] = useState(false);
  const monday = formatShort(addDays(mondayOf(todayIso()), 7));

  return (
    <section className="panel section">
      <h2>Passer en plan continu</h2>
      <p>
        Ce plan a une date de fin et ne suit pas tes dossards. En continu, il détaille huit semaines d'avance, en ajoute une chaque lundi, et enchaîne d'une course
        principale à la suivante.
      </p>
      {!open ? (
        <div className="actions">
          <button type="button" className="btn btn-primary" onClick={() => setOpen(true)}>
            Choisir comment
          </button>
        </div>
      ) : (
        <>
          <div className="kinds" role="radiogroup" aria-label="Semaines déjà prévues">
            <label className={`kind ${restart ? "selected" : ""}`}>
              <input type="radio" name="restart" checked={restart} onChange={() => setRestart(true)} />
              <span className="kind-label">Nouvelles règles dès le {monday}</span>
              <span className="kind-hint">Tes dossards et les cinq courses à pied comptent tout de suite</span>
            </label>
            <label className={`kind ${!restart ? "selected" : ""}`}>
              <input type="radio" name="restart" checked={!restart} onChange={() => setRestart(false)} />
              <span className="kind-label">Garder les huit semaines prévues</span>
              <span className="kind-hint">L'app te propose ensuite de les adapter, semaine par semaine</span>
            </label>
          </div>
          <p className="muted small">
            Le passé et cette semaine ne changent pas. Une semaine où tu as validé ou retouché une séance est gardée telle quelle. Tes réglages sont repris.
          </p>
          <div className="actions">
            <button type="button" className="btn btn-primary" disabled={convert.isPending} onClick={() => convert.mutate(restart)}>
              Passer en continu
            </button>
            <button type="button" className="btn" onClick={() => setOpen(false)}>
              Annuler
            </button>
          </div>
        </>
      )}
      {convert.isError && <p className="error">{errorMessage(convert.error)}</p>}
    </section>
  );
}

function SeasonList() {
  const season = useSeason();
  if (season.isPending) return <p className="muted">Chargement de la saison…</p>;
  if (season.isError) return <p className="error">{errorMessage(season.error)}</p>;
  const { weeks } = season.data;
  const peak = Math.max(...weeks.map((w) => w.minutes), 1);
  return (
    <section className="panel section">
      <h2>Saison</h2>
      <p className="muted small">Les semaines en gras sont détaillées. Les autres sont une projection : elles suivront tes dossards, tes réglages et ce que tu auras fait. Touche-en une pour l'annoncer à part, pour des vacances par exemple.</p>
      <ol className="plain plan-weeks">
        {weeks.map((week, index) => (
          <li key={week.monday}>
            {weeks[index - 1]?.phase !== week.phase && <h3 className="plan-phase">{PHASES[week.phase]}</h3>}
            <SeasonRow week={week} peak={peak} />
          </li>
        ))}
      </ol>
    </section>
  );
}

function SeasonRow({ week, peak }: { week: SeasonWeek; peak: number }) {
  const now = week.monday === mondayOf(todayIso());
  const content = (
    <>
      <span className="plan-week-name">{week.number === null ? formatShort(week.monday) : <strong>{formatShort(week.monday)}</strong>}</span>
      <VolumeBar minutes={week.minutes} peak={peak} light={week.light} />
      <span className="plan-week-rate small">{now ? "en cours" : `${week.sessions} séance${week.sessions > 1 ? "s" : ""}`}</span>
    </>
  );
  const className = `plan-week season-week ${now ? "is-today" : ""}`;
  return (
    <>
      {week.number === null ? (
        // Pas encore détaillée : rien à ouvrir, mais on peut déjà l'annoncer à part (des vacances).
        <Link to={`/entrainement/a-part/${week.monday}`} className={className} title="Annoncer une semaine à part">
          {content}
        </Link>
      ) : (
        <Link to={`/entrainement?semaine=${week.number}`} className={className} aria-current={now ? "true" : undefined}>
          {content}
        </Link>
      )}
      {(week.races.length > 0 || week.shock || week.special) && (
        <p className="season-note small">
          {week.special && <span className="badge badge-warning">à part</span>}
          {week.shock && <span className="badge badge-neutral">week-end choc</span>}
          {week.races.map((race) => (
            <span key={race.date}>
              🏁 {formatShort(race.date)} · {race.name} <span className={`badge badge-${WEIGHTS[race.weight].tone}`}>{WEIGHTS[race.weight].label.toLowerCase()}</span>
              {race.main && <span className="badge badge-good">principal</span>}
            </span>
          ))}
        </p>
      )}
    </>
  );
}
