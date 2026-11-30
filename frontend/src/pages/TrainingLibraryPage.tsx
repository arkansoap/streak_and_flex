/**
 * Banque de séances : toutes les séances, d'origine et personnelles, par sport et par type.
 *
 * Les filtres vivent dans l'adresse (`?sport=swim&filtre=favoris`) : on les retrouve en revenant
 * d'une modification, et le bouton Retour les respecte.
 */

import { useState } from "react";
import { Link, useLocation, useSearchParams } from "react-router-dom";

import type { BankSport, Benchmarks, SessionTemplate, TemplateUsage, TrainingLibrary } from "../api/types";
import { TemplateFacts, TemplateLines } from "../components/TemplateEditor";
import { useDeleteTemplate, useFlagTemplate, useLibrary, useSaveBenchmarks } from "../hooks/useTraining";
import { BANK_SPORTS, USAGES, durationRange, isBankRole, sportOf } from "../lib/blocks";
import { errorMessage } from "../lib/status";
import { PHASES, RACE_KINDS, ROLES, SPORTS } from "../lib/training";

/** Les filtres : un libellé et le test qui garde une séance. */
const FILTERS = [
  { value: "toutes", label: "Toutes", test: () => true },
  { value: "plans", label: "Proposées dans les plans", test: (t: SessionTemplate) => t.usage === "auto" },
  { value: "favoris", label: "Favorites", test: (t: SessionTemplate) => t.favorite },
  { value: "miennes", label: "Les miennes et modifiées", test: (t: SessionTemplate) => !t.origin || t.edited },
  { value: "main", label: "À choisir à la main", test: (t: SessionTemplate) => t.usage === "manual" },
  { value: "off", label: "Désactivées", test: (t: SessionTemplate) => t.usage === "off" },
] as const;

/** Minuscules et sans accents : « velocite » trouve « Vélocité ». */
const plain = (text: string) => text.normalize("NFD").replace(/\p{Diacritic}/gu, "").toLowerCase();

export function TrainingLibraryPage() {
  const library = useLibrary();
  const [params, setParams] = useSearchParams();
  const { pathname, search } = useLocation();

  if (library.isPending) return <p className="muted">Chargement…</p>;
  if (library.isError) return <p className="error">{errorMessage(library.error)}</p>;

  const { templates, gaps, gear, benchmarks } = library.data;
  const sport = BANK_SPORTS.find((s) => s === params.get("sport")) ?? null;
  const filter = FILTERS.find((f) => f.value === params.get("filtre")) ?? FILTERS[0];
  const words = plain(params.get("texte") ?? "").split(/\s+/).filter(Boolean);
  const found = templates.filter((t) => {
    if (sport && t.sport !== sport) return false;
    if (!filter.test(t)) return false;
    const haystack = plain([t.title, ...t.lines].join(" "));
    return words.every((word) => haystack.includes(word));
  });
  const setParam = (name: string, value: string) =>
    setParams(
      (prev) => {
        // `URLSearchParams` se modifie sur place : on en rend une copie pour que le routeur voie le changement.
        const next = new URLSearchParams(prev);
        if (value) next.set(name, value);
        else next.delete(name);
        return next;
      },
      { replace: true },
    );
  const back = `${pathname}${search}`;

  return (
    <div className="section training-week">
      <div className="actions">
        <Link to="/entrainement/banque/nouvelle" state={{ back }} className="btn btn-primary">
          + Créer une séance
        </Link>
        <Link to="/entrainement/banque/importer" state={{ back }} className="btn">
          Importer du texte
        </Link>
      </div>

      <BenchmarksPanel benchmarks={benchmarks} />

      {gaps.map((gap) => (
        <p key={gap} className="notice notice-warning small">
          {gap}
        </p>
      ))}

      <div className="section bank-filters">
        <div className="sport-filter" role="group" aria-label="Sport">
          <SportButton sport={null} current={sport} count={templates.length} onPick={() => setParam("sport", "")} />
          {BANK_SPORTS.map((value) => (
            <SportButton key={value} sport={value} current={sport} count={templates.filter((t) => t.sport === value).length} onPick={() => setParam("sport", value)} />
          ))}
        </div>
        <div className="row">
          <label className="field grow">
            Chercher
            <input type="search" className="input" placeholder="seuil, 400 m, pull…" value={params.get("texte") ?? ""} onChange={(e) => setParam("texte", e.target.value)} />
          </label>
          <label className="field">
            Afficher
            <select className="input" value={filter.value} onChange={(e) => setParam("filtre", e.target.value === "toutes" ? "" : e.target.value)}>
              {FILTERS.map(({ value, label }) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
            </select>
          </label>
        </div>
      </div>

      {found.length === 0 && <p className="muted">Aucune séance avec ces filtres.</p>}
      {ROLES.filter(({ role }) => isBankRole(role)).map(({ role, label }) => {
        const group = found.filter((t) => t.role === role);
        if (group.length === 0) return null;
        return (
          <section key={role} className="section">
            <h2 className="bank-role">
              <span aria-hidden="true">{SPORTS[sportOf(role)].emoji}</span> {label} <span className="muted small">{group.length}</span>
            </h2>
            <ul className="plain sessions">
              {group.map((template) => (
                <TemplateCard key={template.key} template={template} gear={gear} back={back} />
              ))}
            </ul>
          </section>
        );
      })}
    </div>
  );
}

interface SportButtonProps {
  sport: BankSport | null;
  current: BankSport | null;
  count: number;
  onPick: () => void;
}

function SportButton({ sport, current, count, onPick }: SportButtonProps) {
  return (
    <button type="button" className={`btn ${sport === current ? "btn-active" : ""}`} aria-pressed={sport === current} onClick={onPick}>
      {sport ? `${SPORTS[sport].emoji} ${SPORTS[sport].label}` : "Tous"} <span className="small">{count}</span>
    </button>
  );
}

function TemplateCard({ template, gear, back }: { template: SessionTemplate; gear: TrainingLibrary["gear"]; back: string }) {
  const [open, setOpen] = useState(false);
  const flag = useFlagTemplate(template.key);
  const { favorite, usage } = template;

  return (
    <li className={`session session-${template.sport} ${usage === "off" ? "treated" : ""}`}>
      <div className="template-line">
        <button type="button" className="session-line" aria-expanded={open} onClick={() => setOpen(!open)}>
          <span className="session-title">{template.title}</span>
          <span className="session-meta small muted">
            <span>{durationRange(template)}</span>
            {template.is_hard && <span className="badge badge-neutral">dure</span>}
            {!template.origin && <span className="badge badge-good">perso</span>}
            {template.edited && <span className="badge badge-good">modifiée</span>}
            {usage === "manual" && <span className="badge badge-neutral">à la main</span>}
            {usage === "off" && <span className="badge badge-warning">désactivée</span>}
          </span>
        </button>
        <button
          type="button"
          className={`btn btn-icon star ${favorite ? "on" : ""}`}
          aria-pressed={favorite}
          aria-label={`Favorite : ${template.title}`}
          disabled={flag.isPending}
          onClick={() => flag.mutate({ favorite: !favorite })}
        >
          {favorite ? "★" : "☆"}
        </button>
      </div>
      {flag.isError && <p className="error">{errorMessage(flag.error)}</p>}
      {open && <TemplateBody template={template} gear={gear} back={back} pending={flag.isPending} onUsage={(next) => flag.mutate({ usage: next })} />}
    </li>
  );
}

interface BodyProps {
  template: SessionTemplate;
  gear: TrainingLibrary["gear"];
  back: string;
  pending: boolean;
  onUsage: (usage: TemplateUsage) => void;
}

function TemplateBody({ template, gear, back, pending, onUsage }: BodyProps) {
  const remove = useDeleteTemplate();
  const [confirming, setConfirming] = useState(false);
  const tags = [
    template.phases.map((phase) => PHASES[phase]).join(", "),
    RACE_KINDS.filter(({ kind }) => template.races.includes(kind))
      .map(({ label }) => label)
      .join(", "),
    template.gear.map((key) => gear[key] ?? key).join(", "),
  ].filter(Boolean);
  const label = template.origin ? "Rétablir l'originale" : "Supprimer";

  return (
    <div className="session-body">
      <TemplateLines lines={template.lines} />
      <TemplateFacts template={template} />
      {tags.length > 0 && <p className="small muted facts">{tags.map((tag) => <span key={tag}>{tag}</span>)}</p>}
      <div className="row">
        <label className="field">
          Usage
          <select className="input" value={template.usage} disabled={pending} onChange={(e) => onUsage(e.target.value as TemplateUsage)}>
            {USAGES.map(({ usage, label: text }) => (
              <option key={usage} value={usage}>
                {text}
              </option>
            ))}
          </select>
        </label>
        <div className="actions">
          <Link to={`/entrainement/banque/${template.key}`} state={{ back }} className="btn">
            Modifier
          </Link>
          <Link to={`/entrainement/banque/nouvelle?depuis=${template.key}`} state={{ back }} className="btn">
            Dupliquer
          </Link>
          {(!template.origin || template.edited) &&
            (confirming ? (
              <button type="button" className="btn btn-danger" disabled={remove.isPending} onClick={() => remove.mutate(template.key, { onSuccess: () => setConfirming(false) })}>
                Confirmer : {label.toLowerCase()}
              </button>
            ) : (
              <button type="button" className="btn btn-danger" onClick={() => setConfirming(true)}>
                {label}
              </button>
            ))}
        </div>
      </div>
      {remove.isError && <p className="error">{errorMessage(remove.error)}</p>}
    </div>
  );
}

/** Repères d'allure, repliés : sans eux, tout fonctionne et les séances parlent en ressenti. */
function BenchmarksPanel({ benchmarks }: { benchmarks: Benchmarks }) {
  const save = useSaveBenchmarks();
  const [form, setForm] = useState(benchmarks);
  const known = [
    benchmarks.run_10k && `10 km en ${benchmarks.run_10k}`,
    benchmarks.swim_400 && `400 m en ${benchmarks.swim_400}`,
    benchmarks.ftp && `FTP ${benchmarks.ftp} W`,
  ].filter(Boolean);

  return (
    <details className="panel section">
      <summary>
        Mes repères <span className="muted small">{known.length > 0 ? known.join(" · ") : "aucun : les séances parlent en ressenti"}</span>
      </summary>
      <p className="muted small">
        Facultatifs. Chacun ajoute les allures de son sport aux séances. Trois séances « Test » de la banque servent à les trouver : 20 min à
        pied, 400 m en natation, 20 min à vélo.
      </p>
      <form
        className="section"
        onSubmit={(event) => {
          event.preventDefault();
          save.mutate(form);
        }}
      >
        <div className="row">
          <label className="field">
            10 km à pied
            <input className="input" placeholder="38:00" maxLength={12} value={form.run_10k} onChange={(e) => setForm({ ...form, run_10k: e.target.value })} />
          </label>
          <label className="field">
            400 m nage libre
            <input className="input" placeholder="7:30" maxLength={12} value={form.swim_400} onChange={(e) => setForm({ ...form, swim_400: e.target.value })} />
          </label>
          <label className="field">
            FTP à vélo (W)
            <input
              type="number"
              className="input"
              min={50}
              max={600}
              value={form.ftp ?? ""}
              onChange={(e) => setForm({ ...form, ftp: e.target.value ? Number(e.target.value) : null })}
            />
          </label>
          <button type="submit" className="btn" disabled={save.isPending}>
            Enregistrer
          </button>
        </div>
        {save.isError && <p className="error">{errorMessage(save.error)}</p>}
        {save.isSuccess && <p className="small muted">Enregistré. Les plans déjà construits ne changent pas.</p>}
      </form>
    </details>
  );
}
