/** Appels à /api/training (docs/API.md). */

import { api } from "./client";
import type {
  BankSport,
  Benchmarks,
  Block,
  GarminExercises,
  ImportDraft,
  PlanPatch,
  PlanPreview,
  PlanSettings,
  Proposal,
  ProposalChoice,
  Race,
  RaceInput,
  RaceList,
  RacePreview,
  SeasonWeek,
  SessionInput,
  SessionPreview,
  SessionResult,
  SessionRole,
  SessionTemplate,
  SpecialInput,
  SpecialPreview,
  SpecialWeek,
  WeekRefresh,
  SwapOption,
  TemplateInput,
  TrainingBrief,
  TrainingLibrary,
  TrainingPlan,
  TrainingPlanDetail,
  TrainingSession,
  TrainingToday,
  Watch,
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

export const getOptions = (id: number) => api<SwapOption[]>(`/training/sessions/${id}/options`);
/** Sans clé, le serveur propose une autre séance équivalente. */
export const swapSession = (id: number, key: string | null) =>
  api<TrainingSession>(`/training/sessions/${id}/swap`, { method: "POST", json: { key } });
export const getSessionTemplate = (id: number) => api<TemplateInput>(`/training/sessions/${id}/template`);
export const getSessionWatch = (id: number) => api<Watch>(`/training/sessions/${id}/watch`);
export const previewSession = (id: number, input: { role: SessionRole; blocks: Block[] }) =>
  api<SessionPreview>(`/training/sessions/${id}/preview`, { method: "POST", json: input });
export const getGarminExercises = () => api<GarminExercises>("/training/garmin-exercises");

export const getLibrary = () => api<TrainingLibrary>("/training/templates");
export const saveTemplate = (key: string | null, input: TemplateInput) =>
  api<SessionTemplate>(key ? `/training/templates/${key}` : "/training/templates", { method: key ? "PUT" : "POST", json: input });
export const flagTemplate = (key: string, flags: Partial<Pick<SessionTemplate, "usage" | "favorite">>) =>
  api<SessionTemplate>(`/training/templates/${key}`, { method: "PATCH", json: flags });
export const deleteTemplate = (key: string) => api<void>(`/training/templates/${key}`, { method: "DELETE" });
export const previewTemplate = (input: TemplateInput) => api<SessionTemplate>("/training/templates/preview", { method: "POST", json: input });
export const previewImport = (input: { text: string; sport: BankSport | ""; per_line: boolean }) =>
  api<ImportDraft[]>("/training/templates/import/preview", { method: "POST", json: input });
export const importTemplates = (templates: TemplateInput[]) =>
  api<SessionTemplate[]>("/training/templates/import", { method: "POST", json: { templates } });
export const saveBenchmarks = (input: Benchmarks) => api<Benchmarks>("/training/benchmarks", { method: "PUT", json: input });

export const getRaces = () => api<RaceList>("/training/races");
export const saveRace = (id: number | null, input: RaceInput) =>
  api<Race>(id ? `/training/races/${id}` : "/training/races", { method: id ? "PUT" : "POST", json: input });
export const deleteRace = (id: number) => api<void>(`/training/races/${id}`, { method: "DELETE" });
export const previewRace = (id: number | null, input: RaceInput) =>
  api<RacePreview>(`/training/races/preview${id ? `?race_id=${id}` : ""}`, { method: "POST", json: input });

export const getSeason = () => api<{ weeks: SeasonWeek[] }>("/training/season");
export const getSettings = (planId: number) => api<PlanSettings>(`/training/plans/${planId}/settings`);
export const saveSettings = (planId: number, settings: PlanSettings) =>
  api<PlanSettings>(`/training/plans/${planId}/settings`, { method: "PUT", json: settings });
export const convertPlan = (planId: number, restart: boolean) =>
  api<TrainingPlanDetail>(`/training/plans/${planId}/convert`, { method: "POST", json: { restart } });

export const getProposals = () => api<{ proposals: Proposal[] }>("/training/proposals");
export const decideProposals = (choices: ProposalChoice[]) =>
  api<{ proposals: Proposal[] }>("/training/proposals", { method: "POST", json: { choices } });

export const getSpecial = (monday: string) => api<SpecialWeek>(`/training/special/${monday}`);
export const previewSpecial = (monday: string, input: SpecialInput) =>
  api<SpecialPreview>(`/training/special/${monday}/preview`, { method: "POST", json: input });
export const putSpecial = (monday: string, input: SpecialInput & { signature: string }) =>
  api<SpecialWeek>(`/training/special/${monday}`, { method: "PUT", json: input });
export const deleteSpecial = (monday: string) => api<void>(`/training/special/${monday}`, { method: "DELETE" });
export const previewRefresh = () => api<WeekRefresh>("/training/week/refresh");
export const applyRefresh = (signature: string) => api<void>("/training/week/refresh", { method: "POST", json: { signature } });
