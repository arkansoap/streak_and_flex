/**
 * La séance telle que la montre la verra : étapes, répétitions, fin, cibles chiffrées.
 *
 * Tout vient du serveur (`watch`), déjà en mots : ce composant ne fait que la mise en page.
 * Composant récursif : un groupe de répétitions se dessine avec ce même composant, un cran plus
 * à droite (comme un composant Vue qui s'appelle lui-même par son nom).
 */

import type { Watch, WatchItem } from "../api/types";

export function WatchSteps({ watch }: { watch: Watch }) {
  if (watch.steps.length === 0) return <p className="muted small">Pas d'étapes : la montre n'aura que le titre.</p>;
  return (
    <>
      <WatchList items={watch.steps} />
      {watch.warnings.length > 0 && (
        <ul className="plain watch-warnings small">
          {watch.warnings.map((warning) => (
            <li key={warning}>⚠ {warning}</li>
          ))}
        </ul>
      )}
    </>
  );
}

function WatchList({ items }: { items: WatchItem[] }) {
  return (
    <ol className="plain watch-list">
      {items.map((item, index) => (
        // Les étapes n'ont pas d'identifiant ; la liste est recalculée en entier à chaque aperçu.
        <li key={index} className={`watch-item watch-${item.kind === "repeat" ? "repeat" : item.type}`}>
          {item.kind === "repeat" ? (
            <>
              <span className="watch-times">{item.text}</span>
              <WatchList items={item.steps} />
            </>
          ) : (
            <WatchStep item={item} />
          )}
        </li>
      ))}
    </ol>
  );
}

function WatchStep({ item }: { item: WatchItem }) {
  // `filter(Boolean)` retire les morceaux vides ; le `as string[]` dit à TypeScript ce qu'il reste.
  const parts = [item.end?.text, item.target?.text, item.target2?.text, ...item.details].filter(Boolean) as string[];
  return (
    <div className="watch-step">
      <span className="watch-label">{item.label}</span>
      {parts.length > 0 && <span className="watch-parts">{parts.join(" · ")}</span>}
      {item.note && <span className="watch-note small muted">{item.note}</span>}
    </div>
  );
}
