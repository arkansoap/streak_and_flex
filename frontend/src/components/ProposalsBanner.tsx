/** « 5 semaines à mettre à jour » : ne rend rien s'il n'y a rien à proposer. */

import { Link } from "react-router-dom";

import { useProposals } from "../hooks/useTraining";
import { HelpLink } from "./HelpLink";

export function ProposalsBanner() {
  const { data } = useProposals();
  const count = data?.proposals.length ?? 0;
  if (count === 0) return null;
  // Les raisons de toutes les semaines, sans doublon : `Set` ne garde qu'un exemplaire de chaque.
  const reasons = [...new Set(data?.proposals.flatMap((p) => p.reasons))];
  return (
    <p className="notice notice-warning small proposals-banner">
      <span>
        {count} semaine{count > 1 ? "s" : ""} à mettre à jour d'après {reasons.join(" et ")}. Rien ne change sans ton accord.{" "}
        <HelpLink section="proposals" label="les propositions" />
      </span>
      <Link to="/entrainement/propositions" className="btn">
        Voir
      </Link>
    </p>
  );
}
