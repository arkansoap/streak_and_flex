/**
 * Hooks React Query de l'agenda. La synchronisation invalide aussi les streaks :
 * leurs champs `google_event_id` / `needs_sync` changent.
 *
 * Autorisation Google expirée : `/agenda/*` répond 409. On ne traite pas ce cas dans
 * chaque composant ; on invalide simplement l'état de connexion, qui revient avec
 * `reconnect_required: true`, et la page affiche d'elle-même le panneau « Se reconnecter ».
 * (Équivalent Vue : un seul `ref` d'état que tout le monde lit, plutôt qu'un `catch` par appel.)
 */

import type { QueryClient } from "@tanstack/react-query";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import * as agendaApi from "../api/agenda";
import { ApiError } from "../api/client";
import { keys as streakKeys } from "./useStreaks";

export const agendaKeys = {
  status: ["google", "status"] as const,
  range: (start: string, end: string) => ["agenda", start, end] as const,
};

/**
 * `error is ApiError` est un « type guard » : si la fonction renvoie true, TypeScript
 * sait dans la suite du code que `error` est une `ApiError` (et donc qu'il a un `.status`).
 */
function isReconnectRequired(error: unknown): error is ApiError {
  return error instanceof ApiError && error.status === 409;
}

function refreshStatusIfExpired(client: QueryClient, error: unknown) {
  if (isReconnectRequired(error)) client.invalidateQueries({ queryKey: agendaKeys.status });
}

export function useGoogleStatus() {
  return useQuery({ queryKey: agendaKeys.status, queryFn: agendaApi.getGoogleStatus });
}

export function useAgenda(start: string, end: string, enabled: boolean) {
  const client = useQueryClient();
  return useQuery({
    queryKey: agendaKeys.range(start, end),
    // `useQuery` n'a pas de `onError` (contrairement à `useMutation`) : on intercepte
    // l'erreur dans la fonction de requête, puis on la relance telle quelle.
    queryFn: async () => {
      try {
        return await agendaApi.getAgenda(start, end);
      } catch (error) {
        refreshStatusIfExpired(client, error);
        throw error;
      }
    },
    enabled,
    staleTime: 60_000,
    // Réessayer une autorisation expirée ne sert à rien ; les autres erreurs gardent un essai.
    retry: (failureCount, error) => !isReconnectRequired(error) && failureCount < 1,
  });
}

export function useSyncAgenda() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (force: boolean) => agendaApi.syncAgenda(force),
    onSuccess: () => {
      client.invalidateQueries({ queryKey: ["agenda"] });
      client.invalidateQueries({ queryKey: agendaKeys.status });
      client.invalidateQueries({ queryKey: streakKeys.all });
    },
    onError: (error) => refreshStatusIfExpired(client, error),
  });
}

export function useDisconnectGoogle() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: agendaApi.disconnectGoogle,
    onSuccess: () => {
      client.invalidateQueries({ queryKey: agendaKeys.status });
      client.invalidateQueries({ queryKey: streakKeys.all });
    },
  });
}

/** Demande l'URL d'autorisation à l'API puis y envoie le navigateur (Google reviendra sur /agenda). */
export async function startGoogleConnect() {
  const { url } = await agendaApi.getConnectUrl();
  window.location.href = url;
}
