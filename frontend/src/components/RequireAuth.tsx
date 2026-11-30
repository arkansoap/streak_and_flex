/**
 * Garde d'entrée : affiche l'app si on est connecté, l'écran de connexion sinon.
 *
 * Pas de route `/login` : l'écran remplace la page à la même adresse, donc une fois connecté
 * on se retrouve là où on voulait aller, sans redirection à gérer.
 * (Équivalent Vue : un `beforeEach` du routeur, mais sous forme de composant.)
 */

import type { ReactNode } from "react";

import { useMe } from "../hooks/useAuth";
import { LoginPage } from "../pages/LoginPage";

export function RequireAuth({ children }: { children: ReactNode }) {
  const me = useMe();

  // `data` d'abord : une fois la réponse connue, une erreur passagère ne doit pas masquer l'app.
  if (me.data) return me.data.authenticated ? children : <LoginPage />;

  if (me.isError) {
    return (
      <main className="login">
        <div className="panel login-panel">
          <p>L'app n'arrive pas à joindre le serveur.</p>
          <button className="btn" onClick={() => me.refetch()} disabled={me.isFetching}>
            Réessayer
          </button>
        </div>
      </main>
    );
  }
  return (
    <main className="login">
      <p className="muted">Chargement…</p>
    </main>
  );
}
