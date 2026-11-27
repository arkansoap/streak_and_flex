/**
 * Page Contrats : les contrats passés avec soi-même, rangés par ce qu'ils demandent.
 *
 * Ordre des groupes : d'abord ce qui attend une action (bilan à écrire, décision à
 * prendre), puis les contrats en cours, puis les brouillons, qui servent aussi de boîte
 * à idées. Comme pour les streaks, les archives sont un filtre de cette page.
 */

import { Link, NavLink } from "react-router-dom";

import type { Contract, ContractStatus } from "../api/types";
import { ContractCard } from "../components/ContractCard";
import { useContracts } from "../hooks/useContracts";
import { errorMessage } from "../lib/status";

const filterClass = ({ isActive }: { isActive: boolean }) => `btn ${isActive ? "btn-active" : ""}`;

const GROUPS: { title: string; hint?: string; statuses: ContractStatus[] }[] = [
  { title: "À traiter", hint: "Un bilan à écrire ou une décision à prendre.", statuses: ["to_assess", "to_decide"] },
  { title: "En cours", statuses: ["active"] },
  { title: "Brouillons", hint: "Idées et contrats en préparation : rien n'engage tant que ce n'est pas signé.", statuses: ["draft"] },
];

export function ContractsPage({ archived = false }: { archived?: boolean }) {
  const { data, isPending, isError, error } = useContracts(archived);

  return (
    <>
      <header className="page-head">
        <h1>Mes contrats</h1>
        <div className="actions">
          <div className="btn-group" role="group" aria-label="Contrats affichés">
            <NavLink to="/contrats" end className={filterClass}>
              Actifs
            </NavLink>
            <NavLink to="/contrats/archives" className={filterClass}>
              Archivés
            </NavLink>
          </div>
          <Link to="/contrats/nouveau" className="btn btn-primary" aria-label="Nouveau contrat">
            + Nouveau
          </Link>
        </div>
      </header>

      {isPending && <p className="muted">Chargement…</p>}
      {isError && <p className="error">{errorMessage(error)}</p>}

      {data && data.length === 0 && (
        <div className="empty">
          {archived ? (
            <p>Aucun contrat archivé.</p>
          ) : (
            <>
              <h2>Pas encore de contrat</h2>
              <p>Un contrat, c'est un engagement pris avec toi-même : un objectif, une échéance, une signature. Il se prépare en brouillon et n'engage qu'une fois signé.</p>
              <Link to="/contrats/nouveau" className="btn btn-primary">
                Préparer un contrat
              </Link>
            </>
          )}
        </div>
      )}

      {data && data.length > 0 && archived && <Cards contracts={data} />}
      {data &&
        !archived &&
        GROUPS.map(({ title, hint, statuses }) => {
          const contracts = data.filter((c) => statuses.includes(c.status));
          if (contracts.length === 0) return null;
          return (
            <section key={title} className="today-section contract-group">
              <h2>{title}</h2>
              {hint && <p className="muted small">{hint}</p>}
              <Cards contracts={contracts} />
            </section>
          );
        })}
    </>
  );
}

function Cards({ contracts }: { contracts: Contract[] }) {
  return (
    <div className="cards">
      {contracts.map((contract) => (
        <ContractCard key={contract.id} contract={contract} />
      ))}
    </div>
  );
}
