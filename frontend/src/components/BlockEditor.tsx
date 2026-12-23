/**
 * Éditeur des blocs d'une séance : on les empile, on les déplace, on les duplique.
 *
 * Chaque bloc est aussi une étape de séance Garmin : type d'étape, fin au bouton tour, cible,
 * nage et matériel, exercice du catalogue Garmin. Ces réglages vivent dans un volet replié :
 * laissés sur « Auto », ils se déduisent de l'intensité, et l'aperçu « Sur la montre » (calculé
 * par le serveur) dit ce qu'ils donnent.
 *
 * Composant « contrôlé » : il ne garde rien, il reçoit la liste et rend la nouvelle liste
 * (l'équivalent d'un `v-model` sur un tableau). On ne modifie jamais le tableau reçu, on en
 * construit un autre : c'est en voyant une nouvelle référence que React redessine. Un groupe
 * répété contient lui-même un `BlockEditor` (`nested`), qui ne propose pas d'autre groupe.
 */

import { useMemo, useState } from "react";

import type { BankSport, Block, BlockKind, BlockUnit, CoreSport, RestMode, RestUnit, StepTarget, TrainingLibrary, Zone } from "../api/types";
import { useGarminExercises } from "../hooks/useTraining";
import {
  EFFORT_UNITS,
  EQUIPMENT,
  EXERCISE_UNITS,
  KIND_LABELS,
  REST_MODES,
  REST_UNITS,
  STEP_LABELS,
  STEP_TYPES,
  STROKES,
  TARGETS,
  UNIT_LABELS,
  hasWatchChoice,
  newBlock,
} from "../lib/blocks";
import { CORE_SPORTS, SPORTS } from "../lib/training";

interface Props {
  blocks: Block[];
  sport: BankSport;
  zones: TrainingLibrary["zones"];
  onChange: (blocks: Block[]) => void;
  /** Dans un groupe : pas de groupe dans le groupe. */
  nested?: boolean;
}

export function BlockEditor({ blocks, sport, zones, onChange, nested = false }: Props) {
  const own: BlockKind[] = sport === "strength" ? ["exercise"] : ["effort", "repeat"];
  const kinds: BlockKind[] = [...own, ...(nested ? [] : (["group"] as BlockKind[])), "text"];
  const what = nested ? "l'étape" : "le bloc";

  function replace(index: number, block: Block) {
    onChange(blocks.map((current, i) => (i === index ? block : current)));
  }
  function move(index: number, shift: -1 | 1) {
    const next = [...blocks];
    [next[index], next[index + shift]] = [next[index + shift], next[index]];
    onChange(next);
  }

  return (
    <div className={nested ? "blocks blocks-nested" : "blocks"}>
      <ol className="plain blocks-list">
        {blocks.map((block, index) => (
          // Les blocs n'ont pas d'identifiant et tous leurs champs sont contrôlés : l'indice suffit.
          <li key={index} className="block">
            <div className="block-head">
              <span className="block-kind">
                {index + 1}. {headLabel(block)}
              </span>
              <span className="block-tools">
                <button type="button" className="btn btn-icon" aria-label={`Monter ${what} ${index + 1}`} disabled={index === 0} onClick={() => move(index, -1)}>
                  ↑
                </button>
                <button
                  type="button"
                  className="btn btn-icon"
                  aria-label={`Descendre ${what} ${index + 1}`}
                  disabled={index === blocks.length - 1}
                  onClick={() => move(index, 1)}
                >
                  ↓
                </button>
                <button
                  type="button"
                  className="btn btn-icon"
                  aria-label={`Dupliquer ${what} ${index + 1}`}
                  onClick={() => onChange([...blocks.slice(0, index + 1), block, ...blocks.slice(index + 1)])}
                >
                  ⧉
                </button>
                <button
                  type="button"
                  className="btn btn-icon btn-danger"
                  aria-label={`Retirer ${what} ${index + 1}`}
                  onClick={() => onChange(blocks.filter((_, i) => i !== index))}
                >
                  ✕
                </button>
              </span>
            </div>
            <BlockFields block={block} sport={sport} zones={zones} onChange={(next) => replace(index, next)} />
          </li>
        ))}
      </ol>
      <div className="actions" role="group" aria-label={nested ? "Ajouter une étape au groupe" : "Ajouter un bloc"}>
        {kinds.map((kind) => (
          <button key={kind} type="button" className="btn" onClick={() => onChange([...blocks, newBlock(kind, sport, zones)])}>
            + {KIND_LABELS[kind]}
          </button>
        ))}
      </div>
    </div>
  );
}

/** « Échauffement », « Répétitions », « Squats »… : ce qui distingue le bloc dans la liste. */
function headLabel(block: Block): string {
  if (block.kind === "exercise" && block.name.trim()) return block.name.trim();
  if ((block.kind === "effort" || block.kind === "repeat") && block.step) {
    return block.kind === "repeat" ? `${KIND_LABELS.repeat} (${STEP_LABELS[block.step].toLowerCase()})` : STEP_LABELS[block.step];
  }
  return KIND_LABELS[block.kind];
}

interface FieldsProps {
  block: Block;
  sport: BankSport;
  zones: TrainingLibrary["zones"];
  onChange: (block: Block) => void;
}

function BlockFields({ block, sport, zones, onChange }: FieldsProps) {
  const set = (patch: Partial<Block>) => onChange({ ...block, ...patch });
  const own = block.sport || sport;
  const note = (label: string, placeholder: string) => (
    <label className="field grow">
      {label}
      <input className="input" maxLength={2000} placeholder={placeholder} value={block.note} onChange={(e) => set({ note: e.target.value })} />
    </label>
  );

  if (block.kind === "text") {
    return (
      <>
        <label className="field">
          Texte
          <textarea className="input" rows={2} maxLength={2000} required value={block.note} onChange={(e) => set({ note: e.target.value })} />
        </label>
        <div className="row">
          <NumberField label="Durée (min)" hint="0 si elle ne compte pas" min={0} max={600} value={block.value} onChange={(value) => set({ value, unit: "min" })} />
        </div>
        <p className="muted small">Sur la montre : une étape « autre » qui se termine à l'appui du bouton tour, ce texte en note.</p>
      </>
    );
  }

  if (block.kind === "group") {
    return (
      <>
        <div className="row">
          <RangeField
            label="Tours"
            low={block.reps}
            high={block.reps_max}
            max={60}
            onChange={(reps, reps_max) => set({ reps: Math.max(1, Math.round(reps)), reps_max: reps_max && Math.round(reps_max) })}
          />
          <Rest block={block} units={REST_UNITS} modes={["", "lap"]} label="Entre les tours" onChange={set} />
        </div>
        <BlockEditor blocks={block.steps} sport={sport} zones={zones} nested onChange={(steps) => set({ steps })} />
        <div className="row">{note("Précision", "en circuit, sans pause…")}</div>
      </>
    );
  }

  if (block.kind === "exercise") {
    return (
      <>
        <div className="row">
          <label className="field grow">
            Exercice
            <input className="input" required maxLength={80} value={block.name} onChange={(e) => set({ name: e.target.value })} />
          </label>
        </div>
        <ExercisePicker value={block.exercise} onChange={(exercise) => set({ exercise })} />
        <div className="row">
          <RangeField
            label="Séries"
            low={block.reps}
            high={block.reps_max}
            max={60}
            onChange={(reps, reps_max) => set({ reps: Math.max(1, Math.round(reps)), reps_max: reps_max && Math.round(reps_max) })}
          />
          <Amount block={block} units={EXERCISE_UNITS} onChange={set} label="De" />
          <Rest block={block} units={["s", "min"]} modes={["", "lap"]} onChange={set} />
          <NumberField label="Poids (kg)" hint="sans" min={0} max={500} step={0.5} value={block.weight ?? 0} onChange={(weight) => set({ weight: weight || null })} />
        </div>
        <div className="row">{note("Précision", "de chaque côté…")}</div>
      </>
    );
  }

  return (
    <>
      <div className="row">
        <label className="field">
          Étape
          <select className="input" value={block.step} onChange={(e) => set({ step: e.target.value as Block["step"] })}>
            {STEP_TYPES.map((step) => (
              <option key={step} value={step}>
                {STEP_LABELS[step]}
              </option>
            ))}
          </select>
        </label>
        {block.kind === "repeat" && (
          <RangeField
            label="Répétitions"
            low={block.reps}
            high={block.reps_max}
            max={60}
            onChange={(reps, reps_max) => set({ reps: Math.max(1, Math.round(reps)), reps_max: reps_max && Math.round(reps_max) })}
          />
        )}
        <Amount block={block} units={EFFORT_UNITS} onChange={set} label={block.kind === "repeat" ? "De" : "Durée ou distance"} />
        <label className="field block-zone">
          Intensité
          <select className="input" value={block.zone} onChange={(e) => set({ zone: e.target.value })}>
            {!zones[own].some((zone) => zone.key === block.zone) && <option value={block.zone}>À choisir</option>}
            {zones[own].map((zone) => (
              <option key={zone.key} value={zone.key}>
                {zoneText(zone)}
              </option>
            ))}
          </select>
        </label>
        {block.kind === "repeat" && <Rest block={block} units={REST_UNITS} modes={["", "sendoff", "lap"]} onChange={set} />}
      </div>
      <details className="block-more" open={hasWatchChoice(block) || undefined}>
        <summary className="small">Montre : fin, cible{own === "swim" ? ", nage, matériel" : ""}</summary>
        <WatchFields block={block} sport={own} onChange={set} />
      </details>
      <details className="block-more" open={block.sets > 1 || block.sport !== "" || undefined}>
        <summary className="small">Précision{block.kind === "repeat" ? ", séries" : ""}, autre sport</summary>
        <div className="row">
          {block.kind === "repeat" && (
            <>
              <NumberField label="Séries" min={1} max={20} value={block.sets} onChange={(sets) => set({ sets: Math.max(1, Math.round(sets)) })} />
              {block.sets > 1 && (
                <NumberField label="Entre les séries (min)" min={0} max={60} step={0.5} value={block.set_rest} onChange={(set_rest) => set({ set_rest })} />
              )}
            </>
          )}
          {note("Précision", "sur piste, cadence 60…")}
          <label className="field">
            Sport du bloc
            <select
              className="input"
              value={block.sport}
              onChange={(e) => {
                const next = e.target.value as CoreSport | "";
                // Les intensités et les réglages de montre dépendent du sport : on repart d'« Auto ».
                const list = zones[next || sport];
                set({
                  sport: next,
                  zone: list.some((z) => z.key === block.zone) ? block.zone : (list[0]?.key ?? ""),
                  target: "",
                  cadence: null,
                  cadence_max: null,
                  stroke: "",
                  equipment: "",
                });
              }}
            >
              <option value="">Celui de la séance</option>
              {CORE_SPORTS.filter((other) => other !== sport).map((other) => (
                <option key={other} value={other}>
                  {SPORTS[other].label} (enchaînement)
                </option>
              ))}
            </select>
          </label>
        </div>
      </details>
    </>
  );
}

/** Réglages Garmin d'un effort : fin au bouton, cible, cadence à vélo, nage et matériel. */
function WatchFields({ block, sport, onChange }: { block: Block; sport: BankSport; onChange: (patch: Partial<Block>) => void }) {
  return (
    <>
      <div className="row">
        <label className="field">
          Cible
          <select className="input" value={block.target} onChange={(e) => onChange({ target: e.target.value as StepTarget })}>
            {TARGETS[sport].map(({ target, label }) => (
              <option key={target} value={target}>
                {label}
              </option>
            ))}
          </select>
        </label>
        {sport === "bike" && (
          <RangeField
            label="Cadence (tr/min)"
            low={block.cadence ?? 0}
            high={block.cadence_max}
            max={200}
            placeholder="auto"
            onChange={(low, high) => onChange({ cadence: low ? Math.round(low) : null, cadence_max: high && Math.round(high) })}
          />
        )}
        {sport === "swim" && (
          <>
            <label className="field">
              Nage
              <select className="input" value={block.stroke} onChange={(e) => onChange({ stroke: e.target.value as Block["stroke"] })}>
                {Object.entries(STROKES).map(([stroke, label]) => (
                  <option key={stroke} value={stroke}>
                    {label}
                  </option>
                ))}
              </select>
            </label>
            <label className="field">
              Matériel
              <select className="input" value={block.equipment} onChange={(e) => onChange({ equipment: e.target.value as Block["equipment"] })}>
                {Object.entries(EQUIPMENT).map(([equipment, label]) => (
                  <option key={equipment} value={equipment}>
                    {label}
                  </option>
                ))}
              </select>
            </label>
          </>
        )}
      </div>
      <label className="check">
        <input type="checkbox" checked={block.lap} onChange={(e) => onChange({ lap: e.target.checked })} />
        Fin à l'appui du bouton tour (la durée ou la distance reste l'estimation du plan)
      </label>
    </>
  );
}

/** Mot comparable : sans majuscules ni accents (« Écarté » trouve « ecarte »). */
const simple = (text: string) =>
  text
    .toLowerCase()
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "");

/**
 * Exercice du catalogue Garmin (1 868, en français). Vide : l'app le déduit du nom, et l'aperçu
 * « Sur la montre » dit lequel elle a trouvé. Le catalogue n'est chargé qu'à l'ouverture du champ.
 */
function ExercisePicker({ value, onChange }: { value: string; onChange: (exercise: string) => void }) {
  const [open, setOpen] = useState(false);
  const [text, setText] = useState("");
  const catalog = useGarminExercises(open || value !== "");
  const label = useMemo(() => {
    const found = catalog.data?.exercises.find(([category, exercise]) => `${category}/${exercise}` === value);
    return found ? found[2] : value;
  }, [catalog.data, value]);
  const matches = useMemo(() => {
    const words = simple(text).split(/\s+/).filter(Boolean);
    if (!catalog.data || words.length === 0) return [];
    const { categories, exercises } = catalog.data;
    return exercises
      .filter(([category, , name]) => words.every((word) => simple(`${name} ${categories[category] ?? ""}`).includes(word)))
      .slice(0, 8)
      .map(([category, exercise, name]) => ({ key: `${category}/${exercise}`, name, category: categories[category] ?? category }));
  }, [catalog.data, text]);

  return (
    <div className="exercise-picker">
      <p className="small">
        Exercice Garmin : <strong>{value ? label : "d'après le nom"}</strong>{" "}
        {value && (
          <button type="button" className="link" onClick={() => onChange("")}>
            revenir au nom
          </button>
        )}{" "}
        <button type="button" className="link" aria-expanded={open} onClick={() => setOpen(!open)}>
          {open ? "fermer" : "choisir"}
        </button>
      </p>
      {open && (
        <>
          <label className="field">
            Chercher dans le catalogue Garmin
            <input className="input" placeholder="squat, fente, gainage…" value={text} onChange={(e) => setText(e.target.value)} />
          </label>
          {catalog.isPending && <p className="muted small">Chargement du catalogue…</p>}
          <ul className="plain exercise-matches">
            {matches.map((match) => (
              <li key={match.key}>
                <button
                  type="button"
                  className="btn btn-small"
                  onClick={() => {
                    onChange(match.key);
                    setOpen(false);
                    setText("");
                  }}
                >
                  {match.name} <span className="muted">· {match.category}</span>
                </button>
              </li>
            ))}
          </ul>
          {text && catalog.data && matches.length === 0 && <p className="muted small">Rien trouvé : essaie un autre mot.</p>}
        </>
      )}
    </div>
  );
}

const zoneText = (zone: Zone) => `${zone.label} (${zone.feel})`;

/** Une saisie vidée vaut 0 : le champ reste vide à l'écran et le serveur dit ce qui manque. */
const toNumber = (text: string) => (text === "" ? 0 : Number(text));

interface NumberProps {
  label: string;
  value: number;
  min: number;
  max: number;
  step?: number | "any";
  hint?: string;
  onChange: (value: number) => void;
}

function NumberField({ label, value, min, max, step = 1, hint, onChange }: NumberProps) {
  return (
    <label className="field">
      {label}
      <input
        type="number"
        className="input input-number"
        inputMode="decimal"
        min={min}
        max={max}
        step={step}
        placeholder={hint}
        value={value === 0 ? "" : value}
        onChange={(e) => onChange(toNumber(e.target.value))}
      />
    </label>
  );
}

interface RangeProps {
  label: string;
  low: number;
  high: number | null;
  max: number;
  placeholder?: string;
  onChange: (low: number, high: number | null) => void;
}

/** Deux champs « de … à … » : le second, facultatif, ouvre une fourchette. */
function RangeField({ label, low, high, max, placeholder, onChange }: RangeProps) {
  return (
    <fieldset className="range">
      <legend>{label}</legend>
      <input
        type="number"
        className="input input-number"
        inputMode="decimal"
        aria-label={`${label}, minimum`}
        min={0}
        max={max}
        step="any"
        placeholder={placeholder}
        value={low === 0 ? "" : low}
        onChange={(e) => onChange(toNumber(e.target.value), high)}
      />
      <span className="muted">à</span>
      <input
        type="number"
        className="input input-number"
        inputMode="decimal"
        aria-label={`${label}, maximum (facultatif)`}
        min={0}
        max={max}
        step="any"
        value={high ?? ""}
        onChange={(e) => onChange(low, e.target.value === "" ? null : Number(e.target.value))}
      />
    </fieldset>
  );
}

interface PartProps<U extends string> {
  block: Block;
  units: readonly U[];
  onChange: (patch: Partial<Block>) => void;
}

function Amount({ block, units, label, onChange }: PartProps<BlockUnit> & { label: string }) {
  return (
    <div className="range-unit">
      <RangeField label={label} low={block.value} high={block.value_max} max={100000} onChange={(value, value_max) => onChange({ value, value_max })} />
      <UnitSelect label={`${label}, unité`} units={units} value={block.unit} onChange={(unit) => onChange({ unit })} />
    </div>
  );
}

/**
 * Récupération et sa façon de finir : fixe, départ fixe (le nombre est alors le cycle, nage
 * comprise) ou au bouton (le nombre est l'estimation qui compte dans le plan).
 */
function Rest({ block, units, modes, label = "Récup", onChange }: PartProps<RestUnit> & { modes: readonly RestMode[]; label?: string }) {
  const shown = block.rest_mode === "sendoff" ? "Départ toutes les" : block.rest_mode === "lap" ? `${label} (estimée)` : label;
  return (
    <div className="range-unit">
      <NumberField label={shown} min={0} max={10000} step="any" hint="sans" value={block.rest} onChange={(rest) => onChange({ rest })} />
      <UnitSelect
        label={`${label}, unité`}
        units={block.rest_mode === "sendoff" ? units.filter((unit) => unit !== "m") : units}
        value={block.rest_unit}
        onChange={(rest_unit) => onChange({ rest_unit })}
      />
      {modes.length > 1 && (
        <select
          className="input input-unit"
          aria-label={`${label}, façon de finir`}
          value={block.rest_mode}
          onChange={(e) => {
            const rest_mode = e.target.value as RestMode;
            // Un départ fixe se donne en temps : une récupération en mètres repasse en secondes.
            onChange(rest_mode === "sendoff" && block.rest_unit === "m" ? { rest_mode, rest_unit: "s" } : { rest_mode });
          }}
        >
          {modes.map((mode) => (
            <option key={mode} value={mode}>
              {REST_MODES[mode]}
            </option>
          ))}
        </select>
      )}
    </div>
  );
}

interface UnitProps<U extends BlockUnit> {
  label: string;
  units: readonly U[];
  value: U;
  onChange: (unit: U) => void;
}

/** Générique (`<U extends BlockUnit>`) : le type rendu par `onChange` est celui de la liste reçue. */
function UnitSelect<U extends BlockUnit>({ label, units, value, onChange }: UnitProps<U>) {
  return (
    <select className="input input-unit" aria-label={label} value={value} onChange={(e) => onChange(e.target.value as U)}>
      {units.map((unit) => (
        <option key={unit} value={unit}>
          {UNIT_LABELS[unit]}
        </option>
      ))}
    </select>
  );
}
