/**
 * Préparation d'un contrat : création d'un brouillon, ou modification d'un brouillon
 * ou d'un contrat atemporel. Signer se fait ensuite depuis la page du contrat.
 *
 * Même découpage que le formulaire de streak : la page charge les données, puis rend
 * `ContractForm` avec ses valeurs initiales (`useState(initial)` suffit, pas de `useEffect`).
 *
 * `?suite=12` dans l'adresse prépare un prolongement du contrat 12 : le nouveau contrat
 * garde un lien vers lui. `useSearchParams` lit ces paramètres, comme `route.query` en Vue.
 */

import type { FormEvent } from "react";
import { useState } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";

import * as contractsApi from "../api/contracts";
import type { ContractDetail, ContractInput, ContractKind, ContractRef } from "../api/types";
import { useContract, useContractAction } from "../hooks/useContracts";
import { HABIT_MIN_DAYS, KINDS } from "../lib/contracts";
import { addDays, daysBetween, todayIso } from "../lib/dates";
import { errorMessage } from "../lib/status";

const EMPTY: ContractInput = {
  kind: "objective",
  title: "",
  emoji: "",
  why: "",
  means: "",
  objective: "",
  level_base: "",
  level_ambitious: "",
  level_eldorado: "",
  reward: "",
  start_date: todayIso(),
  end_date: null,
  next_review: null,
};

function toInput(contract: ContractDetail): ContractInput {
  const { attempt } = contract;
  return {
    kind: contract.kind,
    title: contract.title,
    emoji: contract.emoji,
    why: contract.why,
    means: contract.means,
    objective: attempt.objective,
    level_base: attempt.level_base,
    level_ambitious: attempt.level_ambitious,
    level_eldorado: attempt.level_eldorado,
    reward: attempt.reward,
    start_date: attempt.start_date,
    end_date: attempt.end_date,
    next_review: contract.next_review,
  };
}

export function ContractFormPage() {
  const params = useParams();
  const [search] = useSearchParams();
  const id = params.id ? Number(params.id) : null;
  const parentId = !id && search.get("suite") ? Number(search.get("suite")) : null;
  const existing = useContract(id);
  const parent = useContract(parentId);

  if (id) {
    if (existing.isPending) return <p className="muted">Chargement…</p>;
    if (existing.isError) return <p className="error">{errorMessage(existing.error)}</p>;
    const contract = existing.data;
    if (!contract.actions.edit_terms) {
      return (
        <div className="empty">
          <h2>Ce contrat est signé</h2>
          <p>Ses termes ne changent plus que par avenant, depuis la page du contrat.</p>
          <Link to={`/contrats/${id}`} className="btn btn-primary">
            Retour au contrat
          </Link>
        </div>
      );
    }
    // Le type ne change plus une fois le contrat signé au moins une fois (relance, atemporel).
    const kindLocked = contract.attempt.number > 1 || contract.attempt.signed_at !== null;
    return <ContractForm key={id} id={id} initial={toInput(contract)} parent={contract.parent} kindLocked={kindLocked} />;
  }

  if (parentId) {
    if (parent.isPending) return <p className="muted">Chargement…</p>;
    if (parent.isError) return <p className="error">{errorMessage(parent.error)}</p>;
    const kind: ContractKind = parent.data.kind === "timeless" ? "objective" : parent.data.kind;
    return <ContractForm id={null} initial={{ ...EMPTY, kind, emoji: parent.data.emoji, parent_id: parentId }} parent={parent.data} kindLocked={false} />;
  }
  return <ContractForm id={null} initial={EMPTY} parent={null} kindLocked={false} />;
}

interface FormProps {
  id: number | null;
  initial: ContractInput;
  parent: ContractRef | null;
  kindLocked: boolean;
}

function ContractForm({ id, initial, parent, kindLocked }: FormProps) {
  const navigate = useNavigate();
  const [form, setForm] = useState<ContractInput>(initial);
  const save = useContractAction((input: ContractInput) => {
    if (!id) return contractsApi.createContract(input);
    // En modification, `parent_id` ne s'envoie pas ; `kind` seulement s'il peut encore changer.
    const { parent_id: _parent, kind, ...rest } = input;
    return contractsApi.updateContract(id, kindLocked ? rest : { kind, ...rest });
  });

  // Même `set` typé que le formulaire de streak : `K` est le nom du champ, et la valeur
  // doit avoir le type de ce champ dans ContractInput.
  function set<K extends keyof ContractInput>(key: K, value: ContractInput[K]) {
    setForm((prev) => ({ ...prev, [key]: value }));
  }

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    const saved = await save.mutateAsync(form);
    navigate(`/contrats/${saved.id}`);
  }

  const timeless = form.kind === "timeless";
  const duration = form.start_date && form.end_date ? daysBetween(form.start_date, form.end_date) : null;
  const kind = KINDS.find((k) => k.kind === form.kind);

  return (
    <form className="form" onSubmit={onSubmit}>
      <h1>{id ? "Modifier le contrat" : parent ? "Prolongement" : "Nouveau contrat"}</h1>
      {parent && (
        <p className="muted">
          Prolongement de <Link to={`/contrats/${parent.id}`} className="link-inline">{parent.emoji} {parent.title}</Link>
        </p>
      )}

      {!kindLocked && (
        <fieldset>
          <legend>Type de contrat</legend>
          <div className="kinds" role="radiogroup" aria-label="Type de contrat">
            {KINDS.map(({ kind: value, label, hint }) => (
              <label key={value} className={`kind ${form.kind === value ? "selected" : ""}`}>
                <input type="radio" name="kind" value={value} checked={form.kind === value} onChange={() => set("kind", value)} />
                <span className="kind-label">{label}</span>
                <span className="kind-hint">{hint}</span>
              </label>
            ))}
          </div>
        </fieldset>
      )}
      {kindLocked && kind && (
        <p className="muted">
          Contrat {kind.label.toLowerCase()} : {kind.hint}
        </p>
      )}

      <div className="row">
        <label className="field grow">
          Titre
          <input className="input" required maxLength={120} value={form.title} onChange={(e) => set("title", e.target.value)} placeholder="Marathon en moins de 3 h, Lire chaque soir…" />
        </label>
        <label className="field">
          Emoji
          <input className="input" maxLength={8} value={form.emoji} onChange={(e) => set("emoji", e.target.value)} placeholder="📜" />
        </label>
      </div>

      <fieldset>
        <legend>Avant de s'engager</legend>
        <label className="field">
          Pourquoi je veux le réaliser
          <textarea className="input" rows={4} value={form.why} onChange={(e) => set("why", e.target.value)} placeholder="Raisons profondes, raisons concrètes. Prendre le temps de la question, sans se mentir." />
        </label>
        <label className="field">
          Mes moyens (facultatif)
          <textarea className="input" rows={2} value={form.means} onChange={(e) => set("means", e.target.value)} placeholder="Ce que j'ai déjà : connaissances, outils, temps disponible." />
        </label>
      </fieldset>

      <fieldset>
        <legend>Les termes</legend>
        <p className="muted small">
          {timeless
            ? "Un atemporel reste modifiable après signature : ses contours peuvent encore bouger."
            : "Une fois le contrat signé, ces termes ne changent plus que par avenant."}
        </p>
        <label className="field">
          {form.kind === "objective" ? "Objectif : le livrable attendu" : timeless ? "Le chantier, en quelques phrases" : "Ce à quoi je m'engage"}
          <textarea className="input" rows={3} value={form.objective} onChange={(e) => set("objective", e.target.value)} />
        </label>
        {form.kind === "objective" && (
          <>
            <label className="field">
              Niveau de base : ce que je suis sûr de pouvoir réaliser avec mes moyens actuels
              <input className="input" value={form.level_base} onChange={(e) => set("level_base", e.target.value)} />
            </label>
            <label className="field">
              Niveau ambitieux (facultatif)
              <input className="input" value={form.level_ambitious} onChange={(e) => set("level_ambitious", e.target.value)} />
            </label>
            <label className="field">
              El Dorado (facultatif)
              <input className="input" value={form.level_eldorado} onChange={(e) => set("level_eldorado", e.target.value)} />
            </label>
          </>
        )}
        <div className="row">
          <label className="field">
            Début
            <input type="date" className="input" value={form.start_date ?? ""} onChange={(e) => set("start_date", e.target.value || null)} />
          </label>
          {timeless ? (
            <label className="field">
              Prochaine revue
              <input type="date" className="input" value={form.next_review ?? ""} onChange={(e) => set("next_review", e.target.value || null)} />
            </label>
          ) : (
            <label className="field">
              {form.kind === "objective" ? "Date butoir" : "Fin de la période"}
              <input type="date" className="input" value={form.end_date ?? ""} min={form.start_date ?? undefined} onChange={(e) => set("end_date", e.target.value || null)} />
            </label>
          )}
          {form.kind === "habit" && form.start_date && (
            <button type="button" className="btn" onClick={() => set("end_date", addDays(form.start_date ?? todayIso(), HABIT_MIN_DAYS - 1))}>
              {HABIT_MIN_DAYS} jours
            </button>
          )}
        </div>
        {!timeless && duration !== null && (
          <p className={`small ${form.kind === "habit" && duration < HABIT_MIN_DAYS ? "error" : "muted"}`}>
            Durée : {duration} jour{duration > 1 ? "s" : ""}
            {form.kind === "habit" && duration < HABIT_MIN_DAYS && `. Un contrat habitude dure au moins ${HABIT_MIN_DAYS} jours.`}
          </p>
        )}
        {timeless && <p className="muted small">Sans date de revue, elle sera fixée à 90 jours après la signature.</p>}
        {form.kind === "habit" && <p className="muted small">Le streak qui porte l'habitude se rattache depuis la page du contrat, avant de signer.</p>}
        <label className="field">
          Récompense de fin (facultatif)
          <input className="input" maxLength={200} value={form.reward} onChange={(e) => set("reward", e.target.value)} placeholder="Ce que je m'offre au terme du contrat" />
        </label>
      </fieldset>

      {save.isError && <p className="error">{errorMessage(save.error)}</p>}

      <div className="actions">
        <button type="submit" className="btn btn-primary" disabled={save.isPending}>
          {id ? "Enregistrer" : "Créer le brouillon"}
        </button>
        <button type="button" className="btn" onClick={() => navigate(-1)}>
          Annuler
        </button>
      </div>
    </form>
  );
}
