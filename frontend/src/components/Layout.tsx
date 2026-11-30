/**
 * Gabarit commun : barre de navigation + `<Outlet />` (l'équivalent de `<router-view>`).
 *
 * Responsive : au-dessus de 640 px, une barre en haut (texte seul). En dessous, les
 * mêmes liens deviennent une barre d'onglets fixée en bas de l'écran, icône + libellé,
 * à portée de pouce. C'est le CSS qui bascule (`.topbar nav`), pas le composant.
 *
 * À côté du nom, un petit témoin dit quand une synchronisation Google est en cours ou a
 * échoué (hooks/useAutoSync.ts).
 *
 * La barre ne porte que des destinations (cinq au plus pour tenir sur un téléphone) ;
 * les actions de création (« + Nouveau ») sont dans l'en-tête de leur page.
 * Le pied de page porte le compte connecté et la déconnexion : rare, donc hors de portée
 * d'un geste accidentel dans la barre.
 *
 * `end: true` sur l'accueil : sans lui, « / » serait actif sur toutes les pages.
 */

import { Link, NavLink, Outlet } from "react-router-dom";

import { useLogout, useMe } from "../hooks/useAuth";
import { useAutoSync } from "../hooks/useAutoSync";

const LINKS = [
  {
    to: "/",
    label: "Aujourd'hui",
    end: true,
    icon: "M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8zM12 2v2M12 20v2M2 12h2M20 12h2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4",
  },
  { to: "/taches", label: "Tâches", end: false, icon: "M4 5h16v14H4zM8 12l3 3 5-6" },
  { to: "/contrats", label: "Contrats", end: false, icon: "M7 3h8l4 4v14H7zM15 3v4h4M10 12h6M10 16h4" },
  { to: "/entrainement", label: "Entraînement", end: false, icon: "M6 8v8M3 10v4M18 8v8M21 10v4M6 12h12" },
  { to: "/streaks", label: "Streaks", end: false, icon: "M4 19h16M4 14l4-4 4 3 8-8" },
];

export function Layout() {
  // Monté ici, donc une seule fois et sur toutes les pages : la synchronisation avec Google
  // tourne tant que l'app est ouverte, quelle que soit la page affichée.
  const { syncing, failed } = useAutoSync();
  const me = useMe();
  const logout = useLogout();
  return (
    <>
      <header className="topbar">
        <NavLink to="/" className="brand">
          Streak <span>&amp;</span> Flex
        </NavLink>
        {/* `role="status"` : un lecteur d'écran annonce le texte quand il apparaît. */}
        <span className="sync-state small" role="status">
          {syncing ? (
            <span className="muted">Synchro Google…</span>
          ) : failed ? (
            <Link to="/taches/agenda" className="sync-failed">
              Synchro Google en échec
            </Link>
          ) : null}
        </span>
        <nav aria-label="Navigation principale">
          {LINKS.map(({ to, label, end, icon }) => (
            <NavLink key={to} to={to} end={end} className="nav-link">
              <svg className="nav-icon" viewBox="0 0 24 24" width="22" height="22" aria-hidden="true">
                <path d={icon} fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
              </svg>
              <span>{label}</span>
            </NavLink>
          ))}
        </nav>
      </header>
      <main className="container">
        <Outlet />
        <footer className="account small muted">
          <span>Connecté : {me.data?.username}</span>
          <button className="btn" onClick={() => logout.mutate()} disabled={logout.isPending}>
            Se déconnecter
          </button>
          {logout.isError && <span className="error">La déconnexion n'a pas abouti.</span>}
        </footer>
      </main>
    </>
  );
}
