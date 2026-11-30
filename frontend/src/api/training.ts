/** Appels à /api/training (docs/API.md). */

import { api } from "./client";
import type {
  PlanPatch,
  PlanPreview,
  SessionInput,
  SessionResult,
  TemplateInput,
  TrainingBrief,
  TrainingLibrary,
  TrainingPlan,
  TrainingPlanDetail,
  TrainingSession,
  TrainingToday,
} from "./types";

export const getDefaults = () => api<TrainingBrief>("/training/defaults");
export const preview = (brief: TrainingBrief) => api<PlanPreview>("/training/preview", { method: "POST", json: brief });
export const createPlan = (brief: TrainingBrief) => api<TrainingPlanDetail>("/training/plans", { method: "POST", json: brief });

export const getCurrent = () => api<{ plan: TrainingPlanDetail | null }>("/training/current");
export const getToday = () => api<TrainingToday>("/training/today");
export const listArchived = () => api<TrainingPlan[]>("/training/plans?archived=true");
export const getPlan = (id: number) => api<TrainingPlanDetail>(`/training/plans/${id}`);
export const updatePlan = (id: number, patch: PlanPatch) =>
  api<TrainingPlanDetail>(`/training/plans/${id}`, { method: "PATCH", json: patch });
export const deletePlan = (id: number) => api<void>(`/training/plans/${id}`, { method: "DELETE" });

export const addSession = (planId: number, input: SessionInput) =>
  api<TrainingSession>(`/training/plans/${planId}/sessions`, { method: "POST", json: input });
export const updateSession = (id: number, patch: Partial<SessionInput>) =>
  api<TrainingSession>(`/training/sessions/${id}`, { method: "PATCH", json: patch });
export const setResult = (id: number, result: SessionResult, note?: string) =>
  api<TrainingSession>(`/training/sessions/${id}/result`, { method: "POST", json: { result, note } });
export const deleteSession = (id: number) => api<void>(`/training/sessions/${id}`, { method: "DELETE" });

export const getLibrary = () => api<TrainingLibrary>("/training/templates");
export const saveTemplate = (id: number | null, input: TemplateInput) =>
  api<TemplateInput>(id ? `/training/templates/${id}` : "/training/templates", { method: id ? "PUT" : "POST", json: input });
export const deleteTemplate = (id: number) => api<void>(`/training/templates/${id}`, { method: "DELETE" });
