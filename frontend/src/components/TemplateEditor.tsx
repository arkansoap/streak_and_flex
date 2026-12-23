/**
 * Formulaire complet d'une séance de la banque : titre, type, blocs, étiquettes, et l'aperçu
 * calculé par le serveur pendant la saisie. Sert à créer, modifier, dupliquer, et à corriger une
 * séance importée.
 */

import type { FormEvent, ReactNode } from "react";
import { useState } from "react";

import type { Block, Phase, RaceKind, SessionRole, SessionTemplate, TemplateInput, TemplateUsage, TrainingLibrary } from "../api/types";
import { useTemplatePreview } from "../hooks/useTraining";
import { INTENSITIES, USAGES, durationRange, isBankRole, metersRange, sportOf, starterBlocks } from "../lib/blocks";
import { errorMessage } from "../lib/status";
import { PHASES, RACE_KINDS, ROLES } from "../lib/training";
import { BlockEditor } from "./BlockEditor";
import { WatchSteps } from "./WatchSteps";

/** Les phases où le constructeur pioche dans la banque. */
const USABLE: readonly Phase[] = ["base", "develop", "specific", "taper"];

interface Props {
  initial: TemplateInput;
  library: TrainingLibrary;
  submitLabel: string;
  pending?: boolean;
  error?: Error | null;
  onSubmit: (input: TemplateInput) => void;
  onCancel: () => void;
  /** Boutons en plus, à droite d'Annuler (Supprimer, Rétablir…). */
  children?: ReactNode;
}

export function TemplateEditor({ initial, library, submitLabel, pending, error, onSubmit, onCancel, children }: Props) {
  const [form, setForm] = useState(initial);
  const sport = sportOf(form.role);
  const set = (patch: Partial<TemplateInput>) => setForm((prev) => ({ ...prev, ...patch }));

  /**
   * Changer de sport : les blocs de départ, encore intacts, sont remplacés par ceux du nouveau
   * sport ; les autres restent, avec une intensité du nouveau sport si la leur n'y existe pas.
   */
  function setRole(role: SessionRole) {
    const next = sportOf(role);
    if (next === sport) return set({ role });
    const untouched = JSON.stringify(form.blocks) === JSON.stringify(starterBlocks(sport, library.zones));
    if (untouched || form.blocks.length === 0) return set({ role, blocks: starterBlocks(next, library.zones) });
    const zones = library.zones[next];
    const keep = (block: Block) => block.sport !== "" || zones.some((zone) => zone.key === block.zone);
    set({ role, blocks: form.blocks.map((block) => (keep(block) ? block : { ...block, zone: zones[0]?.key ?? "" })) });
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    onSubmit(form);
  }

  return (
    <form className="template-form" onSubmit={submit}>
      <section className="panel section">
        <div className="row">
          <label className="field grow">
            Titre
            <input className="input" required maxLength={120} value={form.title} onChange={(e) => set({ title: e.target.value })} />
          </label>
          <label className="field">
            Type
            <select className="input" value={form.role} onChange={(e) => setRole(e.target.value as SessionRole)}>
              {ROLES.filter(({ role }) => isBankRole(role)).map(({ role, label }) => (
                <option key={role} value={role}>
                  {label}
                </option>
              ))}
            </select>
          </label>
        </div>
      </section>

      <section className="panel section">
        <h2>Blocs</h2>
        <p className="muted small">
          Le second nombre, facultatif, ouvre une fourchette : le plan choisit où s'y placer selon le créneau et la semaine.
        </p>
        <BlockEditor blocks={form.blocks} sport={sport} zones={library.zones} onChange={(blocks) => set({ blocks })} />
      </section>

      <Preview input={form} />

      <section className="panel section">
        <h2>Réglages</h2>
        <div className="row">
          <label className="field">
            Usage
            <select className="input" value={form.usage} onChange={(e) => set({ usage: e.target.value as TemplateUsage })}>
              {USAGES.map(({ usage, label }) => (
                <option key={usage} value={usage}>
                  {label}
                </option>
              ))}
            </select>
          </label>
          <label className="field">
            Difficulté
            <select
              className="input"
              value={form.hard === null ? "auto" : form.hard ? "hard" : "easy"}
              onChange={(e) => set({ hard: e.target.value === "auto" ? null : e.target.value === "hard" })}
            >
              <option value="auto">Déduite des blocs</option>
              <option value="hard">Dure (jamais deux d'affilée)</option>
              <option value="easy">Pas dure</option>
            </select>
          </label>
        </div>
        <label className="check">
          <input type="checkbox" checked={form.favorite} onChange={(e) => set({ favorite: e.target.checked })} />
          Favorite : elle revient plus souvent
        </label>
        <Tags
          legend="Phases où elle sert (aucune cochée : toutes)"
          options={USABLE.map((phase) => [phase, PHASES[phase]])}
          selected={form.phases}
          onChange={(phases) => set({ phases })}
        />
        <Tags<RaceKind>
          legend="Courses qu'elle prépare (aucune cochée : toutes)"
          options={RACE_KINDS.map(({ kind, label }) => [kind, label])}
          selected={form.races}
          onChange={(races) => set({ races })}
        />
        <Tags legend="Matériel ou lieu" options={Object.entries(library.gear)} selected={form.gear} onChange={(gear) => set({ gear })} />
      </section>

      {error && <p className="error">{errorMessage(error)}</p>}
      <div className="actions">
        <button type="submit" className="btn btn-primary" disabled={pending}>
          {submitLabel}
        </button>
        <button type="button" className="btn" onClick={onCancel}>
          Annuler
        </button>
        {children}
      </div>
    </form>
  );
}

/** Ce que l'app déduit des blocs. Un titre vide n'empêche pas l'aperçu : on en prête un. */
function Preview({ input }: { input: TemplateInput }) {
  const preview = useTemplatePreview({ ...input, title: input.title.trim() || "Sans titre" });
  return (
    <section className="panel section" aria-live="polite">
      <h2>Aperçu</h2>
      {preview.isError ? (
        <p className="muted">{errorMessage(preview.error)}</p>
      ) : preview.data ? (
        <>
          <TemplateFacts template={preview.data} />
          <TemplateLines lines={preview.data.lines} />
          <h3 className="small">Sur la montre</h3>
          <WatchSteps watch={preview.data.watch} />
        </>
      ) : (
        <p className="muted">Calcul…</p>
      )}
    </section>
  );
}

/** Durée, distance et difficulté, en une ligne. */
export function TemplateFacts({ template }: { template: SessionTemplate }) {
  const meters = metersRange(template);
  const forced = template.hard !== null && template.hard !== (template.intensity === "hard");
  return (
    <p className="facts small muted">
      <span>{durationRange(template)}</span>
      {meters && <span>{meters}</span>}
      <span>{forced ? (template.is_hard ? "dure (choisi)" : "pas dure (choisi)") : INTENSITIES[template.intensity]}</span>
    </p>
  );
}

export function TemplateLines({ lines }: { lines: string[] }) {
  return (
    <ul className="plain template-lines">
      {lines.map((line, index) => (
        <li key={index}>{line}</li>
      ))}
    </ul>
  );
}

interface TagsProps<T extends string> {
  legend: string;
  /** Paires [valeur, libellé]. */
  options: readonly (readonly [T, string])[];
  selected: readonly T[];
  onChange: (selected: T[]) => void;
}

function Tags<T extends string>({ legend, options, selected, onChange }: TagsProps<T>) {
  const toggle = (value: T) => onChange(selected.includes(value) ? selected.filter((v) => v !== value) : [...selected, value]);
  return (
    <fieldset className="plain-fieldset tags">
      <legend className="small muted">{legend}</legend>
      {options.map(([value, label]) => (
        <label key={value} className={`tag ${selected.includes(value) ? "selected" : ""}`}>
          <input type="checkbox" checked={selected.includes(value)} onChange={() => toggle(value)} />
          {label}
        </label>
      ))}
    </fieldset>
  );
}
