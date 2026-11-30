/**
 * Point d'entrée : monte React dans #root avec les deux « providers » dont dépendent
 * les composants : le routeur et le cache React Query.
 */

import { MutationCache, QueryCache, QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter } from "react-router-dom";

import { App } from "./App";
import { signOutIfUnauthorized } from "./hooks/useAuth";
import "./styles.css";

/**
 * `QueryCache` et `MutationCache` reçoivent les erreurs de toutes les lectures et de toutes
 * les écritures : un seul endroit pour réagir à une session expirée, plutôt que dans chaque
 * composant. (Équivalent Vue : un intercepteur axios.) La flèche lit `queryClient` au moment
 * de l'erreur, donc bien après sa création.
 */
const onError = (error: unknown) => signOutIfUnauthorized(queryClient, error);

const queryClient: QueryClient = new QueryClient({
  queryCache: new QueryCache({ onError }),
  mutationCache: new MutationCache({ onError }),
  defaultOptions: { queries: { staleTime: 10_000, retry: 1 } },
});

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <App />
      </BrowserRouter>
    </QueryClientProvider>
  </StrictMode>,
);
