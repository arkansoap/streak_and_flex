/**
 * Hooks React Query de l'entraînement.
 *
 * Toute écriture sur un plan invalide ["training"] en entier : la semaine, le plan, le bloc
 * de la page Aujourd'hui en dérivent. Valider une séance coche aussi un streak, donc les
 * streaks (et les contrats, qui affichent leurs engagements) sont rafraîchis avec.
 */

import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";

import * as trainingApi from "../api/training";
import type { Block, PlanPatch, PlanSettings, RaceInput, SessionInput, SessionRole, SpecialInput, SessionResult, TemplateInput, TrainingBrief } from "../api/types";
import { isReady } from "../lib/races";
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

export function useSaveTemplate(key: string | null) {
  return useMutation({ mutationFn: (input: TemplateInput) => trainingApi.saveTemplate(key, input), onSuccess: useInvalidateTraining() });
}

export function useFlagTemplate(key: string) {
  return useMutation({
    mutationFn: (flags: Parameters<typeof trainingApi.flagTemplate>[1]) => trainingApi.flagTemplate(key, flags),
    onSuccess: useInvalidateTraining(),
  });
}

export function useDeleteTemplate() {
  return useMutation({ mutationFn: (key: string) => trainingApi.deleteTemplate(key), onSuccess: useInvalidateTraining() });
}

/**
 * Durée, difficulté et texte d'une séance en cours d'écriture, calculés par le serveur. La clé
 * contient la séance entière : chaque frappe serait une requête, d'où `useDebounced`.
 * `keepPreviousData` garde le dernier aperçu affiché pendant que le suivant arrive.
 */
export function useTemplatePreview(input: TemplateInput) {
  const settled = useDebounced(input, 350);
  return useQuery({
    queryKey: trainingKeys.templatePreview(settled),
    queryFn: () => trainingApi.previewTemplate(settled),
    placeholderData: keepPreviousData,
    retry: false,
    gcTime: 60_000,
  });
}

/** Étapes d'une séance du plan en cours d'écriture : durée, texte et montre, avec les repères du plan. */
export function useSessionPreview(sessionId: number, input: { role: SessionRole; blocks: Block[] } | null) {
  const settled = useDebounced(input, 350);
  return useQuery({
    queryKey: trainingKeys.sessionPreview(sessionId, settled),
    queryFn: () => trainingApi.previewSession(sessionId, settled ?? { role: "run_easy", blocks: [] }),
    enabled: settled !== null,
    placeholderData: keepPreviousData,
    retry: false,
    gcTime: 60_000,
  });
}

/** La séance telle que la montre la verra. `enabled` : chargée seulement quand on l'ouvre. */
export function useSessionWatch(sessionId: number, enabled: boolean) {
  return useQuery({ queryKey: trainingKeys.sessionWatch(sessionId), queryFn: () => trainingApi.getSessionWatch(sessionId), enabled });
}

/** Le catalogue d'exercices Garmin ne change pas pendant une visite : chargé une fois. */
export function useGarminExercises(enabled = true) {
  return useQuery({ queryKey: trainingKeys.garminExercises, queryFn: trainingApi.getGarminExercises, staleTime: Infinity, gcTime: Infinity, enabled });
}

/** La valeur, une fois qu'elle n'a plus bougé depuis `delay` ms (le `watchDebounced` de VueUse). */
function useDebounced<T>(value: T, delay: number): T {
  const [settled, setSettled] = useState(value);
  useEffect(() => {
    const timer = setTimeout(() => setSettled(value), delay);
    // Fonction de nettoyage : appelée avant chaque nouvel effet, elle annule l'attente en cours.
    return () => clearTimeout(timer);
  }, [value, delay]);
  return settled;
}

/** Lecture d'un texte collé : n'écrit rien, une mutation seulement parce qu'on la demande. */
export function usePreviewImport() {
  return useMutation({ mutationFn: trainingApi.previewImport });
}

export function useImportTemplates() {
  return useMutation({ mutationFn: trainingApi.importTemplates, onSuccess: useInvalidateTraining() });
}

export function useSaveBenchmarks() {
  return useMutation({ mutationFn: trainingApi.saveBenchmarks, onSuccess: useInvalidateTraining() });
}

export function useSwapOptions(sessionId: number) {
  return useQuery({ queryKey: trainingKeys.options(sessionId), queryFn: () => trainingApi.getOptions(sessionId) });
}

export function useSwapSession(sessionId: number) {
  return useMutation({ mutationFn: (key: string | null) => trainingApi.swapSession(sessionId, key), onSuccess: useInvalidateTraining() });
}

/** Une séance du plan, prête à entrer dans la banque. `null` : rien à charger. */
export function useSessionTemplate(sessionId: number | null) {
  return useQuery({
    queryKey: trainingKeys.sessionTemplate(sessionId ?? 0),
    queryFn: () => trainingApi.getSessionTemplate(sessionId ?? 0),
    enabled: sessionId !== null,
    staleTime: 0,
    gcTime: 0,
    refetchOnWindowFocus: false,
  });
}

export function useRaces() {
  return useQuery({ queryKey: trainingKeys.races, queryFn: trainingApi.getRaces });
}

export function useSaveRace(id: number | null) {
  return useMutation({ mutationFn: (input: RaceInput) => trainingApi.saveRace(id, input), onSuccess: useInvalidateTraining() });
}

export function useDeleteRace() {
  return useMutation({ mutationFn: trainingApi.deleteRace, onSuccess: useInvalidateTraining() });
}

/** Poids et alertes d'une fiche en cours de saisie, dès qu'elle est assez remplie. */
export function useRacePreview(input: RaceInput, id: number | null) {
  const settled = useDebounced(input, 350);
  return useQuery({
    queryKey: trainingKeys.racePreview(id, settled),
    queryFn: () => trainingApi.previewRace(id, settled),
    enabled: isReady(settled),
    placeholderData: keepPreviousData,
    retry: false,
    // L'avis dépend des autres dossards, qui peuvent changer entre deux visites.
    staleTime: 0,
    gcTime: 0,
  });
}

export function useSeason() {
  return useQuery({ queryKey: trainingKeys.season, queryFn: trainingApi.getSeason });
}

/** `planId` nul : pas de plan, rien à charger. */
export function usePlanSettings(planId: number | null) {
  return useQuery({
    queryKey: trainingKeys.settings(planId ?? 0),
    queryFn: () => trainingApi.getSettings(planId ?? 0),
    enabled: planId !== null,
    refetchOnWindowFocus: false,
  });
}

export function useSaveSettings(planId: number) {
  return useMutation({ mutationFn: (settings: PlanSettings) => trainingApi.saveSettings(planId, settings), onSuccess: useInvalidateTraining() });
}

export function useConvertPlan(planId: number) {
  return useMutation({ mutationFn: (restart: boolean) => trainingApi.convertPlan(planId, restart), onSuccess: useInvalidateTraining() });
}

export function useProposals() {
  return useQuery({ queryKey: trainingKeys.proposals, queryFn: trainingApi.getProposals });
}

export function useDecideProposals() {
  return useMutation({ mutationFn: trainingApi.decideProposals, onSuccess: useInvalidateTraining() });
}

export function useSpecial(monday: string) {
  return useQuery({ queryKey: trainingKeys.special(monday), queryFn: () => trainingApi.getSpecial(monday), retry: false, refetchOnWindowFocus: false });
}

/** Ce que deviendrait la semaine, pendant la saisie. `enabled` faux : rien ne manque encore. */
export function useSpecialPreview(monday: string, input: SpecialInput, enabled: boolean) {
  const settled = useDebounced(input, 350);
  return useQuery({
    queryKey: trainingKeys.specialPreview(monday, settled),
    queryFn: () => trainingApi.previewSpecial(monday, settled),
    enabled,
    placeholderData: keepPreviousData,
    retry: false,
    staleTime: 0,
    gcTime: 0,
  });
}

export function usePutSpecial(monday: string) {
  return useMutation({
    mutationFn: (input: SpecialInput & { signature: string }) => trainingApi.putSpecial(monday, input),
    onSuccess: useInvalidateTraining(),
  });
}

/** Aperçu de la fin de semaine recalculée : relu à chaque ouverture, jamais en tâche de fond. */
export function useRefreshPreview() {
  return useQuery({ queryKey: trainingKeys.refresh, queryFn: trainingApi.previewRefresh, retry: false, refetchOnWindowFocus: false, staleTime: 0, gcTime: 0 });
}

export function useApplyRefresh() {
  return useMutation({ mutationFn: (signature: string) => trainingApi.applyRefresh(signature), onSuccess: useInvalidateTraining() });
}

export function useDeleteSpecial(monday: string) {
  return useMutation({ mutationFn: () => trainingApi.deleteSpecial(monday), onSuccess: useInvalidateTraining() });
}
