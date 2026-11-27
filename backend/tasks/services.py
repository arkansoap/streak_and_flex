"""
Règles de la todo : urgence, case de la matrice d'Eisenhower, ce qui remonte aujourd'hui.

- urgente : pas faite, et soit forcée à la main, soit à faire dans les deux jours ou en
  retard ;
- la matrice croise importance (choisie) et urgence (déduite) : `do` (important et
  urgent), `plan` (important), `quick` (urgent seulement), `later` (ni l'un ni l'autre) ;
- une tâche rattachée à un contrat signé est importante par défaut : le contrat dit déjà
  que cela compte ;
- remonte sur la page Aujourd'hui : toute tâche non faite dont la date est aujourd'hui
  ou passée, ou dont l'urgence est forcée.
"""

from __future__ import annotations

from datetime import date, timedelta

from django.utils import timezone

from contracts.models import Contract

from .models import Task

URGENT_WITHIN_DAYS = 2
DO, PLAN, QUICK, LATER = "do", "plan", "quick", "later"


class TaskError(Exception):
    """Règle métier violée ; l'API la rend en 400 avec le message tel quel."""


def today() -> date:
    return timezone.localdate()


def is_urgent(task: Task, ref_day: date | None = None) -> bool:
    ref_day = ref_day or today()
    if task.done:
        return False
    limit = ref_day + timedelta(days=URGENT_WITHIN_DAYS)
    return task.urgent_flag or (task.due_date is not None and task.due_date <= limit)


def quadrant(task: Task, ref_day: date | None = None) -> str:
    """Case de la matrice d'Eisenhower."""
    urgent = is_urgent(task, ref_day)
    if task.important:
        return DO if urgent else PLAN
    return QUICK if urgent else LATER


def for_today(task: Task, ref_day: date | None = None) -> bool:
    ref_day = ref_day or today()
    if task.done:
        return False
    return task.urgent_flag or (task.due_date is not None and task.due_date <= ref_day)


def _contract(contract_id: int | None) -> Contract | None:
    if not contract_id:
        return None
    contract = Contract.objects.prefetch_related("attempts").filter(pk=contract_id).first()
    if contract is None:
        raise TaskError("Contrat introuvable.")
    return contract


def create_task(data: dict) -> Task:
    """Crée une tâche. `important` absent : vrai si elle sert un contrat signé."""
    title = data.get("title", "").strip()
    if not title:
        raise TaskError("Une tâche a un intitulé.")
    contract = _contract(data.get("contract_id"))
    important = data.get("important")
    if important is None:
        important = bool(contract and any(a.signed for a in contract.attempts.all()))
    return Task.objects.create(
        title=title,
        notes=data.get("notes", ""),
        contract=contract,
        important=important,
        urgent_flag=bool(data.get("urgent_flag", False)),
        due_date=data.get("due_date"),
        send_to_google=bool(data.get("send_to_google", False)),
    )


def update_task(task: Task, data: dict) -> Task:
    """Modifie une tâche. `done` coche ou rouvre ; `contract_id: null` détache du contrat."""
    if "title" in data:
        if not data["title"].strip():
            raise TaskError("Une tâche a un intitulé.")
        task.title = data["title"].strip()
    if "contract_id" in data:
        task.contract = _contract(data["contract_id"])
    for key in ("notes", "important", "urgent_flag", "due_date", "send_to_google"):
        if key in data:
            setattr(task, key, data[key])
    if "done" in data and data["done"] != task.done:
        task.done_at = timezone.now() if data["done"] else None
    task.save()
    return task


def delete_task(task: Task) -> None:
    """Supprime, ou met en attente de retrait si la tâche existe aussi chez Google."""
    if task.google_task_id:
        task.deleted_at = timezone.now()
        task.save()
    else:
        task.delete()
