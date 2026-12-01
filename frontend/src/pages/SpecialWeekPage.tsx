/**
 * Semaine à part : ce qui manque cette semaine-là (un sport, du temps), l'aperçu calculé par le
 * serveur pendant la saisie, puis on applique. Rien n'est écrit avant « Appliquer ».
 */

import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";

import type { BankSport, SpecialInput, SpecialWeek } from "../api/types";
import { VersionCompare } from "../components/VersionCompare";
import { useDeleteSpecial, usePutSpecial, useSpecial, useSpecialPreview } from "../hooks/useTraining";
import { addDays, formatLong, formatShort } from "../lib/dates";
import { errorMessage } from "../lib/status";
import { DAY_NAMES, SPORTS } from "../lib/training";

const SPORT_ORDER: readonly BankSport[] = ["run", "bike", "swim", "strength"];
const ALL_DAYS = [0, 1, 2, 3, 4, 5, 6];
/** Ce qu'on dit quand un sport manque : « pas de piscine » se comprend mieux que « natation absente ». */
const HINTS: Record<BankSport, string> = { run: "pas de chaussures, blessure", bike: "pas de vélo", swim: "pas de piscine", strength: "pas de renfo" };

export function SpecialWeekPage() {
  const { monday = "" } = useParams();
  const special = useSpecial(monday);
  if (special.isPending) return <p className="muted">Chargement…</p>;
  if (special.isError) {
    return (
      <div className="empty">
        <p>{errorMessage(special.error)}</p>
        <Link to="/entrainement/saison" className="btn">
          Retour à la saison
        </Link>
      </div>
    );
  }
  return <Form key={monday} special={special.data} />;
}

function Form({ special }: { special: SpecialWeek }) {
  const { monday, usual } = special;
  const navigate = useNavigate();
  const [out, setOut] = useState(special.out);
  const [minutes, setMinutes] = useState(special.minutes);
  const [drop, setDrop] = useState<number[]>([]);
  const changedTime = minutes.some((value, index) => value !== usual[index]);
  const missing = changedTime || Object.values(out).some((days) => days.length > 0);
  const input: SpecialInput = { out, minutes: changedTime ? minutes : null, drop };
  const preview = useSpecialPreview(monday, input, missing);
  const put = usePutSpecial(monday);
  const cancel = useDeleteSpecial(monday);
  const back = special.number === null ? "/entrainement/saison" : `/entrainement?semaine=${special.number}`;
  const shown = missing ? preview.data : undefined;
  const busy = put.isPending || cancel.isPending;

  const setDays = (sport: BankSport, days: number[]) => setOut((prev) => ({ ...prev, [sport]: days }));
  const setTime = (index: number, value: number) => setMinutes((prev) => prev.map((old, i) => (i === index ? value : old)));

  function apply() {
    // L'empreinte doit être celle de ce qui est affiché : l'aperçu en retard d'une saisie est refusé
    // par le serveur, et on le relit.
    if (shown) put.mutate({ ...input, signature: shown.signature }, { onSuccess: () => navigate(back), onError: () => void preview.refetch() });
  }

  return (
    <div className="section proposals">
      <header className="page-head">
        <div>
          <h1>Semaine à part</h1>
          <p className="muted">
            {special.number !== null && `Semaine ${special.number}, `}
            {formatShort(monday)} – {formatShort(addDays(monday, 6))}
          </p>
        </div>
        <Link to={back} className="btn">
          Retour
        </Link>
      </header>
      {special.active && <p className="notice notice-good small">Cette semaine est déjà à part. Tu peux changer ce qui manque, ou rendre la semaine d'origine.</p>}

      <section className="panel section">
        <h2>Ce qui manque</h2>
        {SPORT_ORDER.map((sport) => (
          <SportRow key={sport} sport={sport} days={out[sport] ?? []} onChange={(days) => setDays(sport, days)} />
        ))}
      </section>

      <section className="panel section">
        <h2>Mon temps cette semaine</h2>
        <div className="special-days">
          {DAY_NAMES.map((name, index) => (
            <label key={name} className="field">
              {name}
              {index === special.rest_day && " (récup)"}
              <input
                type="number"
                className="input"
                min={0}
                max={1440}
                step={5}
                inputMode="numeric"
                disabled={index === special.rest_day}
                value={minutes[index]}
                onChange={(e) => setTime(index, Math.max(0, Math.round(Number(e.target.value))))}
              />
            </label>
          ))}
        </div>
        <div className="actions">
          <button type="button" className="btn" onClick={() => setMinutes(ALL_DAYS.map(() => 0))}>
            Rien du tout
          </button>
          {changedTime && (
            <button type="button" className="btn" onClick={() => setMinutes(usual)}>
              Mon temps d'habitude
            </button>
          )}
        </div>
        <p className="muted small">En minutes. 0 : jour fermé.</p>
      </section>

      {!missing && <p className="muted">Choisis un sport ou change ton temps : l'aperçu de la semaine s'affiche ici.</p>}
      {missing && preview.isError && <p className="error">{errorMessage(preview.error)}</p>}
      {missing && preview.isPending && <p className="muted">Calcul de la semaine…</p>}
      {shown && (
        <section className={`panel section ${preview.isFetching ? "is-stale" : ""}`} aria-label="Aperçu">
          <h2>Aperçu</h2>
          {shown.conflicts.length > 0 && (
            <div className="section">
              <p className="small">Tu as ajouté ou retouché ces séances, et elles ne sont plus possibles. Coche celles à retirer, les autres restent.</p>
              {shown.conflicts.map((session) => (
                <label key={session.id} className="check">
                  <input
                    type="checkbox"
                    checked={drop.includes(session.id)}
                    onChange={(e) => setDrop((prev) => (e.target.checked ? [...prev, session.id] : prev.filter((id) => id !== session.id)))}
                  />
                  {SPORTS[session.sport].emoji} {session.title}, {formatLong(session.date)}
                </label>
              ))}
            </div>
          )}
          {shown.warnings.map((text) => (
            <p key={text} className="notice notice-warning small">
              {text}
            </p>
          ))}
          <VersionCompare monday={monday} current={shown.current} proposed={shown.proposed} open />
          <p className="muted small">
            Les jours passés et tes séances validées ne changent pas. La semaine suivante ne rattrape rien.
            {special.number === null && " Cette semaine n'est pas encore détaillée : c'est une projection."}
          </p>
        </section>
      )}

      {put.isError && <p className="error">{errorMessage(put.error)}</p>}
      {cancel.isError && <p className="error">{errorMessage(cancel.error)}</p>}
      <div className="actions">
        <button type="button" className="btn btn-primary" disabled={!shown || busy || preview.isFetching} onClick={apply}>
          Appliquer
        </button>
        {special.active && (
          <button type="button" className="btn" disabled={busy} onClick={() => cancel.mutate(undefined, { onSuccess: () => navigate(back) })}>
            Rendre la semaine d'origine
          </button>
        )}
        <Link to={back} className="btn">
          Annuler
        </Link>
      </div>
    </div>
  );
}

interface SportRowProps {
  sport: BankSport;
  days: number[];
  onChange: (days: number[]) => void;
}

/** Un sport : possible, impossible toute la semaine, ou certains jours. */
function SportRow({ sport, days, onChange }: SportRowProps) {
  // « Certains jours » sans jour coché est un état de passage : il ne se lit pas dans `days`.
  const [some, setSome] = useState(days.length > 0 && days.length < 7);
  const mode = some ? "some" : days.length === 7 ? "all" : "none";

  function choose(next: string) {
    setSome(next === "some");
    onChange(next === "all" ? ALL_DAYS : []);
  }

  return (
    <div className="special-sport">
      <label className="field">
        <span>
          {SPORTS[sport].emoji} {SPORTS[sport].label} <span className="muted small">{HINTS[sport]}</span>
        </span>
        <select className="input" value={mode} onChange={(e) => choose(e.target.value)}>
          <option value="none">Possible</option>
          <option value="all">Impossible toute la semaine</option>
          <option value="some">Impossible certains jours</option>
        </select>
      </label>
      {some && (
        <div className="special-days-pick" role="group" aria-label={`Jours sans ${SPORTS[sport].label.toLowerCase()}`}>
          {DAY_NAMES.map((name, index) => (
            <label key={name} className="check">
              <input
                type="checkbox"
                checked={days.includes(index)}
                onChange={(e) => onChange(e.target.checked ? [...days, index].sort() : days.filter((day) => day !== index))}
              />
              {name}
            </label>
          ))}
        </div>
      )}
    </div>
  );
}
