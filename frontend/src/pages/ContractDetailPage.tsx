/**
 * Page d'un contrat : ses termes, son état, et tout ce qu'on peut y faire.
 *
 * Les boutons viennent de `contract.actions` : le serveur dit ce qui est permis
 * (signer un brouillon, avenant sur un contrat en cours, bilan au terme, relance après
 * un échec…) et la page ne rejoue aucune règle. Un seul formulaire d'action est ouvert
 * à la fois (`panel`).
 */

import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";

import * as contractsApi from "../api/contracts";
import type { Amendment, Attempt, ContractDetail } from "../api/types";
import { TimeBar } from "../components/ContractCard";
import { AmendForm, ArchiveForm, AssessForm, ReviewForm, SignForm } from "../components/ContractForms";
import { ContractTasks, Engagements, Journal, Milestones } from "../components/ContractSections";
import { StatTile } from "../components/StatTile";
import { useContract, useContractAction, useDeleteContract } from "../hooks/useContracts";
import { kindLabel, periodText, resultOf, statusOfContract } from "../lib/contracts";
import { dayOf, formatDay } from "../lib/dates";
import { errorMessage } from "../lib/status";

/**
 * Union de chaînes littérales : `panel` ne peut valoir que l'un de ces noms, ou null.
 * Une faute de frappe (`"asess"`) est refusée à la compilation.
 */
type Panel = "sign" | "amend" | "assess" | "archive" | "review" | null;

export function ContractDetailPage() {
  const id = Number(useParams().id);
  const navigate = useNavigate();
  const [panel, setPanel] = useState<Panel>(null);
  const query = useContract(id);
  const relaunch = useContractAction(() => contractsApi.relaunchContract(id));
  const unarchive = useContractAction(() => contractsApi.unarchiveContract(id));
  const remove = useDeleteContract();

  if (query.isPending) return <p className="muted">Chargement…</p>;
  if (query.isError) return <p className="error">{errorMessage(query.error)}</p>;

  const contract = query.data;
  const { attempt, actions } = contract;
  const { label, tone } = statusOfContract(contract);
  const period = periodText(attempt);
  const close = () => setPanel(null);
  const past = contract.attempts.filter((a) => a.id !== attempt.id);

  async function onDelete() {
    if (!window.confirm(`Supprimer le brouillon « ${contract.title} » ?`)) return;
    await remove.mutateAsync(id);
    navigate("/contrats");
  }

  function onRelaunch() {
    if (window.confirm("Relancer ce contrat ? Une nouvelle tentative s'ouvre en brouillon : tu ajustes les termes, puis tu re-signes.")) relaunch.mutate();
  }

  return (
    <div className="detail">
      <header className="detail-head">
        <div>
          <h1>
            <span className="emoji">{contract.emoji || "📜"}</span> {contract.title}
          </h1>
          <p className="muted">
            Contrat {kindLabel(contract.kind).toLowerCase()}
            {attempt.number > 1 && ` · tentative ${attempt.number}`}
            {period && ` · ${period}`} <span className={`badge badge-${tone}`}>{label}</span>
          </p>
          {contract.parent && (
            <p className="muted small">
              Prolongement de{" "}
              <Link to={`/contrats/${contract.parent.id}`} className="link-inline">
                {contract.parent.emoji} {contract.parent.title}
              </Link>
            </p>
          )}
        </div>
        <div className="actions">
          {actions.assess && (
            <button type="button" className="btn btn-primary" onClick={() => setPanel("assess")}>
              Écrire le bilan
            </button>
          )}
          {actions.sign && (
            <button type="button" className="btn btn-primary" onClick={() => setPanel("sign")}>
              Signer
            </button>
          )}
          {actions.relaunch && (
            <button type="button" className="btn btn-primary" onClick={onRelaunch} disabled={relaunch.isPending}>
              Relancer
            </button>
          )}
          {actions.follow_up && (
            <Link to={`/contrats/nouveau?suite=${id}`} className="btn">
              Créer un prolongement
            </Link>
          )}
          {actions.review && (
            <button type="button" className="btn" onClick={() => setPanel("review")}>
              Revue faite
            </button>
          )}
          {actions.amend && (
            <button type="button" className="btn" onClick={() => setPanel("amend")}>
              Avenant
            </button>
          )}
          {actions.edit_terms && (
            <Link to={`/contrats/${id}/modifier`} className="btn">
              Modifier
            </Link>
          )}
          {actions.archive && (
            <button type="button" className="btn" onClick={() => setPanel("archive")}>
              Archiver
            </button>
          )}
          {actions.unarchive && (
            <button type="button" className="btn" onClick={() => unarchive.mutate()} disabled={unarchive.isPending}>
              Sortir des archives
            </button>
          )}
          {actions.delete && (
            <button type="button" className="btn btn-danger" onClick={onDelete}>
              Supprimer
            </button>
          )}
        </div>
      </header>

      {(relaunch.error ?? unarchive.error ?? remove.error) ? <p className="error">{errorMessage(relaunch.error ?? unarchive.error ?? remove.error)}</p> : null}

      <Guidance contract={contract} />

      {panel === "sign" && <SignForm contract={contract} onDone={close} />}
      {panel === "amend" && <AmendForm contract={contract} onDone={close} />}
      {panel === "assess" && <AssessForm contract={contract} onDone={close} />}
      {panel === "archive" && <ArchiveForm contract={contract} onDone={close} />}
      {panel === "review" && <ReviewForm contract={contract} onDone={close} />}

      {attempt.signed_at && contract.status !== "archived" && (
        <section className="stats">
          {contract.kind === "timeless" ? (
            <StatTile label="prochaine revue" value={contract.next_review ? formatDay(contract.next_review) : "—"} />
          ) : (
            <StatTile label={contract.days_left !== null && contract.days_left < 0 ? "jours depuis le terme" : "jours restants"} value={contract.days_left === null ? "—" : Math.abs(contract.days_left)} hint={period} />
          )}
          <StatTile label="jalons atteints" value={`${contract.milestones_done}/${contract.milestones_total}`} />
          <StatTile label={contract.streaks.length > 1 ? "engagements" : "engagement"} value={contract.streaks.length} />
        </section>
      )}

      {attempt.result && <AssessmentBlock attempt={attempt} title="Bilan" />}

      <section className="panel section">
        <h2>Le contrat</h2>
        {contract.status === "active" && <TimeBar contract={contract} />}
        <Terms contract={contract} attempt={attempt} />
        {attempt.signed_at && (
          <p className="signature">
            Signé le {formatDay(dayOf(attempt.signed_at))} par <strong>{attempt.signature}</strong>
          </p>
        )}
        <Amendments amendments={attempt.amendments} />
        {contract.archive_note && <p className="muted small">Note d'archivage : {contract.archive_note}</p>}
      </section>

      <Engagements contract={contract} />
      <Milestones contract={contract} />
      <ContractTasks contract={contract} />
      <Journal contract={contract} />

      {past.length > 0 && (
        <section className="panel section">
          <h2>Tentatives précédentes</h2>
          {past.map((previous) => (
            <details key={previous.id} className="attempt">
              <summary>
                Tentative {previous.number}
                {periodText(previous) && ` · ${periodText(previous)}`} · {resultOf(previous.result)?.label ?? "sans bilan"}
              </summary>
              <div className="section">
                <Terms contract={contract} attempt={previous} termsOnly />
                <Amendments amendments={previous.amendments} />
                {previous.result && <AssessmentBlock attempt={previous} title="Bilan" plain />}
              </div>
            </details>
          ))}
        </section>
      )}

      {contract.follow_ups.length > 0 && (
        <section className="panel section">
          <h2>Prolongements</h2>
          <ul className="plain">
            {contract.follow_ups.map((next) => (
              <li key={next.id}>
                <Link to={`/contrats/${next.id}`} className="link-inline">
                  {next.emoji || "📜"} {next.title}
                </Link>
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}

/** Une phrase qui dit où en est le contrat et quel est le prochain geste. */
function Guidance({ contract }: { contract: ContractDetail }) {
  const { status, attempt, kind } = contract;
  let text = "";
  if (status === "draft") {
    text =
      attempt.number > 1
        ? "Nouvelle tentative en préparation : ajuste les termes et fixe les dates, puis signe."
        : kind === "habit"
          ? "Brouillon : rien n'engage encore. Rattache le streak qui porte l'habitude, puis signe."
          : "Brouillon : rien n'engage encore. Quand les termes sont prêts, signe.";
  } else if (status === "to_assess") text = "Le terme est dépassé : écris le bilan, quel que soit l'état d'avancement.";
  else if (status === "to_decide") text = "Le bilan est écrit. Reste à décider : relancer une tentative, ou archiver.";
  else if (status === "active" && contract.actions.assess) text = "Dernier jour du contrat : le bilan peut s'écrire dès maintenant.";
  if (!text) return null;
  return <p className={`notice ${status === "draft" ? "notice-good" : "notice-warning"}`}>{text}</p>;
}

/** Les termes d'une tentative. `termsOnly` : sans le pourquoi ni les moyens (tentatives passées). */
function Terms({ contract, attempt, termsOnly = false }: { contract: ContractDetail; attempt: Attempt; termsOnly?: boolean }) {
  const rows: [string, string][] = [
    ...(termsOnly ? [] : ([["Pourquoi", contract.why]] as [string, string][])),
    [contract.kind === "objective" ? "Objectif" : contract.kind === "timeless" ? "Le chantier" : "Ce à quoi je m'engage", attempt.objective],
    ["Niveau de base", attempt.level_base],
    ["Niveau ambitieux", attempt.level_ambitious],
    ["El Dorado", attempt.level_eldorado],
    ...(termsOnly ? [] : ([["Mes moyens", contract.means]] as [string, string][])),
    ["Récompense de fin", attempt.reward],
  ];
  const filled = rows.filter(([, value]) => value.trim() !== "");
  if (filled.length === 0) return <p className="muted">Rien d'écrit pour l'instant.</p>;
  return (
    <dl className="terms">
      {filled.map(([name, value]) => (
        <div key={name}>
          <dt>{name}</dt>
          <dd>{value}</dd>
        </div>
      ))}
    </dl>
  );
}

function Amendments({ amendments }: { amendments: Amendment[] }) {
  if (amendments.length === 0) return null;
  return (
    <div className="amendments">
      <h3>Avenants</h3>
      <ul className="plain rows">
        {amendments.map((amendment) => (
          <li key={amendment.id}>
            <p>
              <strong>{formatDay(dayOf(amendment.created_at))}</strong> · {amendment.reason}
            </p>
            {amendment.changes.map((change) => (
              <p key={change.field} className="muted small">
                {change.label} : {change.before} → {change.after}
              </p>
            ))}
          </li>
        ))}
      </ul>
    </div>
  );
}

function AssessmentBlock({ attempt, title, plain = false }: { attempt: Attempt; title: string; plain?: boolean }) {
  const result = resultOf(attempt.result);
  const body = (
    <>
      <h3>
        {title} {result && <span className={`badge badge-${result.tone}`}>{result.label}</span>}
        {attempt.assessed_at && <span className="muted small">{formatDay(dayOf(attempt.assessed_at))}</span>}
      </h3>
      <p className="description">{attempt.assessment}</p>
    </>
  );
  return plain ? <div>{body}</div> : <section className="panel section">{body}</section>;
}
