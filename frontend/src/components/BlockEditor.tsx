/**
 * Éditeur des blocs d'une séance : on les empile, on les déplace, on les duplique.
 *
 * Composant « contrôlé » : il ne garde rien, il reçoit la liste et rend la nouvelle liste
 * (l'équivalent d'un `v-model` sur un tableau). On ne modifie jamais le tableau reçu, on en
 * construit un autre : c'est en voyant une nouvelle référence que React redessine.
 */

import type { BankSport, Block, BlockKind, BlockUnit, CoreSport, RestUnit, TrainingLibrary, Zone } from "../api/types";
import { EFFORT_UNITS, EXERCISE_UNITS, KIND_LABELS, REST_UNITS, UNIT_LABELS, newBlock } from "../lib/blocks";
import { CORE_SPORTS, SPORTS } from "../lib/training";

interface Props {
  blocks: Block[];
  sport: BankSport;
  zones: TrainingLibrary["zones"];
  onChange: (blocks: Block[]) => void;
}

export function BlockEditor({ blocks, sport, zones, onChange }: Props) {
  const kinds: BlockKind[] = sport === "strength" ? ["exercise", "text"] : ["effort", "repeat", "text"];

  function replace(index: number, block: Block) {
    onChange(blocks.map((current, i) => (i === index ? block : current)));
  }
  function move(index: number, shift: -1 | 1) {
    const next = [...blocks];
    [next[index], next[index + shift]] = [next[index + shift], next[index]];
    onChange(next);
  }

  return (
    <div className="blocks">
      <ol className="plain blocks-list">
        {blocks.map((block, index) => (
          // Les blocs n'ont pas d'identifiant et tous leurs champs sont contrôlés : l'indice suffit.
          <li key={index} className="block">
            <div className="block-head">
              <span className="block-kind">
                {index + 1}. {KIND_LABELS[block.kind]}
              </span>
              <span className="block-tools">
                <button type="button" className="btn btn-icon" aria-label={`Monter le bloc ${index + 1}`} disabled={index === 0} onClick={() => move(index, -1)}>
                  ↑
                </button>
                <button
                  type="button"
                  className="btn btn-icon"
                  aria-label={`Descendre le bloc ${index + 1}`}
                  disabled={index === blocks.length - 1}
                  onClick={() => move(index, 1)}
                >
                  ↓
                </button>
                <button
                  type="button"
                  className="btn btn-icon"
                  aria-label={`Dupliquer le bloc ${index + 1}`}
                  onClick={() => onChange([...blocks.slice(0, index + 1), block, ...blocks.slice(index + 1)])}
                >
                  ⧉
                </button>
                <button
                  type="button"
                  className="btn btn-icon btn-danger"
                  aria-label={`Retirer le bloc ${index + 1}`}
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
      <div className="actions" role="group" aria-label="Ajouter un bloc">
        {kinds.map((kind) => (
          <button key={kind} type="button" className="btn" onClick={() => onChange([...blocks, newBlock(kind, sport, zones)])}>
            + {KIND_LABELS[kind]}
          </button>
        ))}
      </div>
    </div>
  );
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
        <div className="row">
          <RangeField
            label="Séries"
            low={block.reps}
            high={block.reps_max}
            max={60}
            onChange={(reps, reps_max) => set({ reps: Math.max(1, Math.round(reps)), reps_max: reps_max && Math.round(reps_max) })}
          />
          <Amount block={block} units={EXERCISE_UNITS} onChange={set} label="De" />
          <Rest block={block} units={["s", "min"]} onChange={set} />
        </div>
        <div className="row">{note("Précision", "de chaque côté…")}</div>
      </>
    );
  }

  return (
    <>
      <div className="row">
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
        {block.kind === "repeat" && <Rest block={block} units={REST_UNITS} onChange={set} />}
      </div>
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
                // Les intensités dépendent du sport : on garde la même si elle existe.
                const list = zones[next || sport];
                set({ sport: next, zone: list.some((z) => z.key === block.zone) ? block.zone : (list[0]?.key ?? "") });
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
  onChange: (low: number, high: number | null) => void;
}

/** Deux champs « de … à … » : le second, facultatif, ouvre une fourchette. */
function RangeField({ label, low, high, max, onChange }: RangeProps) {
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

function Rest({ block, units, onChange }: PartProps<RestUnit>) {
  return (
    <div className="range-unit">
      <NumberField label="Récup" min={0} max={10000} step="any" hint="sans" value={block.rest} onChange={(rest) => onChange({ rest })} />
      <UnitSelect label="Récup, unité" units={units} value={block.rest_unit} onChange={(rest_unit) => onChange({ rest_unit })} />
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
