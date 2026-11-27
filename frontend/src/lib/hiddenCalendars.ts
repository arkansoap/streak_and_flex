/**
 * Calendriers Google masqués par l'utilisateur, mémorisés sur l'appareil (`localStorage`).
 *
 * Partagé par la page Agenda (qui affiche les boutons pour masquer / afficher) et la page
 * Aujourd'hui (qui applique le même filtre). Le filtre est fait dans le navigateur : l'API
 * renvoie toujours tous les calendriers.
 */

const HIDDEN_KEY = "agenda.hiddenCalendars";

/** Lecture tolérante : ensemble vide en navigation privée ou si le stockage est bloqué. */
export function loadHidden(): Set<string> {
  try {
    const raw = window.localStorage.getItem(HIDDEN_KEY);
    return new Set(raw ? (JSON.parse(raw) as string[]) : []);
  } catch {
    return new Set();
  }
}

export function saveHidden(hidden: Set<string>) {
  try {
    window.localStorage.setItem(HIDDEN_KEY, JSON.stringify([...hidden]));
  } catch {
    /* stockage indisponible : le choix ne survit pas au rechargement, rien de grave */
  }
}
