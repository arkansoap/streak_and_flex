"""Tests de contrat de l'API contrats : forme des réponses, codes, enchaînement complet."""

from datetime import timedelta

import pytest

from config.api import api
from config.testing import LoggedInClient
from contracts import services
from contracts.models import Attempt

client = LoggedInClient(api)

STREAK = {
    "name": "Course",
    "full_label": "Séance du plan",
    "simplified_label": "30 min",
    "minimum_label": "15 min",
}


def payload(**over) -> dict:
    today = services.today()
    return {
        "kind": "objective",
        "title": "Marathon en moins de 3 h",
        "why": "Tenir un plan long.",
        "objective": "Finir le marathon.",
        "level_base": "Finir",
        "end_date": (today + timedelta(days=100)).isoformat(),
    } | over


@pytest.mark.django_db
def test_full_cycle_through_the_api():
    r = client.post("/contracts", json=payload())
    assert r.status_code == 201, r.json()
    body = r.json()
    cid = body["id"]
    assert body["status"] == "draft" and body["attempt"]["number"] == 1
    assert body["actions"]["sign"] is True and body["actions"]["delete"] is True

    r = client.post("/streaks", json=STREAK | {"contract_id": cid})
    assert r.status_code == 201, r.json()
    streak_id = r.json()["id"]
    assert r.json()["contract"] == {"id": cid, "title": "Marathon en moins de 3 h", "emoji": ""}

    r = client.post(f"/contracts/{cid}/sign", json={"signature": "Thibault"})
    assert r.status_code == 200, r.json()
    assert r.json()["status"] == "active" and r.json()["days_total"] == 101
    assert r.json()["streaks"][0]["name"] == "Course"

    # Termes verrouillés, engagement protégé.
    assert client.patch(f"/contracts/{cid}", json={"objective": "Un semi"}).status_code == 400
    assert client.delete(f"/contracts/{cid}").status_code == 400
    assert client.delete(f"/streaks/{streak_id}").status_code == 400
    assert client.patch(f"/streaks/{streak_id}", json={"archived": True}).status_code == 400
    assert client.patch(f"/contracts/{cid}", json={"emoji": "🏃"}).status_code == 200

    r = client.post(f"/contracts/{cid}/milestones", json={"title": "Test VMA"})
    milestone_id = r.json()["attempt"]["milestones"][0]["id"]
    r = client.patch(f"/contracts/{cid}/milestones/{milestone_id}", json={"done": True})
    assert r.json()["milestones_done"] == 1
    r = client.post(f"/contracts/{cid}/journal", json={"text": "Bonne semaine."})
    assert r.json()["journal"][0]["text"] == "Bonne semaine."
    assert r.json()["journal"][0]["automatic"] is False

    assert (
        client.post(f"/contracts/{cid}/assessment", json={"result": "success", "text": "x"})
    ).status_code == 400
    today = services.today().isoformat()
    r = client.post(
        f"/contracts/{cid}/amendments", json={"reason": "Course annulée.", "end_date": today}
    )
    assert r.status_code == 200, r.json()
    assert r.json()["attempt"]["amendments"][0]["changes"][0]["label"] == "Date de fin"
    r = client.post(
        f"/contracts/{cid}/assessment", json={"result": "failure", "text": "Pas de course."}
    )
    assert r.status_code == 200 and r.json()["status"] == "to_decide"
    assert [a["kind"] for a in client.get("/contracts/today").json()] == ["decide"]

    r = client.post(f"/contracts/{cid}/relaunch")
    assert r.json()["status"] == "draft" and r.json()["attempt"]["number"] == 2
    assert len(r.json()["attempts"]) == 2
    r = client.post(f"/contracts/{cid}/archive", json={"note": "Plus tard."})
    assert r.json()["status"] == "archived"
    assert client.get("/contracts").json() == []
    assert [c["id"] for c in client.get("/contracts?archived=true").json()] == [cid]
    assert client.post(f"/contracts/{cid}/unarchive").json()["status"] == "draft"


@pytest.mark.django_db
def test_success_archives_and_allows_a_follow_up():
    cid = client.post("/contracts", json=payload()).json()["id"]
    client.post(f"/contracts/{cid}/sign", json={"signature": "Thibault"})
    Attempt.objects.filter(contract_id=cid).update(
        start_date=services.today() - timedelta(days=30),
        end_date=services.today() - timedelta(days=1),
    )
    assert client.get(f"/contracts/{cid}").json()["status"] == "to_assess"
    r = client.post(f"/contracts/{cid}/assessment", json={"result": "success", "text": "2 h 58."})
    assert r.json()["status"] == "archived" and r.json()["actions"]["follow_up"] is True

    r = client.post("/contracts", json=payload(title="Marathon en 2 h 50", parent_id=cid))
    assert r.status_code == 201
    assert r.json()["parent"]["id"] == cid
    assert client.get(f"/contracts/{cid}").json()["follow_ups"][0]["title"] == "Marathon en 2 h 50"


@pytest.mark.django_db
def test_timeless_review_and_errors():
    r = client.post(
        "/contracts",
        json=payload(kind="timeless", title="Site arkansoap", end_date=None, level_base=""),
    )
    cid = r.json()["id"]
    client.post(f"/contracts/{cid}/sign", json={"signature": "Thibault"})
    next_review = (services.today() + timedelta(days=30)).isoformat()
    r = client.post(f"/contracts/{cid}/review", json={"next_review": next_review, "note": "Ok."})
    assert r.status_code == 200 and r.json()["next_review"] == next_review
    assert client.post(f"/contracts/{cid}/archive", json={}).status_code == 400
    assert client.get("/contracts/999").status_code == 404
    assert client.post("/contracts", json={"kind": "objective"}).status_code == 400
