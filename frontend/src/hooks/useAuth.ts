/**
 * Hooks de la connexion. Toute l'app lit la même donnée en cache, `authKeys.me` : se
 * connecter, se déconnecter ou perdre sa session revient à écrire dans cette case.
 * (Équivalent Vue : un store `user` que les composants observent.)
 */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type { QueryClient } from "@tanstack/react-query";

import * as authApi from "../api/auth";
import { ApiError } from "../api/client";
import type { Me } from "../api/types";
import { authKeys } from "./keys";

const SIGNED_OUT: Me = { authenticated: false, username: "" };

/**
 * `staleTime: Infinity` : l'état ne se périme pas tout seul, seuls les événements ci-dessous
 * le changent. Le serveur profite de cet appel, fait à l'ouverture, pour prolonger la session.
 */
export function useMe() {
  return useQuery({ queryKey: authKeys.me, queryFn: authApi.getMe, staleTime: Infinity });
}

export function useLogin() {
  const client = useQueryClient();
  return useMutation({
    // Une mutation ne prend qu'un argument : on y met un objet, déstructuré ici.
    mutationFn: ({ username, password }: { username: string; password: string }) =>
      authApi.login(username, password),
    onSuccess: (me) => client.setQueryData(authKeys.me, me),
  });
}

export function useLogout() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: authApi.logout,
    onSuccess: () => {
      // L'ordre compte : on passe d'abord à l'écran de connexion, puis on vide le reste du
      // cache, pour que rien des données ne reste en mémoire sur un appareil partagé.
      client.setQueryData(authKeys.me, SIGNED_OUT);
      client.removeQueries({ predicate: (query) => query.queryKey[0] !== authKeys.me[0] });
    },
  });
}

/** Branché dans main.tsx sur toutes les requêtes : une 401 ramène à l'écran de connexion. */
export function signOutIfUnauthorized(client: QueryClient, error: unknown) {
  if (error instanceof ApiError && error.status === 401) client.setQueryData(authKeys.me, SIGNED_OUT);
}
