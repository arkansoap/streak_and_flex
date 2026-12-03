/**
 * Les réglages d'un plan : disponibilités, niveau, envies. Servent à l'assistant de création et à la
 * page Réglages, qui change ceux d'un plan en cours.
 */

import type { BriefDay, CoreSport, FixedSlot, PlanSettings, SlotKind } from "../api/types";
import { shortTime } from "../lib/dates";
import { CORE_SPORTS, DAY_NAMES, SPORTS, durationText } from "../lib/training";
import { HelpLink } from "./HelpLink";

interface StepProps {
  settings: PlanSettings;
  /** Modifie une partie des réglages : `patch({ trail: true })`. */
  patch: (changes: Partial<PlanSettings>) => void;
}

/* --- Semaine --- */

export function WeekStep({ settings, patch }: StepProps) {
  const setDay = (index: number, changes: Partial<BriefDay>) =>
    patch({ days: settings.days.map((day, i) => (i === index ? { ...day, ...changes } : day)) });

  return (
    <fieldset>
      <legend>Ma semaine</legend>
      <label className="field">
        Jour de récupération
        <select className="input" value={settings.rest_day} onChange={(e) => patch({ rest_day: Number(e.target.value) })}>
          {DAY_NAMES.map((name, index) => (
            <option key={name} value={index}>
              {name}
            </option>
          ))}
        </select>
      </label>
      <p className="muted small">
        Ce jour-là, 15 à 30 min seulement : étirements, renfo doux, mini footing ou natation souple. Les autres jours, donne le temps dont tu disposes : l'app choisit le
        nombre de séances, de 3 à 15 par semaine selon ton volume. 0 min : jour fermé.
      </p>
      <p className="muted small">
        Un créneau fixe remplace la séance de son type : « Selon la durée », une course à pied d'1 h 30 ou plus et un vélo de 2 h ou plus sont des sorties longues. Son temps
        est pris sur celui de son sport, compté dans « Mon niveau ».{" "}
        <HelpLink section="slots" label="créneaux fixes" newTab />
      </p>
      <div className="builder-days">
        {settings.days.map((day, index) => (
          <DayFields key={index} name={DAY_NAMES[index]} day={day} rest={index === settings.rest_day} onChange={(changes) => setDay(index, changes)} />
        ))}
      </div>
    </fieldset>
  );
}

function DayFields({ name, day, rest, onChange }: { name: string; day: BriefDay; rest: boolean; onChange: (changes: Partial<BriefDay>) => void }) {
  const setSlot = (index: number, changes: Partial<FixedSlot>) =>
    onChange({ fixed: day.fixed.map((slot, i) => (i === index ? { ...slot, ...changes } : slot)) });
  const addSlot = () => onChange({ fixed: [...day.fixed, { sport: "swim", label: "", minutes: 60, time: null, hard: false, kind: "", content: "club" }] });

  return (
    <div className="builder-day" role="group" aria-label={name}>
      <div className="builder-day-head">
        <strong>{name}</strong>
        {(day.busy ?? []).map((label) => (
          <span key={label} className="badge badge-neutral">
            déjà prévu : {label}
          </span>
        ))}
      </div>
      {rest ? (
        <p className="muted small">Récupération.</p>
      ) : (
        <>
          <div className="row">
            <label className="field">
              Temps disponible (min)
              <input type="number" className="input" min={0} max={1440} step={5} value={day.minutes} onChange={(e) => onChange({ minutes: Number(e.target.value) })} />
            </label>
            <label className="field">
              Séances
              <select className="input" value={day.limit ?? ""} disabled={day.minutes === 0} onChange={(e) => onChange({ limit: e.target.value === "" ? null : Number(e.target.value) })}>
                <option value="">Sans limite</option>
                <option value={1}>1 au plus</option>
                <option value={2}>2 au plus</option>
                <option value={3}>3 au plus</option>
              </select>
            </label>
            {day.fixed.length < 3 && day.minutes > 0 && (
              <button type="button" className="btn" onClick={addSlot}>
                + Créneau fixe
              </button>
            )}
          </div>
          {day.fixed.map((slot, index) => (
            <div className="row builder-slot" key={index}>
              <label className="field">
                Sport
                <select className="input" value={slot.sport} onChange={(e) => setSlot(index, { sport: e.target.value as FixedSlot["sport"] })}>
                  {([...CORE_SPORTS, "strength"] as const).map((sport) => (
                    <option key={sport} value={sport}>
                      {SPORTS[sport].label}
                    </option>
                  ))}
                </select>
              </label>
              <label className="field grow">
                Nom
                <input className="input" maxLength={80} value={slot.label} onChange={(e) => setSlot(index, { label: e.target.value })} placeholder="Club natation" />
              </label>
              <label className="field">
                Heure
                <input type="time" className="input" value={slot.time ? shortTime(slot.time) : ""} onChange={(e) => setSlot(index, { time: e.target.value ? `${e.target.value}:00` : null })} />
              </label>
              <label className="field">
                Durée (min)
                <input type="number" className="input" required min={10} max={600} step={5} value={slot.minutes} onChange={(e) => setSlot(index, { minutes: Number(e.target.value) })} />
              </label>
              {(slot.sport === "run" || slot.sport === "bike") && (
                <label className="field">
                  Type
                  {/* Une ancienne case « dure » cochée se lit comme « Qualité ». */}
                  <select
                    className="input"
                    value={slot.kind || (slot.hard ? "quality" : "")}
                    onChange={(e) => {
                      const kind = e.target.value as SlotKind;
                      setSlot(index, { kind, hard: kind === "quality" });
                    }}
                  >
                    <option value="">Selon la durée</option>
                    <option value="easy">Facile</option>
                    <option value="quality">Qualité</option>
                    <option value="long">Sortie longue</option>
                  </select>
                </label>
              )}
              {slot.sport !== "strength" && (
                <label className="field">
                  Contenu
                  <select className="input" value={slot.content} onChange={(e) => setSlot(index, { content: e.target.value as FixedSlot["content"] })}>
                    <option value="club">Le club décide</option>
                    <option value="bank">Séance de la banque</option>
                  </select>
                </label>
              )}
              <button type="button" className="btn" onClick={() => onChange({ fixed: day.fixed.filter((_, i) => i !== index) })}>
                Retirer
              </button>
            </div>
          ))}
        </>
      )}
    </div>
  );
}

/* --- Niveau --- */

export function LevelStep({ settings, patch }: StepProps) {
  const total = CORE_SPORTS.reduce((sum, sport) => sum + settings.minutes[sport], 0);
  return (
    <fieldset>
      <legend>Mon niveau</legend>
      <p className="muted small">Ton volume hebdomadaire actuel, en minutes : le plan part de là et monte de 10 % par semaine au plus. Reste honnête, c'est ce qui protège des blessures.</p>
      <div className="row">
        {CORE_SPORTS.map((sport: CoreSport) => (
          <label className="field" key={sport}>
            {SPORTS[sport].emoji} {SPORTS[sport].label} (min/sem.)
            <input
              type="number"
              className="input"
              min={0}
              max={3000}
              step={10}
              value={settings.minutes[sport]}
              onChange={(e) => patch({ minutes: { ...settings.minutes, [sport]: Number(e.target.value) } })}
            />
          </label>
        ))}
      </div>
      <p className="muted small">Total : {durationText(total)} par semaine.</p>
      <label className="field">
        Chrono récent sur 10 km (facultatif)
        <input className="input" maxLength={12} value={settings.ref_10k} onChange={(e) => patch({ ref_10k: e.target.value })} placeholder="38:00" />
      </label>
      <p className="muted small">Il donne les allures de toutes les séances. Sans lui, elles parlent en effort.</p>
    </fieldset>
  );
}

/* --- Envies --- */

export function WishStep({ settings, patch }: StepProps) {
  return (
    <fieldset>
        <legend>Mes envies</legend>
        <div className="row">
          <label className="field">
            Insister sur
            <select className="input" value={settings.emphasis} onChange={(e) => patch({ emphasis: e.target.value as CoreSport | "" })}>
              <option value="">Rien en particulier</option>
              {CORE_SPORTS.map((sport) => (
                <option key={sport} value={sport}>
                  {SPORTS[sport].label}
                </option>
              ))}
            </select>
          </label>
          <label className="field">
            Courses à pied, semaine de base
            <select className="input" value={settings.runs} onChange={(e) => patch({ runs: Number(e.target.value) })}>
              {[3, 4, 5, 6].map((count) => (
                <option key={count} value={count}>
                  {count} au moins
                </option>
              ))}
            </select>
          </label>
          <label className="field">
            Renfo par semaine
            <select className="input" value={settings.strength} onChange={(e) => patch({ strength: Number(e.target.value) })}>
              <option value={0}>Aucun</option>
              <option value={1}>1 séance</option>
              <option value={2}>2 séances</option>
            </select>
          </label>
        </div>
        <label className="check">
          <input type="checkbox" checked={settings.trail} onChange={(e) => patch({ trail: e.target.checked })} />
          Sorties longues en trail, une semaine sur deux
        </label>
        <p className="muted small">Ces envies passent après l'essentiel. L'aperçu dit ce qui n'a pas tenu dans tes journées.</p>
      </fieldset>
  );
}
