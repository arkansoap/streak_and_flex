/**
 * Page Streaks : toutes les cartes, actives ou archivées.
 *
 * Les archives ne sont pas une page à part mais un filtre : deux adresses
 * (`/streaks` et `/streaks/archives`) rendent ce même composant avec la prop `archived`.
 * Les deux boutons du filtre sont des `NavLink` : React Router leur dit s'ils sont
 * actifs (`isActive`), on n'a pas d'état à tenir nous-mêmes.
 */

import { Link, NavLink } from "react-router-dom";

import { StreakCard } from "../components/StreakCard";
import { useStreaks } from "../hooks/useStreaks";
import { errorMessage } from "../lib/status";

interface Props {
  archived?: boolean;
}

const filterClass = ({ isActive }: { isActive: boolean }) => `btn ${isActive ? "btn-active" : ""}`;

export function StreaksPage({ archived = false }: Props) {
  const { data, isPending, isError, error } = useStreaks(archived);

  return (
    <>
      <header className="page-head">
        <h1>Mes streaks</h1>
        <div className="actions">
          <div className="btn-group" role="group" aria-label="Streaks affichés">
            <NavLink to="/streaks" end className={filterClass}>
              Actifs
            </NavLink>
            <NavLink to="/streaks/archives" className={filterClass}>
              Archivés
            </NavLink>
          </div>
          {/* Libellé court pour tenir sur une ligne au téléphone ; `aria-label` donne le nom complet aux lecteurs d'écran. */}
          <Link to="/streaks/new" className="btn btn-primary" aria-label="Nouveau streak">
            + Nouveau
          </Link>
        </div>
      </header>

      {isPending && <p className="muted">Chargement…</p>}
      {isError && <p className="error">{errorMessage(error)}</p>}

      {data && data.length === 0 && (
        <div className="empty">
          {archived ? (
            <p>Aucun streak archivé.</p>
          ) : (
            <>
              <h2>Pas encore de streak</h2>
              <p>Crée ton premier suivi : une habitude, un projet, avec trois niveaux pour tenir même les jours difficiles.</p>
              <Link to="/streaks/new" className="btn btn-primary">
                Créer un streak
              </Link>
            </>
          )}
        </div>
      )}

      {data && data.length > 0 && (
        <div className="cards">
          {data.map((streak) => (
            <StreakCard key={streak.id} streak={streak} />
          ))}
        </div>
      )}
    </>
  );
}
