/**
 * Onglet Guide de l'entraînement : le texte vit dans `content/guide-entrainement.md`, écrit
 * pour l'utilisateur (pas pour le code). Il est intégré au moment de la compilation grâce au
 * suffixe `?raw` de Vite : l'import donne le fichier sous forme de chaîne, sans requête au serveur.
 *
 * Chaque titre reçoit un identifiant tiré de son texte (`guideAnchor`), ce qui permet aux petits
 * liens « ? » des autres pages d'ouvrir directement la bonne section (`/entrainement/guide#…`).
 */

import { useEffect, type ReactNode } from "react";
import Markdown, { type Components } from "react-markdown";
import { Link, useLocation } from "react-router-dom";
import remarkGfm from "remark-gfm";

import guide from "../content/guide-entrainement.md?raw";
import { guideAnchor } from "../lib/guide";

/** Le texte brut d'un titre, même s'il contient du gras ou un lien (des éléments imbriqués). */
function textOf(node: ReactNode): string {
  if (typeof node === "string" || typeof node === "number") return String(node);
  if (Array.isArray(node)) return node.map(textOf).join("");
  // Un élément React : son texte est dans ses `children`.
  if (node && typeof node === "object" && "props" in node) {
    return textOf((node.props as { children?: ReactNode }).children);
  }
  return "";
}

// Le sommaire : les titres de niveau 2 (« ## ») du fichier, dans l'ordre.
const SECTIONS = guide
  .split("\n")
  .filter((line) => line.startsWith("## "))
  .map((line) => line.slice(3).trim());

/**
 * Comment afficher certains éléments du Markdown. C'est l'équivalent d'un slot nommé en Vue :
 * on remplace le rendu par défaut d'un `h2`, d'un tableau ou d'un lien.
 */
const components: Components = {
  h2: ({ children }) => <h2 id={guideAnchor(textOf(children))}>{children}</h2>,
  h3: ({ children }) => <h3 id={guideAnchor(textOf(children))}>{children}</h3>,
  // Un tableau large défile de côté sur téléphone au lieu d'élargir la page.
  table: ({ children }) => (
    <div className="table-scroll">
      <table>{children}</table>
    </div>
  ),
  // Un lien vers une section du guide passe par le routeur, pour que la page défile jusqu'à elle.
  a: ({ href, children }) =>
    href?.startsWith("#") ? (
      <Link to={{ hash: href }} className="link-inline">
        {children}
      </Link>
    ) : (
      <a href={href} className="link-inline" target="_blank" rel="noreferrer">
        {children}
      </a>
    ),
};

export function GuidePage() {
  const { hash } = useLocation();

  // Arrivée sur `/entrainement/guide#creneaux-fixes` : défiler jusqu'à la section. Le routeur ne
  // le fait pas tout seul, la page étant affichée par JavaScript après le chargement.
  useEffect(() => {
    if (!hash) return;
    document.getElementById(decodeURIComponent(hash.slice(1)))?.scrollIntoView();
  }, [hash]);

  return (
    <div className="guide">
      <nav className="card guide-toc" aria-label="Sommaire du guide">
        <strong>Sommaire</strong>
        <ol>
          {SECTIONS.map((title) => (
            <li key={title}>
              <Link to={{ hash: guideAnchor(title) }} className="link-inline">
                {title}
              </Link>
            </li>
          ))}
        </ol>
      </nav>
      <Markdown remarkPlugins={[remarkGfm]} components={components}>
        {guide}
      </Markdown>
    </div>
  );
}
