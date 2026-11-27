/**
 * Appels à /api/contracts, un par route du backend (docs/API.md).
 *
 * Toutes les actions sur un contrat renvoient le contrat détaillé à jour : le hook
 * `useContractAction` s'en sert pour rafraîchir l'écran sans second appel.
 */

import { api } from "./client";
import type { AmendableTerms, Contract, ContractAlert, ContractDetail, ContractInput, ContractResult } from "./types";

const post = (path: string, json: unknown = {}) => api<ContractDetail>(`/contracts${path}`, { method: "POST", json });

export const listContracts = (archived = false) => api<Contract[]>(`/contracts?archived=${archived}`);
export const getContract = (id: number) => api<ContractDetail>(`/contracts/${id}`);
export const getContractAlerts = () => api<ContractAlert[]>("/contracts/today");

export const createContract = (input: ContractInput) => post("", input);
export const updateContract = (id: number, patch: Partial<ContractInput>) =>
  api<ContractDetail>(`/contracts/${id}`, { method: "PATCH", json: patch });
export const deleteContract = (id: number) => api<void>(`/contracts/${id}`, { method: "DELETE" });

export const signContract = (id: number, signature: string) => post(`/${id}/sign`, { signature });
export const amendContract = (id: number, reason: string, changes: Partial<AmendableTerms>) =>
  post(`/${id}/amendments`, { reason, ...changes });
export const assessContract = (id: number, result: ContractResult, text: string) => post(`/${id}/assessment`, { result, text });
export const relaunchContract = (id: number) => post(`/${id}/relaunch`);
export const archiveContract = (id: number, note: string) => post(`/${id}/archive`, { note });
export const unarchiveContract = (id: number) => post(`/${id}/unarchive`);
export const reviewContract = (id: number, next_review: string, note: string) => post(`/${id}/review`, { next_review, note });

export const addMilestone = (id: number, title: string, due_date: string | null) => post(`/${id}/milestones`, { title, due_date });
export const updateMilestone = (id: number, milestoneId: number, patch: { title?: string; due_date?: string | null; done?: boolean }) =>
  api<ContractDetail>(`/contracts/${id}/milestones/${milestoneId}`, { method: "PATCH", json: patch });
export const deleteMilestone = (id: number, milestoneId: number) =>
  api<ContractDetail>(`/contracts/${id}/milestones/${milestoneId}`, { method: "DELETE" });

export const addNote = (id: number, text: string) => post(`/${id}/journal`, { text });
export const deleteNote = (id: number, entryId: number) => api<ContractDetail>(`/contracts/${id}/journal/${entryId}`, { method: "DELETE" });

export const attachStreak = (id: number, streakId: number) => post(`/${id}/streaks/${streakId}`);
export const detachStreak = (id: number, streakId: number, reason: string) => post(`/${id}/streaks/${streakId}/detach`, { reason });
