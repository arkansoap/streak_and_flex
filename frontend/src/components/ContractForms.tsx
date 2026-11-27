/**
 * Les formulaires d'action d'un contrat : signer, avenant, bilan, archiver, revue.
 *
 * Chacun reçoit le contrat et un `onDone` appelé quand l'action a réussi (la page
 * referme alors le panneau). Ils ne décident pas si l'action est permise : la page ne
 * les affiche que si `contract.actions` le dit, et le serveur revérifie de toute façon.
 */

import type { FormEvent, ReactNode } from "react";
import { useState } from "react";

import * as contractsApi from "../api/contracts";
import type { AmendableTerms, ContractDetail, ContractResult } from "../api/types";
import { useContractAction } from "../hooks/useContracts";
import { RESULTS } from "../lib/contracts";
import { addDays, formatDay, todayIso } from "../lib/dates";
import { errorMessage } from "../lib/status";

interface Props {
  contract: ContractDetail;
  onDone: () => void;
}

/** Cadre commun : titre, contenu, erreur du serveur, boutons Valider / Annuler. */
function ActionPanel(props: { title: string; submit: string; pending: boolean; error: unknown; disabled?: boolean; onSubmit: () => void; onCancel: () => void; children: ReactNode }) {
  function onSubmit(event: FormEvent) {
    event.preventDefault();
    props.onSubmit();
  }
  return (
    <form className="panel action-panel" onSubmit={onSubmit}>
      <h2>{props.title}</h2>
      {props.children}
      {props.error ? <p className="error">{errorMessage(props.error)}</p> : null}
      <div className="actions">
        <button type="submit" className="btn btn-primary" disabled={props.pending || props.disabled}>
          {props.submit}
        </button>
        <button type="button" className="btn" onClick={props.onCancel}>
          Annuler
        </button>
      </div>
    </form>
  );
}

const SIGNATURE_KEY = "contracts.signature";
const PLEDGES = [
  "J'ai pris le temps du pourquoi, sans me mentir.",
  "J'ai déjà les moyens de tenir la version de base.",
  "Je tiendrai la date quoi qu'il arrive : au terme, il y aura un bilan.",
];

export function SignForm({ contract, onDone }: Props) {
  const { attempt } = contract;
  const timeless = contract.kind === "timeless";
  // Le nom est mémorisé sur l'appareil pour ne pas le retaper à chaque contrat.
  const [signature, setSignature] = useState(() => window.localStorage.getItem(SIGNATURE_KEY) ?? "");
  const [checked, setChecked] = useState<boolean[]>(PLEDGES.map(() => false));
  const sign = useContractAction((name: string) => contractsApi.signContract(contract.id, name));
  const ready = signature.trim() !== "" && (timeless || checked.every(Boolean));

  function submit() {
    sign.mutate(signature, {
      onSuccess: () => {
        window.localStorage.setItem(SIGNATURE_KEY, signature.trim());
        onDone();
      },
    });
  }

  return (
    <ActionPanel title="Signer le contrat" submit="Je signe" pending={sign.isPending} error={sign.error} disabled={!ready} onSubmit={submit} onCancel={onDone}>
      <blockquote className="pledge">
        <p>
          Moi, <strong>{signature.trim() || "…"}</strong>, je m'engage :
        </p>
        <p className="description">{attempt.objective || "(objectif à écrire)"}</p>
        <p>{timeless ? "Sans échéance, avec une revue régulière." : attempt.end_date ? `Jusqu'au ${formatDay(attempt.end_date)}.` : "(date de fin à fixer)"}</p>
        {contract.streaks.length > 0 && <p>Engagements : {contract.streaks.map((s) => s.name).join(", ")}.</p>}
      </blockquote>
      {!timeless && (
        <>
          <div className="checks">
            {PLEDGES.map((text, index) => (
              <label key={text} className="check">
                <input type="checkbox" checked={checked[index]} onChange={(e) => setChecked(checked.map((value, i) => (i === index ? e.target.checked : value)))} />
                {text}
              </label>
            ))}
          </div>
          <p className="muted small">Une fois signé, les termes ne changent que par avenant, et le contrat va à son terme.</p>
        </>
      )}
      <label className="field">
        Ma signature (mon nom)
        <input className="input" maxLength={100} value={signature} onChange={(e) => setSignature(e.target.value)} />
      </label>
    </ActionPanel>
  );
}

export function AmendForm({ contract, onDone }: Props) {
  const { attempt } = contract;
  const current: AmendableTerms = {
    objective: attempt.objective,
    level_base: attempt.level_base,
    level_ambitious: attempt.level_ambitious,
    level_eldorado: attempt.level_eldorado,
    reward: attempt.reward,
    end_date: attempt.end_date,
  };
  const [reason, setReason] = useState("");
  const [terms, setTerms] = useState<AmendableTerms>(current);
  const amend = useContractAction((changes: Partial<AmendableTerms>) => contractsApi.amendContract(contract.id, reason, changes));

  // On n'envoie que ce qui a changé : l'avenant enregistre exactement ces termes-là.
  // `Object.entries` perd le type des clés, d'où le `as` pour le retrouver.
  const changes = Object.fromEntries(Object.entries(terms).filter(([key, value]) => value !== current[key as keyof AmendableTerms])) as Partial<AmendableTerms>;
  const changed = Object.keys(changes).length;

  function set<K extends keyof AmendableTerms>(key: K, value: AmendableTerms[K]) {
    setTerms((prev) => ({ ...prev, [key]: value }));
  }

  return (
    <ActionPanel
      title="Avenant"
      submit={changed ? `Signer l'avenant (${changed} terme${changed > 1 ? "s" : ""})` : "Signer l'avenant"}
      pending={amend.isPending}
      error={amend.error}
      disabled={!changed || !reason.trim()}
      onSubmit={() => amend.mutate(changes, { onSuccess: onDone })}
      onCancel={onDone}
    >
      <p className="muted small">
        Modifie seulement ce qui doit changer. Les anciens termes restent lisibles dans l'historique. Pour finir avant le terme, avance la date de fin : le
        bilan s'écrit ensuite.
      </p>
      <label className="field">
        Motif de l'avenant
        <textarea className="input" rows={2} required value={reason} onChange={(e) => setReason(e.target.value)} placeholder="Ce qui a changé et pourquoi je réajuste." />
      </label>
      <label className="field">
        Date de fin
        <input type="date" className="input" required min={todayIso()} value={terms.end_date ?? ""} onChange={(e) => set("end_date", e.target.value || null)} />
      </label>
      <label className="field">
        Objectif
        <textarea className="input" rows={3} value={terms.objective} onChange={(e) => set("objective", e.target.value)} />
      </label>
      {contract.kind === "objective" && (
        <>
          <label className="field">
            Niveau de base
            <input className="input" value={terms.level_base} onChange={(e) => set("level_base", e.target.value)} />
          </label>
          <label className="field">
            Niveau ambitieux
            <input className="input" value={terms.level_ambitious} onChange={(e) => set("level_ambitious", e.target.value)} />
          </label>
          <label className="field">
            El Dorado
            <input className="input" value={terms.level_eldorado} onChange={(e) => set("level_eldorado", e.target.value)} />
          </label>
        </>
      )}
      <label className="field">
        Récompense de fin
        <input className="input" maxLength={200} value={terms.reward} onChange={(e) => set("reward", e.target.value)} />
      </label>
    </ActionPanel>
  );
}

export function AssessForm({ contract, onDone }: Props) {
  const [result, setResult] = useState<ContractResult | null>(null);
  const [text, setText] = useState("");
  const assess = useContractAction((chosen: ContractResult) => contractsApi.assessContract(contract.id, chosen, text));
  const habit = contract.kind === "habit";

  return (
    <ActionPanel
      title="Bilan du contrat"
      submit="Enregistrer le bilan"
      pending={assess.isPending}
      error={assess.error}
      disabled={!result || !text.trim()}
      onSubmit={() => result && assess.mutate(result, { onSuccess: onDone })}
      onCancel={onDone}
    >
      <p className="muted small">{habit ? "La question du bilan : est-ce devenu une habitude ?" : "Le terme est là. Le bilan dit honnêtement où tu en es : c'est lui qui prépare la suite."}</p>
      <div className="kinds" role="radiogroup" aria-label="Résultat">
        {RESULTS.map(({ result: value, label, hint }) => (
          <label key={value} className={`kind ${result === value ? "selected" : ""}`}>
            <input type="radio" name="result" value={value} checked={result === value} onChange={() => setResult(value)} />
            <span className="kind-label">{label}</span>
            <span className="kind-hint">{hint}</span>
          </label>
        ))}
      </div>
      <label className="field">
        Le bilan
        <textarea className="input" rows={6} required value={text} onChange={(e) => setText(e.target.value)} placeholder="Ce qui a marché. Ce qui a manqué. Ce que je garde, ce que je change." />
      </label>
    </ActionPanel>
  );
}

export function ArchiveForm({ contract, onDone }: Props) {
  const [note, setNote] = useState("");
  const archive = useContractAction((text: string) => contractsApi.archiveContract(contract.id, text));
  const timeless = contract.kind === "timeless";

  return (
    <ActionPanel
      title="Archiver le contrat"
      submit="Archiver"
      pending={archive.isPending}
      error={archive.error}
      disabled={timeless && !note.trim()}
      onSubmit={() => archive.mutate(note, { onSuccess: onDone })}
      onCancel={onDone}
    >
      <p className="muted small">
        {timeless
          ? "Le chantier quitte la liste active. Tu pourras le sortir des archives quand tu voudras."
          : "Le contrat quitte la liste active, avec son historique. Tu pourras encore le relancer depuis les archives."}
      </p>
      <label className="field">
        {timeless ? "Pourquoi j'archive ce chantier" : "Un mot sur cette décision (facultatif)"}
        <input className="input" value={note} onChange={(e) => setNote(e.target.value)} />
      </label>
    </ActionPanel>
  );
}

export function ReviewForm({ contract, onDone }: Props) {
  const [next, setNext] = useState(addDays(todayIso(), 90));
  const [note, setNote] = useState("");
  const review = useContractAction(() => contractsApi.reviewContract(contract.id, next, note));

  return (
    <ActionPanel title="Revue du chantier" submit="Revue faite" pending={review.isPending} error={review.error} onSubmit={() => review.mutate(undefined, { onSuccess: onDone })} onCancel={onDone}>
      <p className="muted small">Où en est ce chantier ? Est-il mûr pour devenir un contrat objectif ? La note va dans le journal.</p>
      <label className="field">
        Où j'en suis (facultatif)
        <textarea className="input" rows={3} value={note} onChange={(e) => setNote(e.target.value)} />
      </label>
      <label className="field">
        Prochaine revue
        <input type="date" className="input" required min={addDays(todayIso(), 1)} value={next} onChange={(e) => setNext(e.target.value)} />
      </label>
    </ActionPanel>
  );
}
