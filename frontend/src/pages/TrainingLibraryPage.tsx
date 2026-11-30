/**
 * Banque de séances : celles d'origine, en lecture seule, et les miennes. Le constructeur
 * pioche dans les deux ; une séance à moi n'est retenue que si elle tient dans le créneau.
 */

import { useState } from "react";

import type { Phase, SessionTemplate, TemplateInput } from "../api/types";
import { useDeleteTemplate, useLibrary, useSaveTemplate } from "../hooks/useTraining";
import { errorMessage } from "../lib/status";
import { PHASES, ROLES, durationText, roleLabel } from "../lib/training";

const EMPTY: TemplateInput = { role: "run_quality", phases: [], title: "", content: "", duration: 60 };
/** Les phases où le constructeur pioche dans la banque. */
const USABLE: readonly Phase[] = ["base", "develop", "specific", "taper"];

export function TrainingLibraryPage() {
  const library = useLibrary();
  const [editing, setEditing] = useState<number | "new" | null>(null);

  if (library.isPending) return <p className="muted">Chargement…</p>;
  if (library.isError) return <p className="error">{errorMessage(library.error)}</p>;
  const { mine, builtin } = library.data;

  return (
    <div className="section training-week">
      <section className="panel section">
        <div className="today-aside-head">
          <h2>Mes séances</h2>
          <button type="button" className="btn btn-primary" onClick={() => setEditing("new")}>
            + Ajouter
          </button>
        </div>
        <p className="muted small">Le prochain plan construit les utilisera en alternance avec celles d'origine. Un plan déjà créé ne change pas.</p>
        {editing === "new" && <TemplateForm id={null} initial={EMPTY} onDone={() => setEditing(null)} />}
        {mine.length === 0 && editing !== "new" && <p className="muted">Aucune pour l'instant.</p>}
        <ul className="plain rows">
          {mine.map((template) =>
            editing === template.id ? (
              <li key={template.id}>
                <TemplateForm id={template.id} initial={template} onDone={() => setEditing(null)} />
              </li>
            ) : (
              <li key={template.id}>
                <TemplateLine template={template} />
                <button type="button" className="link link-left" onClick={() => setEditing(template.id)}>
                  Modifier
                </button>
              </li>
            ),
          )}
        </ul>
      </section>
      <details className="panel section">
        <summary>Séances d'origine ({builtin.length})</summary>
        <p className="muted small">Les allures en min/km sont ajoutées à la construction du plan, d'après ton chrono sur 10 km.</p>
        <ul className="plain rows">
          {/* Liste fixe, jamais réordonnée : l'indice suffit comme clé. */}
          {builtin.map((template, index) => (
            <li key={index}>
              <TemplateLine template={template} />
            </li>
          ))}
        </ul>
      </details>
    </div>
  );
}

function TemplateLine({ template }: { template: SessionTemplate }) {
  return (
    <div>
      <p className="line">
        <strong>{template.title}</strong>
        <span className="muted small">
          {roleLabel(template.role)}
          {template.duration ? ` · ${durationText(template.duration)}` : ""}
          {template.phases.length > 0 && ` · ${template.phases.map((phase) => PHASES[phase]).join(", ")}`}
        </span>
      </p>
      {template.content && <p className="small">{template.content}</p>}
    </div>
  );
}

function TemplateForm({ id, initial, onDone }: { id: number | null; initial: TemplateInput; onDone: () => void }) {
  const save = useSaveTemplate(id);
  const remove = useDeleteTemplate();
  const { role, phases, title, content, duration } = initial;
  const [form, setForm] = useState<TemplateInput>({ role, phases, title, content, duration });
  const togglePhase = (phase: Phase) =>
    setForm({ ...form, phases: form.phases.includes(phase) ? form.phases.filter((p) => p !== phase) : [...form.phases, phase] });

  return (
    <form
      className="session-panel"
      onSubmit={(event) => {
        event.preventDefault();
        save.mutate(form, { onSuccess: onDone });
      }}
    >
      <div className="row">
        <label className="field">
          Type
          <select className="input" value={form.role} onChange={(e) => setForm({ ...form, role: e.target.value as TemplateInput["role"] })}>
            {ROLES.filter((r) => r.role !== "recovery").map(({ role: value, label }) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
        </label>
        <label className="field grow">
          Titre
          <input className="input" required maxLength={120} value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} />
        </label>
        <label className="field">
          Durée (min)
          <input
            type="number"
            className="input"
            min={10}
            max={600}
            step={5}
            required={form.role === "run_quality"}
            placeholder="selon la semaine"
            value={form.duration ?? ""}
            onChange={(e) => setForm({ ...form, duration: e.target.value ? Number(e.target.value) : null })}
          />
        </label>
      </div>
      <label className="field">
        Contenu
        <textarea className="input" rows={3} value={form.content} onChange={(e) => setForm({ ...form, content: e.target.value })} />
      </label>
      <fieldset className="checks plain-fieldset">
        <legend className="small muted">Phases où elle sert (aucune cochée : toutes)</legend>
        {USABLE.map((phase) => (
          <label key={phase} className="check">
            <input type="checkbox" checked={form.phases.includes(phase)} onChange={() => togglePhase(phase)} />
            {PHASES[phase]}
          </label>
        ))}
      </fieldset>
      {(save.error || remove.error) && <p className="error">{errorMessage(save.error ?? remove.error)}</p>}
      <div className="actions">
        <button type="submit" className="btn btn-primary" disabled={save.isPending}>
          Enregistrer
        </button>
        <button type="button" className="btn" onClick={onDone}>
          Annuler
        </button>
        {id && (
          <button type="button" className="btn btn-danger" disabled={remove.isPending} onClick={() => remove.mutate(id, { onSuccess: onDone })}>
            Supprimer
          </button>
        )}
      </div>
    </form>
  );
}
