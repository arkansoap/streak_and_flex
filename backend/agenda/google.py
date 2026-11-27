"""
Client minimal des API Google Calendar (v3) et Google Tasks (v1), OAuth 2 + REST, sans
SDK Google.

Pourquoi à la main : on n'utilise qu'une quinzaine d'appels, le client officiel tire
des dizaines de dépendances, et un client maison se teste avec `httpx.MockTransport`.

Documentation : https://developers.google.com/calendar/api/v3/reference
et https://developers.google.com/tasks/reference/rest
"""

from __future__ import annotations

from datetime import timedelta
from typing import Any
from urllib.parse import urlencode

import httpx
from django.conf import settings
from django.utils import timezone

from .models import TASKS_SCOPE, GoogleAccount

AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
API_URL = "https://www.googleapis.com/calendar/v3"
TASKS_URL = "https://tasks.googleapis.com/tasks/v1"
SCOPES = ("https://www.googleapis.com/auth/calendar", TASKS_SCOPE)


RECONNECT_MESSAGE = (
    "Google n'accepte plus l'autorisation donnée à l'app (expirée ou révoquée) : "
    "reconnecte le compte Google."
)


class GoogleError(Exception):
    """Erreur renvoyée par Google ou configuration manquante ; l'API la rend en 502/400."""


class TokenRefused(GoogleError):
    """Refus du point de jeton OAuth ; `code` est le champ `error` de la réponse.

    Le code distingue ce qui est définitif (`invalid_grant` : le jeton présenté est mort)
    de ce qui relève de la configuration (`invalid_client`, `redirect_uri_mismatch`…).
    """

    def __init__(self, message: str, code: str = ""):
        super().__init__(message)
        self.code = code


class ReconnectRequired(GoogleError):
    """Le refresh_token n'est plus accepté : seul un nouveau passage par l'écran Google répare.

    Cas typiques : app OAuth restée en mode « Test » (jetons valables sept jours), accès
    retiré dans le compte Google, jeton inutilisé pendant six mois. L'API la rend en 409.
    """


def is_configured() -> bool:
    return bool(settings.GOOGLE_CLIENT_ID and settings.GOOGLE_CLIENT_SECRET)


def authorization_url(state: str) -> str:
    """URL vers laquelle envoyer le navigateur pour autoriser l'app.

    `access_type=offline` + `prompt=consent` garantissent un refresh_token, y compris
    si l'utilisateur a déjà autorisé l'app une fois.
    """
    if not is_configured():
        raise GoogleError(
            "GOOGLE_CLIENT_ID / GOOGLE_CLIENT_SECRET ne sont pas renseignés dans .env."
        )
    params = {
        "client_id": settings.GOOGLE_CLIENT_ID,
        "redirect_uri": settings.GOOGLE_REDIRECT_URI,
        "response_type": "code",
        "scope": " ".join(SCOPES),
        "access_type": "offline",
        "prompt": "consent",
        "state": state,
    }
    return f"{AUTH_URL}?{urlencode(params)}"


def _token_request(data: dict[str, str], transport: httpx.BaseTransport | None = None) -> dict:
    with httpx.Client(transport=transport, timeout=15) as client:
        response = client.post(
            TOKEN_URL,
            data={
                **data,
                "client_id": settings.GOOGLE_CLIENT_ID,
                "client_secret": settings.GOOGLE_CLIENT_SECRET,
            },
        )
    if response.status_code != 200:
        try:
            body = response.json()
        except ValueError:
            body = None
        code = body.get("error", "") if isinstance(body, dict) else ""
        raise TokenRefused(f"Échange de jeton refusé par Google : {response.text[:200]}", code)
    return response.json()


def exchange_code(code: str, transport: httpx.BaseTransport | None = None) -> dict:
    """Code d'autorisation → jetons. Renvoie la réponse brute de Google."""
    return _token_request(
        {
            "code": code,
            "redirect_uri": settings.GOOGLE_REDIRECT_URI,
            "grant_type": "authorization_code",
        },
        transport,
    )


class CalendarClient:
    """Appels REST authentifiés pour un compte, avec rafraîchissement automatique du jeton."""

    def __init__(self, account: GoogleAccount, transport: httpx.BaseTransport | None = None):
        self.account = account
        self.transport = transport

    def _ensure_token(self) -> str:
        """Jeton d'accès valide, rafraîchi au besoin.

        Un refus `invalid_grant` est définitif : on le mémorise sur le compte
        (`reconnect_required`) pour ne plus solliciter Google à chaque affichage et pour
        que l'interface propose la reconnexion.
        """
        acc = self.account
        if acc.reconnect_required:
            raise ReconnectRequired(RECONNECT_MESSAGE)
        margin = timezone.now() + timedelta(seconds=60)
        if (
            acc.access_token
            and acc.access_token_expires_at
            and acc.access_token_expires_at > margin
        ):
            return acc.access_token
        try:
            data = _token_request(
                {"refresh_token": acc.refresh_token, "grant_type": "refresh_token"}, self.transport
            )
        except TokenRefused as exc:
            if exc.code != "invalid_grant":
                raise
            acc.reconnect_required = True
            acc.save(update_fields=["reconnect_required"])
            raise ReconnectRequired(RECONNECT_MESSAGE) from exc
        acc.access_token = data["access_token"]
        acc.access_token_expires_at = timezone.now() + timedelta(
            seconds=int(data.get("expires_in", 3600))
        )
        acc.save(update_fields=["access_token", "access_token_expires_at"])
        return acc.access_token

    def _send(self, method: str, url: str, **kwargs: Any) -> httpx.Response:
        token = self._ensure_token()
        with httpx.Client(transport=self.transport, timeout=20) as client:
            return client.request(
                method, url, headers={"Authorization": f"Bearer {token}"}, **kwargs
            )

    def request(self, method: str, path: str, base: str = API_URL, **kwargs: Any) -> dict:
        """Appel REST ; un 401 fait jeter le jeton d'accès et retenter une fois.

        Un accès retiré côté Google invalide le jeton d'accès avant son heure : le
        second essai passe par le rafraîchissement, qui tranche (nouveau jeton ou
        `ReconnectRequired`). `base` choisit l'API : agenda par défaut, ou `TASKS_URL`.
        """
        url = f"{base}{path}"
        response = self._send(method, url, **kwargs)
        if response.status_code == 401:
            self.account.access_token = ""
            response = self._send(method, url, **kwargs)
        if response.status_code == 404:
            raise NotFound(path)
        if response.status_code >= 400:
            raise GoogleError(
                f"Google a répondu {response.status_code} sur {method} {path} : "
                f"{response.text[:200]}"
            )
        if response.status_code == 204 or not response.content:
            return {}
        return response.json()

    def list_calendars(self) -> list[dict]:
        return self.request("GET", "/users/me/calendarList", params={"maxResults": 250}).get(
            "items", []
        )

    def primary_calendar(self) -> dict:
        return self.request("GET", "/calendars/primary")

    def create_calendar(self, summary: str) -> dict:
        return self.request(
            "POST", "/calendars", json={"summary": summary, "timeZone": settings.TIME_ZONE}
        )

    def list_events(self, calendar_id: str, time_min: str, time_max: str) -> list[dict]:
        """Occurrences (événements récurrents dépliés) entre deux instants RFC 3339."""
        items: list[dict] = []
        params: dict[str, Any] = {
            "timeMin": time_min,
            "timeMax": time_max,
            "singleEvents": "true",
            "orderBy": "startTime",
            "maxResults": 250,
        }
        while True:
            page = self.request("GET", f"/calendars/{calendar_id}/events", params=params)
            items.extend(page.get("items", []))
            token = page.get("nextPageToken")
            if not token:
                return items
            params["pageToken"] = token

    def insert_event(self, calendar_id: str, body: dict) -> dict:
        return self.request("POST", f"/calendars/{calendar_id}/events", json=body)

    def update_event(self, calendar_id: str, event_id: str, body: dict) -> dict:
        return self.request("PUT", f"/calendars/{calendar_id}/events/{event_id}", json=body)

    def delete_event(self, calendar_id: str, event_id: str) -> None:
        self.request("DELETE", f"/calendars/{calendar_id}/events/{event_id}")

    # --- Google Tasks ---------------------------------------------------------------

    def list_tasklists(self) -> list[dict]:
        return self.request(
            "GET", "/users/@me/lists", base=TASKS_URL, params={"maxResults": 100}
        ).get("items", [])

    def create_tasklist(self, title: str) -> dict:
        return self.request("POST", "/users/@me/lists", base=TASKS_URL, json={"title": title})

    def list_tasks(self, tasklist_id: str) -> list[dict]:
        """Toutes les tâches de la liste, terminées comprises. `showHidden` : les tâches
        cochées dans les applications Google sont « cachées », sans lui on ne les verrait plus."""
        items: list[dict] = []
        params: dict[str, Any] = {
            "showCompleted": "true",
            "showHidden": "true",
            "maxResults": 100,
        }
        while True:
            page = self.request("GET", f"/lists/{tasklist_id}/tasks", base=TASKS_URL, params=params)
            items.extend(page.get("items", []))
            token = page.get("nextPageToken")
            if not token:
                return items
            params["pageToken"] = token

    def insert_task(self, tasklist_id: str, body: dict) -> dict:
        return self.request("POST", f"/lists/{tasklist_id}/tasks", base=TASKS_URL, json=body)

    def patch_task(self, tasklist_id: str, task_id: str, body: dict) -> dict:
        return self.request(
            "PATCH", f"/lists/{tasklist_id}/tasks/{task_id}", base=TASKS_URL, json=body
        )

    def delete_task(self, tasklist_id: str, task_id: str) -> None:
        self.request("DELETE", f"/lists/{tasklist_id}/tasks/{task_id}", base=TASKS_URL)


class NotFound(GoogleError):
    """Ressource absente côté Google (calendrier ou événement supprimé à la main)."""
