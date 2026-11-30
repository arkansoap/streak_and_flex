/**
 * Créer ou modifier une séance de la banque. Une seule page pour quatre cas, lus dans l'adresse :
 * `/banque/nouvelle`, `/banque/nouvelle?depuis=clé` (dupliquer), `/banque/nouvelle?seance=12`
 * (depuis le plan) et `/banque/clé` (modifier).
 */

import { useState } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";

import type { SessionTemplate, TemplateInput, TrainingLibrary } from "../api/types";
import { TemplateEditor } from "../components/TemplateEditor";
import { useDeleteTemplate, useLibrary, useSaveTemplate, useSessionTemplate } from "../hooks/useTraining";
import { useWayBack } from "../hooks/useWayBack";
import { EMPTY_TEMPLATE, starterBlocks, toInput } from "../lib/blocks";
import { errorMessage } from "../lib/status";

export function TemplateFormPage() {
  const { key } = useParams();
  const [params] = useSearchParams();
  const sessionId = params.get("seance") ? Number(params.get("seance")) : null;
  const library = useLibrary();
  const session = useSessionTemplate(sessionId);

  if (library.isPending || (sessionId !== null && session.isPending)) return <p className="muted">Chargement…</p>;
  if (library.isError) return <p className="error">{errorMessage(library.error)}</p>;
  if (session.isError) return <p className="error">{errorMessage(session.error)}</p>;

  const source = library.data.templates.find((t) => t.key === (key ?? params.get("depuis")));
  if (key && !source) {
    return (
      <div className="empty">
        <h2>Séance introuvable</h2>
        <Link to="/entrainement/banque" className="btn">
          Retour à la banque
        </Link>
      </div>
    );
  }
  const initial: TemplateInput = session.data ?? (source ? toInput(source) : { ...EMPTY_TEMPLATE, blocks: starterBlocks("run", library.data.zones) });
  return (
    <Form
      // Une autre séance = un autre formulaire : `key` force React à repartir de zéro.
      key={key ?? "new"}
      library={library.data}
      current={key ? source : undefined}
      initial={key || !source ? initial : { ...initial, title: `${initial.title} (copie)` }}
    />
  );
}

interface FormProps {
  library: TrainingLibrary;
  initial: TemplateInput;
  /** La séance modifiée ; absente à la création. */
  current?: SessionTemplate;
}

function Form({ library, initial, current }: FormProps) {
  const navigate = useNavigate();
  const back = useWayBack();
  const save = useSaveTemplate(current?.key ?? null);
  const remove = useDeleteTemplate();
  const [confirming, setConfirming] = useState(false);
  const leave = () => navigate(back);
  const removeLabel = current?.origin ? "Rétablir l'originale" : "Supprimer";

  return (
    <div className="section training-week">
      <header className="page-head">
        <h1>{current ? "Modifier la séance" : "Nouvelle séance"}</h1>
      </header>
      {current?.origin && !current.edited && (
        <p className="muted small">Séance d'origine : tu pourras la rétablir à tout moment. Les plans déjà construits ne changent pas.</p>
      )}
      <TemplateEditor
        initial={initial}
        library={library}
        submitLabel="Enregistrer"
        pending={save.isPending}
        error={save.error ?? remove.error}
        onSubmit={(input) => save.mutate(input, { onSuccess: leave })}
        onCancel={leave}
      >
        {current && (!current.origin || current.edited) && !confirming && (
          <button type="button" className="btn btn-danger" onClick={() => setConfirming(true)}>
            {removeLabel}
          </button>
        )}
        {current && confirming && (
          <button type="button" className="btn btn-danger" disabled={remove.isPending} onClick={() => remove.mutate(current.key, { onSuccess: leave })}>
            Confirmer : {removeLabel.toLowerCase()}
          </button>
        )}
      </TemplateEditor>
    </div>
  );
}
