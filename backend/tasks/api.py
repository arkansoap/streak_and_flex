"""
Routes /api/tasks. Les règles (urgence, matrice, ce qui remonte aujourd'hui) sont dans
`services` ; ici on charge, on délègue, on sérialise.
"""

from django.http import HttpRequest
from django.shortcuts import get_object_or_404
from ninja import Query, Router, Status

from streaks.schemas import Detail

from . import services
from .models import Task
from .schemas import TaskIn, TaskOut, TaskPatch

router = Router()

DONE_LIMIT = 100


def serialize(task: Task) -> dict:
    ref_day = services.today()
    return {
        "id": task.id,
        "title": task.title,
        "notes": task.notes,
        "contract": task.contract,
        "important": task.important,
        "urgent_flag": task.urgent_flag,
        "urgent": services.is_urgent(task, ref_day),
        "quadrant": services.quadrant(task, ref_day),
        "due_date": task.due_date,
        "days": (task.due_date - ref_day).days if task.due_date else None,
        "today": services.for_today(task, ref_day),
        "done": task.done,
        "done_at": task.done_at,
        "send_to_google": task.send_to_google,
        "in_google": bool(task.google_task_id),
        "needs_sync": task.needs_sync,
        "created_at": task.created_at,
    }


@router.get("", response=list[TaskOut], summary="Tâches ouvertes, ou les dernières terminées")
def list_tasks(
    request: HttpRequest, done: bool = Query(False), contract_id: int | None = Query(None)
):
    qs = Task.objects.filter(deleted_at__isnull=True).select_related("contract")
    if contract_id:
        qs = qs.filter(contract_id=contract_id)
    if done:
        qs = qs.filter(done_at__isnull=False).order_by("-done_at")[:DONE_LIMIT]
    else:
        qs = qs.filter(done_at__isnull=True)
    return [serialize(t) for t in qs]


@router.post("", response={201: TaskOut, 400: Detail}, summary="Crée une tâche")
def create_task(request: HttpRequest, payload: TaskIn):
    return Status(201, serialize(services.create_task(payload.dict())))


@router.patch(
    "/{task_id}",
    response={200: TaskOut, 400: Detail, 404: Detail},
    summary="Modifie, coche ou rouvre une tâche",
)
def update_task(request: HttpRequest, task_id: int, payload: TaskPatch):
    task = get_object_or_404(Task, pk=task_id, deleted_at__isnull=True)
    return serialize(services.update_task(task, payload.dict(exclude_unset=True)))


@router.delete("/{task_id}", response={204: None, 404: Detail}, summary="Supprime une tâche")
def delete_task(request: HttpRequest, task_id: int):
    services.delete_task(get_object_or_404(Task, pk=task_id, deleted_at__isnull=True))
    return Status(204, None)
