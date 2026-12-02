/** Réglages du plan en cours : disponibilités, niveau, envies, sur une seule page. */

import type { FormEvent } from "react";
import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";

import type { PlanSettings } from "../api/types";
import { LevelStep, WeekStep, WishStep } from "../components/PlanSteps";
import { useCurrentPlan, usePlanSettings, useSaveSettings } from "../hooks/useTraining";
import { errorMessage } from "../lib/status";
import { NoPlan } from "./TrainingPages";

const BACK = "/entrainement/saison";

export function PlanSettingsPage() {
  const current = useCurrentPlan();
  const plan = current.data?.plan;
  const settings = usePlanSettings(plan?.continuous ? plan.id : null);

  if (current.isPending) return <p className="muted">Chargement…</p>;
  if (current.isError) return <p className="error">{errorMessage(current.error)}</p>;
  if (!plan) return <NoPlan />;
  if (!plan.continuous) {
    return (
      <div className="empty">
        <h2>Ce plan a encore une date de fin</h2>
        <p>Passe-le en plan continu pour pouvoir changer ses réglages.</p>
        <Link to={BACK} className="btn btn-primary">
          Aller à la saison
        </Link>
      </div>
    );
  }
  if (settings.isPending) return <p className="muted">Chargement…</p>;
  if (settings.isError) return <p className="error">{errorMessage(settings.error)}</p>;
  return <Form planId={plan.id} initial={settings.data} />;
}

function Form({ planId, initial }: { planId: number; initial: PlanSettings }) {
  const navigate = useNavigate();
  const [settings, setSettings] = useState(initial);
  // Les avertissements du serveur : ceux des réglages enregistrés, puis ceux du dernier envoi.
  const [notes, setNotes] = useState(initial.notes ?? []);
  const [saved, setSaved] = useState(false);
  const save = useSaveSettings(planId);
  const patch = (changes: Partial<PlanSettings>) => setSettings((prev) => ({ ...prev, ...changes }));

  function submit(event: FormEvent) {
    event.preventDefault();
    save.mutate(settings, {
      // Avec un avertissement, on reste sur la page pour le lire ; sans, retour à la saison.
      onSuccess: (result) => {
        const next = result.notes ?? [];
        if (next.length === 0) return navigate(BACK);
        setNotes(next);
        setSaved(true);
      },
    });
  }

  return (
    <form className="form builder" onSubmit={submit}>
      <h1>Réglages du plan</h1>
      <p className="muted small">Ils s'appliquent aux semaines pas encore détaillées. Pour les autres, l'app te proposera la mise à jour : rien ne change sans ton accord.</p>
      {saved && (
        <p className="notice notice-good small" role="status">
          Réglages enregistrés.{" "}
          <Link to={BACK} className="link">
            Retour à la saison
          </Link>
        </p>
      )}
      {notes.map((note) => (
        <p key={note} className="notice notice-warning small">
          {note}
        </p>
      ))}
      <WeekStep settings={settings} patch={patch} />
      <LevelStep settings={settings} patch={patch} />
      <WishStep settings={settings} patch={patch} />
      {save.isError && <p className="error">{errorMessage(save.error)}</p>}
      <div className="actions">
        <button type="submit" className="btn btn-primary" disabled={save.isPending}>
          Enregistrer
        </button>
        <Link to={BACK} className="btn">
          Annuler
        </Link>
      </div>
    </form>
  );
}
