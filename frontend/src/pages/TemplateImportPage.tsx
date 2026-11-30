/**
 * Importer des séances par collage. Deux temps : l'app montre ce qu'elle a compris, puis on
 * coche, on corrige et on enregistre. Rien n'est écrit avant ; tout l'est d'un coup ou pas du tout.
 */

import { useState } from "react";
import { useNavigate } from "react-router-dom";

import type { BankSport, ImportDraft, TemplateInput, TrainingLibrary } from "../api/types";
import { TemplateEditor, TemplateFacts, TemplateLines } from "../components/TemplateEditor";
import { useImportTemplates, useLibrary, usePreviewImport } from "../hooks/useTraining";
import { useWayBack } from "../hooks/useWayBack";
import { BANK_SPORTS, toInput } from "../lib/blocks";
import { errorMessage } from "../lib/status";
import { SPORTS, roleLabel } from "../lib/training";

const EXAMPLE = `Seuil long : 20' EF + 3x10' seuil R=2' + 10' RC

Natation : 400 souple, 8 à 12 x 100 pull R=20s, 200 souple

Vélo
15' souple
3 à 5 x 8' au seuil R=4'
10' souple`;

/** Une séance lue, ce qu'on en garde, et sa correction éventuelle. */
interface Row {
  id: number;
  draft: ImportDraft;
  input: TemplateInput;
  keep: boolean;
  corrected: boolean;
}

export function TemplateImportPage() {
  const library = useLibrary();
  const navigate = useNavigate();
  const back = useWayBack();
  const read = usePreviewImport();
  const save = useImportTemplates();
  const [text, setText] = useState("");
  const [sport, setSport] = useState<BankSport | "">("");
  const [perLine, setPerLine] = useState(false);
  const [rows, setRows] = useState<Row[]>([]);

  if (library.isPending) return <p className="muted">Chargement…</p>;
  if (library.isError) return <p className="error">{errorMessage(library.error)}</p>;

  const analyse = () =>
    read.mutate(
      { text, sport, per_line: perLine },
      { onSuccess: (drafts) => setRows(drafts.map((draft, id) => ({ id, draft, input: toInput(draft.input), keep: draft.error === "", corrected: false }))) },
    );
  const kept = rows.filter((row) => row.keep);
  const patch = (id: number, change: Partial<Row>) => setRows((prev) => prev.map((row) => (row.id === id ? { ...row, ...change } : row)));

  return (
    <div className="section training-week">
      <header className="page-head">
        <h1>Importer des séances</h1>
      </header>

      <form
        className="panel section"
        onSubmit={(event) => {
          event.preventDefault();
          analyse();
        }}
      >
        <label className="field">
          Colle tes séances
          <textarea className="input" rows={10} required placeholder={EXAMPLE} value={text} onChange={(e) => setText(e.target.value)} />
        </label>
        <div className="row">
          <label className="field">
            Découpage
            <select className="input" value={perLine ? "line" : "block"} onChange={(e) => setPerLine(e.target.value === "line")}>
              <option value="block">Séances séparées par une ligne vide</option>
              <option value="line">Une séance par ligne</option>
            </select>
          </label>
          <label className="field">
            Sport
            <select className="input" value={sport} onChange={(e) => setSport(e.target.value as BankSport | "")}>
              <option value="">Le deviner</option>
              {BANK_SPORTS.map((value) => (
                <option key={value} value={value}>
                  {SPORTS[value].label}
                </option>
              ))}
            </select>
          </label>
        </div>
        {read.isError && <p className="error">{errorMessage(read.error)}</p>}
        <div className="actions">
          <button type="submit" className="btn btn-primary" disabled={read.isPending || !text.trim()}>
            Lire le texte
          </button>
          <button type="button" className="btn" onClick={() => navigate(back)}>
            Annuler
          </button>
        </div>
      </form>

      {rows.length > 0 && (
        <section className="section">
          <h2>Ce que j'ai compris</h2>
          <p className="muted small">Vérifie, corrige, décoche ce que tu ne veux pas. Rien n'est encore enregistré.</p>
          <ul className="plain import-rows">
            {rows.map((row) => (
              <ImportRow key={row.id} row={row} library={library.data} onChange={(change) => patch(row.id, change)} />
            ))}
          </ul>
          {save.isError && <p className="error">{errorMessage(save.error)}</p>}
          <div className="actions">
            <button
              type="button"
              className="btn btn-primary"
              disabled={kept.length === 0 || save.isPending}
              onClick={() => save.mutate(kept.map((row) => row.input), { onSuccess: () => navigate("/entrainement/banque?filtre=miennes") })}
            >
              {kept.length > 1 ? `Ajouter ces ${kept.length} séances` : "Ajouter cette séance"}
            </button>
          </div>
        </section>
      )}
    </div>
  );
}

function ImportRow({ row, library, onChange }: { row: Row; library: TrainingLibrary; onChange: (change: Partial<Row>) => void }) {
  const [editing, setEditing] = useState(false);
  const { draft, input } = row;
  const broken = draft.error !== "" && !row.corrected;

  if (editing) {
    return (
      <li className="import-row">
        <TemplateEditor
          initial={input}
          library={library}
          submitLabel="Garder cette correction"
          onSubmit={(next) => {
            onChange({ input: next, corrected: true, keep: true });
            setEditing(false);
          }}
          onCancel={() => setEditing(false)}
        />
      </li>
    );
  }

  return (
    <li className="import-row">
      <label className="check">
        <input type="checkbox" checked={row.keep} disabled={broken} onChange={(e) => onChange({ keep: e.target.checked })} />
        <span>
          <strong>{input.title || "Sans titre"}</strong> <span className="muted small">{roleLabel(input.role)}</span>
        </span>
      </label>
      {row.corrected ? (
        <p className="small muted">Corrigée à la main.</p>
      ) : (
        <>
          {draft.preview && (
            <>
              <TemplateFacts template={draft.preview} />
              <TemplateLines lines={draft.preview.lines} />
            </>
          )}
          {broken && <p className="notice notice-warning small">À corriger avant de l'ajouter : {draft.error}</p>}
          {draft.unread.length > 0 && <p className="notice notice-warning small">Pas compris, gardé en texte : {draft.unread.join(" · ")}</p>}
          {draft.guessed.length > 0 && <p className="notice small">Intensité supposée, à vérifier : {draft.guessed.join(" · ")}</p>}
        </>
      )}
      <details className="small">
        <summary>Texte collé</summary>
        <p className="session-content">{draft.source}</p>
      </details>
      <button type="button" className="btn btn-left" onClick={() => setEditing(true)}>
        Corriger
      </button>
    </li>
  );
}
