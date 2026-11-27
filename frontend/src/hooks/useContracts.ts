/**
 * Hooks React Query des contrats.
 *
 * Les lectures suivent le même schéma que les streaks (une clé par ressource). Pour les
 * écritures, un seul hook générique, `useContractAction` : toutes les actions du backend
 * (signer, avenant, bilan, jalon, note…) renvoient le contrat détaillé, donc elles se
 * terminent toutes de la même façon : on range ce contrat dans le cache, puis on
 * invalide les listes qui en dépendent.
 */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import * as contractsApi from "../api/contracts";
import type { ContractDetail } from "../api/types";
import { contractKeys, streakKeys } from "./keys";

export { contractKeys };


export function useContracts(archived = false) {
  return useQuery({ queryKey: contractKeys.list(archived), queryFn: () => contractsApi.listContracts(archived) });
}

export function useContract(id: number | null) {
  return useQuery({ queryKey: contractKeys.one(id ?? 0), queryFn: () => contractsApi.getContract(id ?? 0), enabled: id !== null });
}

export function useContractAlerts() {
  return useQuery({ queryKey: contractKeys.alerts, queryFn: contractsApi.getContractAlerts });
}

/**
 * Enveloppe une action qui renvoie un `ContractDetail`.
 *
 * `<V>` est un paramètre de type (un « générique ») : le type des variables de l'action,
 * déduit de la fonction passée. `useContractAction((s: string) => sign(id, s))` donne une
 * mutation dont `mutate` attend une string ; TypeScript refuse tout autre argument.
 * `V = void` : valeur par défaut pour les actions sans argument (`relaunch.mutate()`).
 *
 * Les streaks sont invalidés aussi : rattacher ou retirer un engagement change leur carte.
 */
export function useContractAction<V = void>(action: (variables: V) => Promise<ContractDetail>) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: action,
    onSuccess: (detail) => {
      client.setQueryData(contractKeys.one(detail.id), detail);
      client.invalidateQueries({ queryKey: contractKeys.all });
      client.invalidateQueries({ queryKey: streakKeys.all });
    },
  });
}

export function useDeleteContract() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (id: number) => contractsApi.deleteContract(id),
    onSuccess: () => client.invalidateQueries({ queryKey: contractKeys.all }),
  });
}
