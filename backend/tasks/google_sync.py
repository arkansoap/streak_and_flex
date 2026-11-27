"""
Synchronisation des tâches avec Google Tasks, dans une liste dédiée.

L'app est la référence : intitulé, notes et date partent d'ici et écrasent ce qui
aurait été modifié chez Google. Seule la coche circule dans les deux sens : une tâche
cochée (ou rouverte) dans Google est reprise ici, sauf si elle a été modifiée dans l'app
depuis la dernière synchronisation, auquel cas l'app l'emporte.

Google ne garde que le jour d'une tâche, jamais l'heure : `due` part à minuit UTC.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime

from django.conf import settings
from django.utils import timezone

from agenda.google import CalendarClient, GoogleError, NotFound, ReconnectRequired

from .models import Task

COMPLETED, NEEDS_ACTION = "completed", "needsAction"


@dataclass
class TaskSyncResult:
    pushed: int = 0
    removed: int = 0
    checked: int = 0
    errors: list[str] = field(default_factory=list)

    def as_dict(self) -> dict:
        return {
            "pushed": self.pushed,
            "removed": self.removed,
            "checked": self.checked,
            "errors": self.errors,
        }


def ensure_tasklist(client: CalendarClient) -> str:
    """Identifiant de la liste dédiée, créée si elle n'existe pas (ou plus)."""
    account = client.account
    name = settings.GOOGLE_CALENDAR_NAME
    lists = client.list_tasklists()
    if account.tasklist_id and any(item["id"] == account.tasklist_id for item in lists):
        return account.tasklist_id
    existing = next((item for item in lists if item.get("title") == name), None)
    tasklist_id = existing["id"] if existing else client.create_tasklist(name)["id"]
    account.tasklist_id = tasklist_id
    account.save(update_fields=["tasklist_id"])
    return tasklist_id


def task_body(task: Task) -> dict:
    """La tâche telle que Google la reçoit. Les champs à `None` sont effacés côté Google."""
    notes = [task.notes] if task.notes else []
    if task.contract:
        notes.append(f"Contrat : {task.contract.title}")
    notes.append(f"{settings.APP_URL}/taches")
    return {
        "title": task.title,
        "notes": "\n\n".join(notes),
        "due": f"{task.due_date.isoformat()}T00:00:00.000Z" if task.due_date else None,
        "status": COMPLETED if task.done else NEEDS_ACTION,
        "completed": task.done_at.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%S.000Z")
        if task.done_at
        else None,
    }


def _remote_done_at(remote: dict) -> datetime:
    try:
        return datetime.fromisoformat(remote["completed"].replace("Z", "+00:00"))
    except (KeyError, ValueError):
        return timezone.now()


def sync_tasks(client: CalendarClient) -> TaskSyncResult:
    """Aligne la liste Google sur les tâches marquées « à envoyer ».

    - à envoyer, inconnue de Google (ou supprimée là-bas) → création ;
    - modifiée dans l'app depuis la dernière synchro → mise à jour ;
    - inchangée dans l'app mais cochée ou rouverte dans Google → la coche est reprise ;
    - plus à envoyer, ou supprimée dans l'app → retirée de Google.
    Les erreurs sont isolées par tâche, sauf `ReconnectRequired` qui arrête tout.
    """
    result = TaskSyncResult()
    tasklist_id = ensure_tasklist(client)
    remote = {item["id"]: item for item in client.list_tasks(tasklist_id)}
    now = timezone.now()
    concerned = Task.objects.select_related("contract").filter(send_to_google=True)
    concerned |= Task.objects.select_related("contract").exclude(google_task_id="")
    for task in concerned.distinct():
        try:
            if not task.send_to_google or task.deleted_at:
                if task.google_task_id:
                    try:
                        client.delete_task(tasklist_id, task.google_task_id)
                    except NotFound:
                        pass
                    result.removed += 1
                if task.deleted_at:
                    task.delete()
                else:
                    Task.objects.filter(pk=task.pk).update(google_task_id="", google_synced_at=None)
                continue

            known = remote.get(task.google_task_id) if task.google_task_id else None
            if known is None:
                task.google_task_id = client.insert_task(tasklist_id, task_body(task))["id"]
                result.pushed += 1
            elif task.needs_sync:
                client.patch_task(tasklist_id, task.google_task_id, task_body(task))
                result.pushed += 1
            elif (known.get("status") == COMPLETED) != task.done:
                done_at = _remote_done_at(known) if known.get("status") == COMPLETED else None
                Task.objects.filter(pk=task.pk).update(done_at=done_at)
                result.checked += 1
            else:
                continue
            # `update()` n'actualise pas `updated_at` : la tâche reste « à jour » après la synchro.
            Task.objects.filter(pk=task.pk).update(
                google_task_id=task.google_task_id, google_synced_at=now
            )
        except ReconnectRequired:
            raise
        except GoogleError as exc:
            result.errors.append(f"{task.title} : {exc}")
    return result
