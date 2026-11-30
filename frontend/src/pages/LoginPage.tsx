/**
 * Écran de connexion. Les attributs `name` et `autoComplete` sont ceux qu'attendent les
 * gestionnaires de mots de passe (Chrome, Android) pour proposer d'enregistrer puis remplir.
 *
 * Champs « non contrôlés » : au lieu d'un `useState` par champ, on lit le formulaire à
 * l'envoi avec `FormData`. C'est plus court, et ça marche aussi quand le navigateur remplit
 * les champs lui-même sans déclencher `onChange`.
 */

import type { FormEvent } from "react";

import { useLogin } from "../hooks/useAuth";

export function LoginPage() {
  const login = useLogin();

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    login.mutate({ username: String(data.get("username")).trim(), password: String(data.get("password")) });
  }

  return (
    <main className="login">
      <form className="panel login-panel" onSubmit={submit}>
        <h1 className="brand">
          Streak <span>&amp;</span> Flex
        </h1>
        <label className="field">
          Identifiant
          <input className="input" name="username" autoComplete="username" autoCapitalize="none" autoCorrect="off" spellCheck={false} required autoFocus />
        </label>
        <label className="field">
          Mot de passe
          <input className="input" name="password" type="password" autoComplete="current-password" required />
        </label>
        {/* `role="alert"` : un lecteur d'écran lit le message dès qu'il apparaît. */}
        {login.error && (
          <p className="error" role="alert">
            {login.error.message}
          </p>
        )}
        <button className="btn btn-primary login-submit" disabled={login.isPending}>
          {login.isPending ? "Connexion…" : "Se connecter"}
        </button>
      </form>
    </main>
  );
}
