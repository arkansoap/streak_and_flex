/**
 * Hooks React Query de la todo.
 *
 * Une seule clé racine, ["tasks"] : la liste ouverte, la liste terminée et celle d'un
 * contrat en dérivent, et toute écriture les invalide toutes d'un coup. L'état Google est
 * invalidé aussi, parce que son compteur « à synchroniser » compte les tâches.
 */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import * as tasksApi from "../api/tasks";
import type { TaskInput, TaskPatch } from "../api/types";
import { agendaKeys, taskKeys } from "./keys";

export { taskKeys };


interface Filter {
  done?: boolean;
  contractId?: number;
  enabled?: boolean;
}

export function useTasks({ done = false, contractId, enabled = true }: Filter = {}) {
  return useQuery({ queryKey: taskKeys.list(done, contractId), queryFn: () => tasksApi.listTasks(done, contractId), enabled });
}

function useInvalidateTasks() {
  const client = useQueryClient();
  return () => {
    client.invalidateQueries({ queryKey: taskKeys.all });
    client.invalidateQueries({ queryKey: agendaKeys.status });
  };
}

export function useCreateTask() {
  return useMutation({ mutationFn: (input: TaskInput) => tasksApi.createTask(input), onSuccess: useInvalidateTasks() });
}

export function useUpdateTask() {
  return useMutation({
    mutationFn: ({ id, patch }: { id: number; patch: TaskPatch }) => tasksApi.updateTask(id, patch),
    onSuccess: useInvalidateTasks(),
  });
}

export function useDeleteTask() {
  return useMutation({ mutationFn: (id: number) => tasksApi.deleteTask(id), onSuccess: useInvalidateTasks() });
}
