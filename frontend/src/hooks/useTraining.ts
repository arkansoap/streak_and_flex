/**
 * Hooks React Query de l'entraînement.
 *
 * Toute écriture sur un plan invalide ["training"] en entier : la semaine, le plan, le bloc
 * de la page Aujourd'hui en dérivent. Valider une séance coche aussi un streak, donc les
 * streaks (et les contrats, qui affichent leurs engagements) sont rafraîchis avec.
 */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import * as trainingApi from "../api/training";
import type { PlanPatch, SessionInput, SessionResult, TemplateInput, TrainingBrief } from "../api/types";
import { contractKeys, streakKeys, trainingKeys } from "./keys";

export function useCurrentPlan() {
  return useQuery({ queryKey: trainingKeys.current, queryFn: trainingApi.getCurrent });
}

export function useTrainingToday() {
  return useQuery({ queryKey: trainingKeys.today, queryFn: trainingApi.getToday });
}

export function useArchivedPlans() {
  return useQuery({ queryKey: trainingKeys.archived, queryFn: trainingApi.listArchived });
}

export function usePlan(id: number) {
  return useQuery({ queryKey: trainingKeys.one(id), queryFn: () => trainingApi.getPlan(id) });
}

/** Réponses proposées par l'assistant. `staleTime: 0` : on repart toujours des valeurs du jour. */
export function useBriefDefaults() {
  return useQuery({ queryKey: trainingKeys.defaults, queryFn: trainingApi.getDefaults, staleTime: 0, gcTime: 0, refetchOnWindowFocus: false });
}

/** L'aperçu n'écrit rien : c'est une mutation seulement parce qu'on le demande par un bouton. */
export function usePreview() {
  return useMutation({ mutationFn: (brief: TrainingBrief) => trainingApi.preview(brief) });
}

function useInvalidateTraining() {
  const client = useQueryClient();
  return () => {
    client.invalidateQueries({ queryKey: trainingKeys.all });
    client.invalidateQueries({ queryKey: streakKeys.all });
    client.invalidateQueries({ queryKey: contractKeys.all });
  };
}

export function useCreatePlan() {
  return useMutation({ mutationFn: (brief: TrainingBrief) => trainingApi.createPlan(brief), onSuccess: useInvalidateTraining() });
}

export function useUpdatePlan(id: number) {
  return useMutation({ mutationFn: (patch: PlanPatch) => trainingApi.updatePlan(id, patch), onSuccess: useInvalidateTraining() });
}

export function useDeletePlan(id: number) {
  return useMutation({ mutationFn: () => trainingApi.deletePlan(id), onSuccess: useInvalidateTraining() });
}

export function useAddSession(planId: number) {
  return useMutation({ mutationFn: (input: SessionInput) => trainingApi.addSession(planId, input), onSuccess: useInvalidateTraining() });
}

export function useUpdateSession(id: number) {
  return useMutation({
    mutationFn: (patch: Partial<SessionInput>) => trainingApi.updateSession(id, patch),
    onSuccess: useInvalidateTraining(),
  });
}

export function useSetResult(id: number) {
  return useMutation({
    mutationFn: ({ result, note }: { result: SessionResult; note?: string }) => trainingApi.setResult(id, result, note),
    onSuccess: useInvalidateTraining(),
  });
}

export function useDeleteSession(id: number) {
  return useMutation({ mutationFn: () => trainingApi.deleteSession(id), onSuccess: useInvalidateTraining() });
}

export function useLibrary() {
  return useQuery({ queryKey: trainingKeys.library, queryFn: trainingApi.getLibrary });
}

export function useSaveTemplate(id: number | null) {
  return useMutation({ mutationFn: (input: TemplateInput) => trainingApi.saveTemplate(id, input), onSuccess: useInvalidateTraining() });
}

export function useDeleteTemplate() {
  return useMutation({ mutationFn: (id: number) => trainingApi.deleteTemplate(id), onSuccess: useInvalidateTraining() });
}
