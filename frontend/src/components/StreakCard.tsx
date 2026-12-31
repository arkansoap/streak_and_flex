/**
 * Carte d'un streak : état du jour, compteur, trois boutons pour cocher aujourd'hui sans
 * quitter la page.
 *
 * Deux présentations : `StreakCard`, toujours entière (page Streaks), et `FoldedStreakCard`,
 * un en-tête qui se déplie (page Aujourd'hui). Les boutons sont les mêmes : `StreakCheck`.
 */

import type { CSSProperties } from "react";
import { useState } from "react";
import { Link } from "react-router-dom";

import type { Streak } from "../api/types";
import { useSetCheckIn } from "../hooks/useStreaks";
import { todayIso } from "../lib/dates";
import { errorMessage, statusOf, unit } from "../lib/status";
import { LevelPicker } from "./LevelPicker";

interface Props {
  streak: Streak;
}

export function StreakCard({ streak }: Props) {
  const { label, tone } = statusOf(streak);
  const { stats } = streak;

  return (
    <article className="card" style={{ "--c": streak.color } as CSSProperties}>
      <header className="card-head">
        <Link to={`/streaks/${streak.id}`} className="card-title">
          <span className="emoji">{streak.emoji || "•"}</span>
          <span>{streak.name}</span>
        </Link>
        <span className={`badge badge-${tone}`}>{label}</span>
      </header>

      <StreakContract streak={streak} />

      <div className="card-streak">
        <span className="flame" aria-hidden="true">
          🔥
        </span>
        <span className="count">{stats.current_streak}</span>
        <span className="unit">{unit(streak, stats.current_streak)}</span>
        {stats.best_streak > stats.current_streak && <span className="muted">· record {stats.best_streak}</span>}
      </div>

      {!streak.archived && <StreakCheck streak={streak} />}
    </article>
  );
}

/**
 * Version repliée : le nom, le compteur et l'état restent visibles, le reste s'ouvre au
 * clic. L'état ouvert vit dans la carte : une fois le streak coché, elle change de groupe sur
 * la page, React la recrée, et elle revient donc repliée.
 */
export function FoldedStreakCard({ streak }: Props) {
  const [open, setOpen] = useState(false);
  const { label, tone } = statusOf(streak);
  const { current_streak: current, best_streak: best } = streak.stats;

  return (
    <article className="card card-fold" style={{ "--c": streak.color } as CSSProperties}>
      <button type="button" className="fold-line" aria-expanded={open} onClick={() => setOpen(!open)}>
        <span className="fold-title">
          <span className="emoji" aria-hidden="true">
            {streak.emoji || "•"}
          </span>
          <span>{streak.name}</span>
        </span>
        <span className="fold-meta small">
          <span>
            <span aria-hidden="true">🔥 </span>
            {current} {unit(streak, current)}
          </span>
          <span className={`badge badge-${tone}`}>{label}</span>
        </span>
      </button>
      {open && (
        <div className="fold-body">
          <StreakContract streak={streak} />
          <StreakCheck streak={streak} />
          <p className="fold-foot small">
            <Link to={`/streaks/${streak.id}`} className="link-inline">
              Voir le détail
            </Link>
            {best > current && <span className="muted">record {best}</span>}
          </p>
        </div>
      )}
    </article>
  );
}

/** Le contrat dont ce streak est un engagement, s'il y en a un. */
function StreakContract({ streak: { contract } }: Props) {
  if (!contract) return null;
  return (
    <Link to={`/contrats/${contract.id}`} className="contract-link small" title="Ce streak est un engagement de ce contrat">
      {contract.emoji || "📜"} {contract.title}
    </Link>
  );
}

/** Cocher aujourd'hui à l'un des trois niveaux. */
function StreakCheck({ streak }: Props) {
  const setCheckIn = useSetCheckIn(streak.id);
  return (
    <>
      <p className="muted small">Aujourd'hui, j'ai fait :</p>
      <LevelPicker
        streak={streak}
        value={streak.stats.today_level}
        disabled={setCheckIn.isPending}
        onChange={(level) => setCheckIn.mutate({ date: todayIso(), level })}
        compact
      />
      {setCheckIn.isError && <p className="error">{errorMessage(setCheckIn.error)}</p>}
    </>
  );
}
