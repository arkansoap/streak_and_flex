/**
 * Synchronisation automatique avec Google (agenda et tâches), pilotée par l'app.
 *
 * Trois déclencheurs, tous côté navigateur :
 * - un changement à pousser : l'état Google porte `pending_sync` (streaks et tâches dont
 *   Google n'a pas la dernière version). Dès qu'il passe au-dessus de zéro, on attend
 *   quelques secondes, puis on synchronise. Plusieurs changements rapprochés ne font
 *   qu'un seul appel : chacun relance le compte à rebours (un « debounce ») ;
 * - l'ouverture de l'app et le retour sur son onglet, si la dernière synchronisation date :
 *   c'est ce qui ramène une tâche cochée dans Google ;
 * - une vérification par minute tant que l'app est visible, pour la même raison.
 *
 * Le bouton Synchroniser reste et fait la même chose à la demande. Le serveur n'exécute
 * qu'une synchronisation à la fois (verrou dans agenda/services.py), donc un appel
 * automatique et un clic qui se croisent ne créent rien en double.
 *
 * Pour qui vient de Vue : `useEffect(fn, [a, b])` joue le rôle d'un `watch([a, b], fn)`.
 * La fonction renvoyée par l'effet est son nettoyage (`onCleanup`) : React l'appelle avant
 * de relancer l'effet et quand le composant disparaît. C'est là qu'on annule un minuteur.
 * `useRef` garde une valeur d'un rendu à l'autre sans provoquer de rendu quand elle change :
 * une variable d'instance, là où `useState` serait un `ref` réactif.
 */

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useCallback, useEffect, useRef } from "react";

import * as agendaApi from "../api/agenda";
import type { SyncResult } from "../api/types";
import { SYNC_MUTATION_KEY, invalidateAfterSync, refreshStatusIfExpired, useGoogleStatus } from "./useAgenda";

/** Attente après un changement, pour regrouper ceux qui se suivent. */
const DEBOUNCE_MS = 3_000;
/** Au-delà de cet âge, la dernière synchronisation est refaite pour relire Google. */
const STALE_MS = 5 * 60_000;
/** Fréquence de la vérification tant que l'app est visible. */
const TICK_MS = 60_000;
/** Pause après un échec, pour ne pas solliciter Google en boucle. */
const RETRY_MS = 2 * 60_000;

function hasErrors(summary: SyncResult): boolean {
  return summary.errors.length > 0 || (summary.tasks?.errors.length ?? 0) > 0;
}

export function useAutoSync() {
  const client = useQueryClient();
  const status = useGoogleStatus();
  const inFlight = useRef(false);
  const blockedUntil = useRef(0);

  const sync = useMutation({
    mutationKey: SYNC_MUTATION_KEY,
    mutationFn: () => agendaApi.syncAgenda(false),
    onSuccess: (summary) => {
      if (hasErrors(summary)) blockedUntil.current = Date.now() + RETRY_MS;
      invalidateAfterSync(client);
    },
    onError: (error) => {
      blockedUntil.current = Date.now() + RETRY_MS;
      refreshStatusIfExpired(client, error);
    },
    onSettled: () => {
      inFlight.current = false;
    },
  });

  const data = status.data;
  // Rien à faire tant que Google n'est pas connecté, ou si l'autorisation a expiré.
  const ready = Boolean(data?.configured && data.connected && !data.reconnect_required);
  const pending = data?.pending_sync ?? 0;
  const lastSyncAt = data?.last_sync_at ?? null;

  // Les minuteurs lisent ces valeurs plus tard : on les range dans un `ref` mis à jour à
  // chaque rendu, sinon ils garderaient celles du moment où ils ont été créés.
  const latest = useRef({ pending, lastSyncAt });
  useEffect(() => {
    latest.current = { pending, lastSyncAt };
  });

  // `mutate` est stable d'un rendu à l'autre : `start` ne change donc jamais, et les
  // effets qui en dépendent ne se relancent pas pour rien.
  const { mutate } = sync;
  const start = useCallback(() => {
    if (inFlight.current || Date.now() < blockedUntil.current) return;
    inFlight.current = true;
    mutate();
  }, [mutate]);

  // 1. Un changement attend d'être poussé : on synchronise après un court délai.
  useEffect(() => {
    if (!ready || pending === 0) return;
    const timer = window.setTimeout(start, DEBOUNCE_MS);
    return () => window.clearTimeout(timer);
  }, [ready, pending, start]);

  // 2. À l'ouverture, au retour sur l'onglet, puis chaque minute : on resynchronise si la
  //    dernière fois date, ou s'il reste quelque chose à pousser après un échec.
  useEffect(() => {
    if (!ready) return;
    const check = () => {
      if (document.visibilityState !== "visible") return;
      const { pending: left, lastSyncAt: last } = latest.current;
      const stale = last === null || Date.now() - new Date(last).getTime() > STALE_MS;
      if (stale || left > 0) start();
    };
    check();
    const timer = window.setInterval(check, TICK_MS);
    document.addEventListener("visibilitychange", check);
    window.addEventListener("focus", check);
    return () => {
      window.clearInterval(timer);
      document.removeEventListener("visibilitychange", check);
      window.removeEventListener("focus", check);
    };
  }, [ready, start]);

  const failed = sync.isError || (sync.data !== undefined && hasErrors(sync.data));
  return { syncing: sync.isPending, failed: ready && failed };
}
