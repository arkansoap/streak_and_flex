/**
 * Fiche d'un dossard, à créer (`/dossards/nouveau`) ou à modifier (`/dossards/12`). Le poids et les
 * alertes sont calculés par le serveur pendant la saisie ; rien n'est écrit avant « Enregistrer ».
 */

import type { FormEvent } from "react";
import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";

import type { RaceDiscipline, RaceForm, RaceInput, RaceShown, RaceWeight } from "../api/types";
import { RaceAlerts, RaceCost, WeightBadge } from "../components/RaceWeight";
import { useRacePreview, useRaces, useSaveRace } from "../hooks/useTraining";
import { DISCIPLINES, EMPTY_RACE, STATUSES, WEIGHTS, WEIGHT_ORDER, isHeavy, isReady, toRaceInput, withForm } from "../lib/races";
import { errorMessage } from "../lib/status";

const LIST = "/entrainement/dossards";

export function RaceFormPage() {
  const { id } = useParams();
  const races = useRaces();

  if (races.isPending) return <p className="muted">Chargement…</p>;
  if (races.isError) return <p className="error">{errorMessage(races.error)}</p>;

  const current = races.data.races.find((race) => String(race.id) === id);
  if (id && !current) {
    return (
      <div className="empty">
        <h2>Dossard introuvable</h2>
        <Link to={LIST} className="btn">
          Retour aux dossards
        </Link>
      </div>
    );
  }
  return <Form key={id ?? "new"} id={current?.id ?? null} initial={current ? toRaceInput(current) : EMPTY_RACE} forms={races.data.forms} />;
}

interface FormProps {
  /** `null` : création. */
  id: number | null;
  initial: RaceInput;
  forms: RaceForm[];
}

function Form({ id, initial, forms }: FormProps) {
  const navigate = useNavigate();
  const [input, setInput] = useState(initial);
  const save = useSaveRace(id);
  const preview = useRacePreview(input, id);
  const set = (patch: Partial<RaceInput>) => setInput((prev) => ({ ...prev, ...patch }));

  const choices = forms.filter((form) => form.discipline === input.discipline);
  const pick = (form: RaceForm | undefined) => form && setInput((prev) => withForm(prev, form));
  // `data` garde le dernier aperçu pendant que le suivant arrive : on ne le montre que s'il a un sens.
  const shown = isReady(input) ? preview.data : undefined;

  const conflict = input.status === "main" ? shown?.conflict : "";

  function submit(event: FormEvent) {
    event.preventDefault();
    save.mutate(input, { onSuccess: () => navigate(LIST) });
  }

  return (
    <div className="section training-week">
      <header className="page-head">
        <h1>{id ? "Modifier le dossard" : "Nouveau dossard"}</h1>
      </header>
      <form className="form" onSubmit={submit}>
        <fieldset>
          <legend>La course</legend>
          <div className="row">
            <label className="field grow">
              Nom (facultatif)
              <input className="input" maxLength={80} value={input.name} onChange={(e) => set({ name: e.target.value })} />
            </label>
            <label className="field">
              Date
              <input type="date" className="input" required value={input.date} onChange={(e) => set({ date: e.target.value })} />
            </label>
          </div>
          <div className="row">
            <label className="field">
              Discipline
              <select
                className="input"
                value={input.discipline}
                onChange={(e) => pick(forms.find((form) => form.discipline === (e.target.value as RaceDiscipline)))}
              >
                {DISCIPLINES.map(({ value, label }) => (
                  <option key={value} value={value}>
                    {label}
                  </option>
                ))}
              </select>
            </label>
            {choices.length > 1 && (
              <label className="field">
                Format
                <select className="input" value={input.form} onChange={(e) => pick(choices.find((form) => form.form === e.target.value))}>
                  {choices.map(({ form, label }) => (
                    <option key={form} value={form}>
                      {label}
                    </option>
                  ))}
                </select>
              </label>
            )}
          </div>
          <Distances input={input} onChange={set} />
          <label className="field">
            Temps visé (facultatif)
            <input
              className="input"
              maxLength={12}
              value={input.goal}
              placeholder={input.discipline === "road" ? "38:00 ou 2h59" : "12h30"}
              onChange={(e) => set({ goal: e.target.value })}
            />
          </label>
        </fieldset>

        <fieldset>
          <legend>Sa place dans la saison</legend>
          <div className="kinds" role="radiogroup" aria-label="Place dans la saison">
            {STATUSES.map(({ value, label, hint }) => (
              <label key={value} className={`kind ${input.status === value ? "selected" : ""}`}>
                <input type="radio" name="status" checked={input.status === value} onChange={() => set({ status: value })} />
                <span className="kind-label">{label}</span>
                <span className="kind-hint">{hint}</span>
              </label>
            ))}
          </div>
          {conflict && (
            <div className="notice notice-warning small race-conflict">
              <span>{conflict}</span>
              <button type="button" className="btn" onClick={() => set({ status: "side" })}>
                Le mettre en secondaire
              </button>
            </div>
          )}
        </fieldset>

        <fieldset>
          <legend>Son poids</legend>
          {shown ? <Weight input={input} shown={shown} onChange={set} /> : <p className="muted small">Remplis la date et la distance : le poids s'en déduit.</p>}
          {isReady(input) && preview.isError && <p className="error">{errorMessage(preview.error)}</p>}
        </fieldset>

        <label className="field">
          Notes
          <textarea className="input" rows={3} maxLength={1000} value={input.note} onChange={(e) => set({ note: e.target.value })} />
        </label>

        {save.isError && <p className="error">{errorMessage(save.error)}</p>}
        <div className="actions">
          <button type="submit" className="btn btn-primary" disabled={save.isPending || Boolean(conflict)}>
            Enregistrer
          </button>
          <Link to={LIST} className="btn">
            Annuler
          </Link>
        </div>
      </form>
    </div>
  );
}

interface PartProps {
  input: RaceInput;
  onChange: (patch: Partial<RaceInput>) => void;
}

/** Les distances qui comptent pour la discipline choisie. */
function Distances({ input, onChange }: PartProps) {
  if (input.discipline === "tri") {
    return (
      <div className="row">
        <NumberField label="Natation (m)" value={input.swim_m} step={1} required onChange={(swim_m) => onChange({ swim_m })} />
        <NumberField label="Vélo (km)" value={input.bike_km} required onChange={(bike_km) => onChange({ bike_km })} />
        <NumberField label="Course (km)" value={input.run_km} required onChange={(run_km) => onChange({ run_km })} />
        <NumberField label="D+ vélo (m), facultatif" value={input.elevation} step={1} min={0} onChange={(elevation) => onChange({ elevation })} />
      </div>
    );
  }
  if (input.discipline === "swimrun") {
    const climbing = input.status !== "maybe";
    return (
      <div className="row">
        <NumberField label="Natation totale (m)" value={input.swim_m} step={1} required onChange={(swim_m) => onChange({ swim_m })} />
        <NumberField label="Course totale (km)" value={input.run_km} required onChange={(run_km) => onChange({ run_km })} />
        <NumberField label={climbing ? "D+ (m)" : "D+ (m), facultatif"} value={input.elevation} step={1} min={0} required={climbing} onChange={(elevation) => onChange({ elevation })} />
        <NumberField label="Sections, facultatif" value={input.sections} step={1} min={1} onChange={(sections) => onChange({ sections })} />
      </div>
    );
  }
  const trail = input.discipline === "trail";
  const free = trail || input.form === "other";
  return (
    <div className="row">
      {free && <NumberField label="Distance (km)" value={input.distance_km} required onChange={(distance_km) => onChange({ distance_km })} />}
      <NumberField
        label={trail && input.status !== "maybe" ? "D+ (m)" : "D+ (m), facultatif"}
        value={input.elevation}
        step={1}
        min={0}
        required={trail && input.status !== "maybe"}
        onChange={(elevation) => onChange({ elevation })}
      />
    </div>
  );
}

function Weight({ input, shown, onChange }: PartProps & { shown: RaceShown & { same_day: string } }) {
  return (
    <>
      <p>
        <strong>{shown.shape}</strong> <WeightBadge race={shown} />
      </p>
      <RaceCost race={shown} />
      {shown.same_day && <p className="notice notice-warning small">{shown.same_day}</p>}
      <RaceAlerts alerts={shown.alerts} />
      <div className="row">
        <label className="field">
          Poids
          <select className="input" value={input.weight} onChange={(e) => onChange({ weight: e.target.value as RaceWeight | "" })}>
            <option value="">Déduit : {WEIGHTS[shown.weight_auto].label.toLowerCase()}</option>
            {WEIGHT_ORDER.map((weight) => (
              <option key={weight} value={weight}>
                {WEIGHTS[weight].label}
              </option>
            ))}
          </select>
        </label>
        {isHeavy(shown.weight_used) && (
          <NumberField
            label="Week-ends chocs : heures au plus"
            value={input.weekend_minutes === null ? null : input.weekend_minutes / 60}
            step={0.5}
            min={1}
            max={30}
            onChange={(hours) => onChange({ weekend_minutes: hours === null ? null : Math.round(hours * 60) })}
          />
        )}
      </div>
      {isHeavy(shown.weight_used) && <p className="muted small">Un week-end choc enchaîne deux jours longs. Vide : le plan n'en pose aucun.</p>}
    </>
  );
}

interface NumberFieldProps {
  label: string;
  value: number | null;
  onChange: (value: number | null) => void;
  /** Par défaut, tout nombre décimal est accepté. */
  step?: number;
  min?: number;
  max?: number;
  required?: boolean;
}

/** Un champ vide vaut `null`, jamais 0 : un D+ inconnu n'est pas un D+ nul. */
function NumberField({ label, value, onChange, step, min, max, required }: NumberFieldProps) {
  return (
    <label className="field">
      {label}
      <input
        type="number"
        className="input race-number"
        inputMode="decimal"
        value={value ?? ""}
        step={step ?? "any"}
        min={min ?? (step === 1 ? 1 : 0.1)}
        max={max}
        required={required}
        onChange={(e) => onChange(e.target.value === "" ? null : e.target.valueAsNumber)}
      />
    </label>
  );
}
