/** Appels à /api/tasks (docs/API.md). */

import { api } from "./client";
import type { Task, TaskInput, TaskPatch } from "./types";

export function listTasks(done = false, contractId?: number) {
  const params = new URLSearchParams({ done: String(done) });
  if (contractId) params.set("contract_id", String(contractId));
  return api<Task[]>(`/tasks?${params}`);
}

export const createTask = (input: TaskInput) => api<Task>("/tasks", { method: "POST", json: input });
export const updateTask = (id: number, patch: TaskPatch) => api<Task>(`/tasks/${id}`, { method: "PATCH", json: patch });
export const deleteTask = (id: number) => api<void>(`/tasks/${id}`, { method: "DELETE" });
