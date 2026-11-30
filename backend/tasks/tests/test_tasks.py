"""Tests de la todo : urgence et matrice, lien au contrat, API, synchro Google Tasks."""

from datetime import date, timedelta

import httpx
import pytest
from django.utils import timezone

from agenda import google
from agenda import services as agenda_services
from agenda.models import TASKS_SCOPE, GoogleAccount
from config.api import api
from config.testing import LoggedInClient
from contracts import services as contract_services
from contracts.models import Kind
from tasks import services
from tasks.google_sync import sync_tasks, task_body
from tasks.models import Task
from tasks.services import TaskError

D0 = date(2026, 11, 16)
client = LoggedInClient(api)


def make(title="Acheter des chaussures", **over) -> Task:
    return services.create_task({"title": title} | over)


@pytest.mark.django_db
def test_urgency_comes_from_the_date_or_the_flag():
    assert services.is_urgent(make(), D0) is False
    assert services.is_urgent(make(due_date=D0 + timedelta(days=3)), D0) is False
    assert services.is_urgent(make(due_date=D0 + timedelta(days=2)), D0) is True
    assert services.is_urgent(make(due_date=D0 - timedelta(days=5)), D0) is True
    assert services.is_urgent(make(urgent_flag=True), D0) is True
    done = make(due_date=D0)
    services.update_task(done, {"done": True})
    assert services.is_urgent(done, D0) is False


@pytest.mark.django_db
def test_quadrants_cross_importance_and_urgency():
    soon = D0 + timedelta(days=1)
    assert services.quadrant(make(important=True, due_date=soon), D0) == "do"
    assert services.quadrant(make(important=True), D0) == "plan"
    assert services.quadrant(make(due_date=soon), D0) == "quick"
    assert services.quadrant(make(), D0) == "later"


@pytest.mark.django_db
def test_today_shows_due_overdue_and_forced_tasks():
    assert services.for_today(make(due_date=D0), D0) is True
    assert services.for_today(make(due_date=D0 - timedelta(days=1)), D0) is True
    assert services.for_today(make(due_date=D0 + timedelta(days=1)), D0) is False
    assert services.for_today(make(urgent_flag=True), D0) is True
    assert services.for_today(make(), D0) is False


@pytest.mark.django_db
def test_task_of_a_signed_contract_is_important_by_default():
    contract = contract_services.create_contract(
        {
            "kind": Kind.SEASONAL,
            "title": "Hiver studieux",
            "why": "Avancer.",
            "objective": "Deux heures par semaine.",
            "end_date": contract_services.today() + timedelta(days=60),
        }
    )
    assert make(contract_id=contract.id).important is False  # brouillon : rien n'engage
    contract_services.sign(contract, "Thibault")
    assert make(contract_id=contract.id).important is True
    assert make(contract_id=contract.id, important=False).important is False
    with pytest.raises(TaskError, match="introuvable"):
        make(contract_id=999)
    with pytest.raises(TaskError, match="intitulé"):
        make(title="   ")


@pytest.mark.django_db
def test_api_create_list_check_and_delete():
    today = services.today().isoformat()
    r = client.post("/tasks", json={"title": "Appeler le club", "due_date": today})
    assert r.status_code == 201, r.json()
    body = r.json()
    assert body["quadrant"] == "quick" and body["today"] is True and body["days"] == 0
    task_id = body["id"]
    client.post("/tasks", json={"title": "Un jour, peut-être"})

    assert [t["title"] for t in client.get("/tasks").json()] == [
        "Appeler le club",
        "Un jour, peut-être",
    ]
    r = client.patch(f"/tasks/{task_id}", json={"done": True})
    assert r.json()["done"] is True and r.json()["urgent"] is False
    assert [t["title"] for t in client.get("/tasks").json()] == ["Un jour, peut-être"]
    assert [t["title"] for t in client.get("/tasks?done=true").json()] == ["Appeler le club"]
    assert client.patch(f"/tasks/{task_id}", json={"due_date": None}).json()["due_date"] is None

    assert client.delete(f"/tasks/{task_id}").status_code == 204
    assert client.get("/tasks?done=true").json() == []
    assert client.post("/tasks", json={"title": " "}).status_code == 400
    assert client.patch("/tasks/999", json={"done": True}).status_code == 404


class FakeTasksClient:
    """Double du client Google : une liste dédiée et ses tâches, en mémoire."""

    def __init__(self, account):
        self.account = account
        self.remote: dict[str, dict] = {}
        self.calls: list[tuple] = []

    def list_tasklists(self):
        return [{"id": "list-1", "title": "flex_and_streak"}]

    def create_tasklist(self, title):
        return {"id": "list-new"}

    def list_tasks(self, tasklist_id):
        return list(self.remote.values())

    def insert_task(self, tasklist_id, body):
        task_id = f"g-{len(self.remote) + 1}"
        self.remote[task_id] = {"id": task_id, **body}
        self.calls.append(("insert", body["title"]))
        return self.remote[task_id]

    def patch_task(self, tasklist_id, task_id, body):
        self.remote[task_id] |= body
        self.calls.append(("patch", body["title"]))
        return self.remote[task_id]

    def delete_task(self, tasklist_id, task_id):
        if task_id not in self.remote:
            raise google.NotFound(task_id)
        del self.remote[task_id]
        self.calls.append(("delete", task_id))


@pytest.mark.django_db
def test_task_body_keeps_only_the_day():
    task = make(notes="Pointure 44", due_date=D0)
    body = task_body(task)
    assert body["due"] == "2026-11-16T00:00:00.000Z"
    assert body["status"] == "needsAction" and body["completed"] is None
    assert body["notes"].startswith("Pointure 44")


@pytest.mark.django_db
def test_google_sync_pushes_updates_removes_and_reads_the_check_back():
    account = GoogleAccount.objects.create(email="a@b.c", refresh_token="r", scopes=TASKS_SCOPE)
    fake = FakeTasksClient(account)
    sent = make("Envoyée", send_to_google=True)
    make("Locale")
    assert sent.needs_sync is True

    result = sync_tasks(fake)
    assert (result.pushed, result.removed, result.checked) == (1, 0, 0)
    account.refresh_from_db()
    sent.refresh_from_db()
    assert account.tasklist_id == "list-1" and sent.google_task_id == "g-1"
    assert sent.needs_sync is False
    assert sync_tasks(fake).as_dict() == {"pushed": 0, "removed": 0, "checked": 0, "errors": []}

    # Cochée dans Google, pas touchée dans l'app : la coche est reprise.
    fake.remote["g-1"] |= {"status": "completed", "completed": "2026-11-20T08:00:00.000Z"}
    assert sync_tasks(fake).checked == 1
    sent.refresh_from_db()
    assert sent.done and sent.done_at.day == 20

    # Rouverte et renommée dans l'app : l'app l'emporte et pousse sa version.
    services.update_task(sent, {"done": False, "title": "Renommée"})
    assert sync_tasks(fake).pushed == 1
    assert fake.remote["g-1"]["status"] == "needsAction"
    assert fake.remote["g-1"]["title"] == "Renommée"

    # Supprimée chez Google : recréée, l'app reste la référence.
    fake.remote.clear()
    assert sync_tasks(fake).pushed == 1

    # Supprimée dans l'app : en attente, puis retirée de Google et de la base.
    sent.refresh_from_db()
    services.delete_task(sent)
    assert Task.objects.filter(pk=sent.pk, deleted_at__isnull=False).exists()
    assert client.get("/tasks").json()[0]["title"] == "Locale"
    assert sync_tasks(fake).removed == 1
    assert fake.remote == {} and not Task.objects.filter(pk=sent.pk).exists()


class FakeGoogleClient(FakeTasksClient):
    """Le même, avec ce qu'il faut de l'agenda pour une synchronisation complète."""

    def list_calendars(self):
        return [{"id": "cal-1", "summary": "flex_and_streak"}]


@pytest.mark.django_db
def test_sync_all_covers_streaks_and_tasks_and_can_run_again():
    account = GoogleAccount.objects.create(email="a@b.c", refresh_token="r", scopes=TASKS_SCOPE)
    fake = FakeGoogleClient(account)
    make("Envoyée", send_to_google=True)

    summary = agenda_services.sync_all(fake)
    assert summary["tasks"] == {"pushed": 1, "removed": 0, "checked": 0, "errors": []}
    assert summary["created"] == 0 and summary["errors"] == []
    account.refresh_from_db()
    assert account.last_sync_at is not None and account.last_sync_summary["tasks"]["pushed"] == 1

    # Un second passage (déclenchement automatique) retrouve le verrou libre et n'a rien à faire.
    assert agenda_services.sync_all(fake)["tasks"]["pushed"] == 0

    account.scopes = ""
    account.save()
    assert agenda_services.sync_all(fake)["tasks"] is None


@pytest.mark.django_db
def test_status_reports_tasks_permission_and_pending(settings):
    settings.GOOGLE_CLIENT_ID, settings.GOOGLE_CLIENT_SECRET = "id", "secret"
    account = GoogleAccount.objects.create(email="a@b.c", refresh_token="r", scopes="calendar")
    make("À envoyer", send_to_google=True)
    status = client.get("/google/status").json()
    assert status["tasks_enabled"] is False and status["pending_sync"] == 0
    account.scopes = f"https://www.googleapis.com/auth/calendar {TASKS_SCOPE}"
    account.save()
    status = client.get("/google/status").json()
    assert status["tasks_enabled"] is True and status["pending_sync"] == 1
    assert TASKS_SCOPE in client.get("/google/connect").json()["url"].replace("%3A", ":").replace(
        "%2F", "/"
    )


@pytest.mark.django_db
def test_client_reads_every_page_of_the_google_list(settings):
    settings.GOOGLE_CLIENT_ID, settings.GOOGLE_CLIENT_SECRET = "id", "secret"
    account = GoogleAccount.objects.create(
        email="a@b.c",
        refresh_token="r",
        access_token="tok",
        access_token_expires_at=timezone.now() + timedelta(hours=1),
    )
    seen = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request.url)
        if "pageToken" not in request.url.params:
            return httpx.Response(200, json={"items": [{"id": "g-1"}], "nextPageToken": "p2"})
        return httpx.Response(200, json={"items": [{"id": "g-2"}]})

    api_client = google.CalendarClient(account, transport=httpx.MockTransport(handler))
    assert [t["id"] for t in api_client.list_tasks("list-1")] == ["g-1", "g-2"]
    assert seen[0].host == "tasks.googleapis.com"
    assert seen[0].path == "/tasks/v1/lists/list-1/tasks"
    assert seen[0].params["showHidden"] == "true"
