/**
 * Recalculer la fin de la semaine en cours avec les réglages du moment (un créneau fixe ajouté,
 * du temps en plus ou en moins). Rien ne s'écrit avant « Appliquer » ; le serveur refuse si la
 * semaine a changé depuis l'aperçu (la `signature` ne correspond plus).
 */

import { Link, useNavigate } from "react-router-dom";

import { VersionCompare } from "../components/VersionCompare";
import { useApplyRefresh, useRefreshPreview } from "../hooks/useTraining";
import { mondayOf, todayIso } from "../lib/dates";
import { errorMessage } from "../lib/status";

const BACK = "/entrainement";

export function RefreshWeekPage() {
  const navigate = useNavigate();
  const preview = useRefreshPreview();
  const apply = useApplyRefresh();

  if (preview.isPending) return <p className="muted">Calcul de la fin de semaine…</p>;
  if (preview.isError) {
    return (
      <div className="empty">
        <p className="error">{errorMessage(preview.error)}</p>
        <Link to={BACK} className="btn">
          Retour
        </Link>
      </div>
    );
  }
  const shown = preview.data;

  return (
    <div className="form builder">
      <h1>Recalculer la fin de semaine</h1>
      <p className="muted small">
        Les jours qui restent, refaits avec tes réglages du moment. Les jours passés et tes séances validées ou retouchées ne bougent pas ; la sortie longue et la qualité
        prévues ne grandissent pas. Les semaines suivantes, elles, reçoivent des propositions.
      </p>
      {shown.unchanged ? (
        <p className="notice notice-good small">Rien à changer : tes réglages donnent la même fin de semaine.</p>
      ) : (
        <section className="section">
          {shown.warnings.map((text) => (
            <p key={text} className="notice notice-warning small">
              {text}
            </p>
          ))}
          <VersionCompare monday={mondayOf(todayIso())} current={shown.current} proposed={shown.proposed} open />
        </section>
      )}
      {apply.isError && <p className="error">{errorMessage(apply.error)}</p>}
      <div className="actions">
        {!shown.unchanged && (
          <button type="button" className="btn btn-primary" disabled={apply.isPending} onClick={() => apply.mutate(shown.signature, { onSuccess: () => navigate(BACK) })}>
            Appliquer
          </button>
        )}
        <Link to={BACK} className="btn">
          {shown.unchanged ? "Retour" : "Annuler"}
        </Link>
      </div>
    </div>
  );
}
