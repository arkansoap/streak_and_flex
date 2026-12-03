/**
 * Table de routage. Chaque page est un composant ; `Layout` enveloppe tout.
 *
 * L'accueil est la page de pilotage (Aujourd'hui). Les archives sont un filtre de la
 * page Streaks ; l'ancienne adresse `/archives` y redirige (`replace` : elle ne reste
 * pas dans l'historique, le bouton Retour ne boucle pas).
 *
 * L'onglet Tâches est une route imbriquée : `TasksLayout` porte l'en-tête et ses trois
 * vues (liste, matrice, agenda) sont ses routes enfants. L'ancienne adresse `/agenda`
 * redirige vers `/taches/agenda` en gardant ses paramètres (`?google=connected`…).
 *
 * Le guide de l'entraînement est chargé à part (`lazy`) : son afficheur Markdown pèse lourd et ne
 * sert qu'à cette page. En Vue, ce serait `component: () => import(...)` dans le routeur.
 */

import { Suspense, lazy } from "react";
import { Navigate, Route, Routes, useLocation } from "react-router-dom";

import { Layout } from "./components/Layout";
import { RequireAuth } from "./components/RequireAuth";
import { AgendaPage } from "./pages/AgendaPage";
import { ContractDetailPage } from "./pages/ContractDetailPage";
import { ContractFormPage } from "./pages/ContractFormPage";
import { ContractsPage } from "./pages/ContractsPage";
import { RaceFormPage } from "./pages/RaceFormPage";
import { RacesPage } from "./pages/RacesPage";
import { ProposalsPage } from "./pages/ProposalsPage";
import { SeasonPage } from "./pages/SeasonPage";
import { PlanSettingsPage } from "./pages/PlanSettingsPage";
import { RefreshWeekPage } from "./pages/RefreshWeekPage";
import { SpecialWeekPage } from "./pages/SpecialWeekPage";
import { StreakDetailPage } from "./pages/StreakDetailPage";
import { StreakFormPage } from "./pages/StreakFormPage";
import { StreaksPage } from "./pages/StreaksPage";
import { TasksLayout, TasksListPage, TasksMatrixPage } from "./pages/TasksPages";
import { TemplateFormPage } from "./pages/TemplateFormPage";
import { TemplateImportPage } from "./pages/TemplateImportPage";
import { TodayPage } from "./pages/TodayPage";
import { TrainingBuilderPage } from "./pages/TrainingBuilderPage";
import { TrainingLibraryPage } from "./pages/TrainingLibraryPage";
import { TrainingLayout, TrainingWeekPage } from "./pages/TrainingPages";

// `lazy` attend un module dont l'export par défaut est le composant : on le lui fabrique.
const GuidePage = lazy(() => import("./pages/GuidePage").then((m) => ({ default: m.GuidePage })));

export function App() {
  return (
    <Routes>
      {/* Tout est derrière la garde : `Layout` et ses requêtes n'existent qu'une fois connecté. */}
      <Route
        element={
          <RequireAuth>
            <Layout />
          </RequireAuth>
        }
      >
        <Route index element={<TodayPage />} />
        <Route path="contrats" element={<ContractsPage />} />
        <Route path="contrats/archives" element={<ContractsPage archived />} />
        <Route path="contrats/nouveau" element={<ContractFormPage />} />
        <Route path="contrats/:id" element={<ContractDetailPage />} />
        <Route path="contrats/:id/modifier" element={<ContractFormPage />} />
        <Route path="streaks" element={<StreaksPage />} />
        <Route path="streaks/archives" element={<StreaksPage archived />} />
        <Route path="streaks/new" element={<StreakFormPage />} />
        <Route path="streaks/:id" element={<StreakDetailPage />} />
        <Route path="streaks/:id/edit" element={<StreakFormPage />} />
        <Route path="taches" element={<TasksLayout />}>
          <Route index element={<TasksListPage />} />
          <Route path="matrice" element={<TasksMatrixPage />} />
          <Route path="agenda" element={<AgendaPage />} />
        </Route>
        <Route path="entrainement" element={<TrainingLayout />}>
          <Route index element={<TrainingWeekPage />} />
          <Route path="saison" element={<SeasonPage />} />
          <Route path="plan" element={<Navigate to="/entrainement/saison" replace />} />
          <Route path="dossards" element={<RacesPage />} />
          <Route path="banque" element={<TrainingLibraryPage />} />
          <Route
            path="guide"
            element={
              <Suspense fallback={<p className="muted">Chargement du guide…</p>}>
                <GuidePage />
              </Suspense>
            }
          />
        </Route>
        <Route path="entrainement/propositions" element={<ProposalsPage />} />
        <Route path="entrainement/a-part/:monday" element={<SpecialWeekPage />} />
        <Route path="entrainement/recalcul" element={<RefreshWeekPage />} />
        <Route path="entrainement/reglages" element={<PlanSettingsPage />} />
        <Route path="entrainement/dossards/nouveau" element={<RaceFormPage />} />
        <Route path="entrainement/dossards/:id" element={<RaceFormPage />} />
        <Route path="entrainement/banque/nouvelle" element={<TemplateFormPage />} />
        <Route path="entrainement/banque/importer" element={<TemplateImportPage />} />
        <Route path="entrainement/banque/:key" element={<TemplateFormPage />} />
        <Route path="entrainement/nouveau" element={<TrainingBuilderPage />} />
        <Route path="agenda" element={<AgendaRedirect />} />
        <Route path="archives" element={<Navigate to="/streaks/archives" replace />} />
      </Route>
    </Routes>
  );
}

/** `useLocation().search` est la partie `?…` de l'adresse : on la recolle telle quelle. */
function AgendaRedirect() {
  const { search } = useLocation();
  return <Navigate to={`/taches/agenda${search}`} replace />;
}
