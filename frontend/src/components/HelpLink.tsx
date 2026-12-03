/**
 * Petit « ? » qui ouvre la section du guide qui explique ce qu'on a sous les yeux.
 *
 * `section` est une clé de `GUIDE` (lib/guide.ts) : une faute de frappe est refusée à la
 * compilation, comme une prop typée d'un composant Vue en TypeScript.
 *
 * `newTab` : dans un formulaire pas encore enregistré (réglages, assistant), le guide s'ouvre dans
 * un nouvel onglet pour ne pas perdre la saisie en quittant la page.
 */

import { Link } from "react-router-dom";

import { GUIDE, type GuideSection } from "../lib/guide";

type Props = { section: GuideSection; label: string; newTab?: boolean };

export function HelpLink({ section, label, newTab = false }: Props) {
  // `newTab ? {...} : {}` puis `{...extra}` : les deux attributs ne sont posés que si besoin.
  const extra = newTab ? { target: "_blank", rel: "noreferrer" } : {};
  return (
    <Link
      to={`/entrainement/guide#${GUIDE[section]}`}
      className="help-link"
      title={`Guide : ${label}`}
      aria-label={`Guide : ${label}`}
      {...extra}
    >
      ?
    </Link>
  );
}
