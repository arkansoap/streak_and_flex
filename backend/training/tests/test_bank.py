"""Banque : séances d'origine et personnelles, import, repères, remplacement dans un plan."""

from datetime import date, timedelta

import pytest

from config.api import api
from config.testing import LoggedInClient
from training import blocks as blocks_lib
from training import catalog
from training.models import Phase, Plan, Session, Sport, Template, Week

client = LoggedInClient(api)
MONDAY = date(2026, 11, 30)
TODAY = date(2026, 12, 2)
pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def frozen_today(monkeypatch):
    monkeypatch.setattr("training.services.today", lambda: TODAY)


def effort(value=20, zone="easy", **more):
    return {"kind": "effort", "zone": zone, "value": value, "unit": "min", **more}


def body(**changes):
    intervals = {
        "kind": "repeat",
        "zone": "threshold",
        "value": 8,
        "unit": "min",
        "reps": 3,
        "reps_max": 5,
        "rest": 2,
        "rest_unit": "min",
    }
    return {
        "role": "run_quality",
        "title": "Mon seuil",
        "blocks": [effort(), intervals, effort(10)],
        "phases": ["develop"],
    } | changes


def bank():
    return {t["key"]: t for t in client.get("/training/templates").json()["templates"]}


def created(**changes):
    r = client.post("/training/templates", json=body(**changes))
    assert r.status_code == 201, r.json()
    return r.json()


def test_create_update_delete_my_session():
    mine = created()
    assert (mine["min_duration"], mine["max_duration"]) == (60, 80)
    assert mine["intensity"] == "hard" and mine["is_hard"] and not mine["origin"]
    assert mine["lines"][1].startswith("3 à 5 × 8' au seuil")
    url = f"/training/templates/{mine['key']}"
    r = client.put(url, json=body(title="Mon long seuil", hard=False))
    assert r.json()["title"] == "Mon long seuil" and not r.json()["is_hard"]
    assert bank()[mine["key"]]["title"] == "Mon long seuil"
    assert client.delete(url).status_code == 204
    assert mine["key"] not in bank()
    assert client.delete(url).status_code == 404
    assert client.put(url, json=body()).status_code == 404


def test_origin_session_is_edited_then_restored():
    key = "run-400"
    before = bank()[key]
    assert before["origin"] and not before["edited"]
    r = client.put(f"/training/templates/{key}", json=body(title="À ma façon"))
    assert r.status_code == 200 and r.json()["key"] == key
    after = bank()[key]
    assert after["title"] == "À ma façon" and after["edited"]
    assert len(bank()) == len(catalog.ENTRIES)
    assert client.delete(f"/training/templates/{key}").status_code == 204
    assert bank()[key] == before


def test_flags_do_not_freeze_an_origin_session(monkeypatch):
    """Mettre en favori ne fige pas le contenu : une correction du catalogue reste suivie."""
    key = "run-400"
    r = client.patch(f"/training/templates/{key}", json={"favorite": True, "usage": "off"})
    assert r.json()["favorite"] and r.json()["usage"] == "off"
    row = Template.objects.get(origin=key)
    row.title = "Ancien contenu"
    row.save()
    entry = bank()[key]
    assert entry["title"] != "Ancien contenu" and not entry["edited"] and entry["favorite"]
    client.patch(f"/training/templates/{key}", json={"usage": "auto"})
    assert bank()[key]["favorite"]


def test_flags_keep_an_edited_session_edited():
    key = "run-400"
    client.put(f"/training/templates/{key}", json=body(title="À ma façon"))
    client.patch(f"/training/templates/{key}", json={"usage": "manual"})
    assert bank()[key]["title"] == "À ma façon"
    assert client.patch("/training/templates/m999", json={"usage": "off"}).status_code == 404
    assert client.patch("/training/templates/zzz", json={"usage": "off"}).status_code == 404


@pytest.mark.parametrize(
    ("changes", "words"),
    [
        ({"title": "  "}, "titre"),
        ({"role": "race"}, "banque"),
        ({"role": "recovery"}, "banque"),
        ({"blocks": []}, "au moins un bloc"),
        ({"blocks": [effort(zone="vo2")]}, "Bloc 1"),
        ({"blocks": [effort(), effort(value=0)]}, "Bloc 2"),
        ({"gear": ["fusée"]}, "Matériel"),
        ({"role": "strength"}, "exercice"),
    ],
)
def test_refused_sessions(changes, words):
    for url in ("/training/templates", "/training/templates/preview"):
        r = client.post(url, json=body(**changes))
        assert r.status_code == 400 and words in r.json()["detail"], r.json()
    assert not Template.objects.exists()


def test_preview_writes_nothing():
    r = client.post("/training/templates/preview", json=body())
    assert r.status_code == 200 and r.json()["max_duration"] == 80
    assert not Template.objects.exists()


def test_gaps_tell_when_a_type_has_nothing_left():
    assert client.get("/training/templates").json()["gaps"] == []
    for entry in catalog.ENTRIES:
        if entry.role == "swim":
            client.patch(f"/training/templates/{entry.key}", json={"usage": "off"})
    (gap,) = client.get("/training/templates").json()["gaps"]
    assert gap.startswith("Natation")


def test_library_gives_the_vocabulary():
    data = client.get("/training/templates").json()
    assert {"run", "bike", "swim", "strength"} == set(data["zones"])
    assert data["gear"]["pull"] == "Pull-buoy"
    assert data["benchmarks"] == {"run_10k": "", "swim_400": "", "ftp": None}


def test_benchmarks_turn_feeling_into_paces():
    assert "/km" not in " ".join(bank()["run-3x6"]["lines"])
    marks = {"run_10k": "38:00", "swim_400": "7:30", "ftp": 250}
    r = client.put("/training/benchmarks", json=marks)
    assert r.json() == marks
    entries = bank()
    assert "3'48/km" in " ".join(entries["run-3x6"]["lines"])
    assert "/100 m" in " ".join(entries["swim-css-100"]["lines"])
    assert " W" in " ".join(entries["bike-threshold-8"]["lines"])
    assert client.get("/training/defaults").json()["ref_10k"] == "38:00"
    bad = client.put("/training/benchmarks", json=marks | {"swim_400": "abc"})
    assert bad.status_code == 400
    assert client.put("/training/benchmarks", json={}).json()["run_10k"] == ""


def test_import_previews_then_saves():
    text = (
        "Seuil : 20' EF + 3x10' seuil R=2' + 10' RC\n\nétirements\n\nNatation : 10x100 pull R=20s"
    )
    r = client.post("/training/templates/import/preview", json={"text": text})
    first, second, third = r.json()
    assert not Template.objects.exists()
    assert first["error"] == "" and first["preview"]["max_duration"] == 65
    assert second["unread"] == ["étirements"] and "durée" in second["error"]
    assert third["input"]["role"] == "swim"
    payload = {"templates": [first["input"], third["input"]]}
    r = client.post("/training/templates/import", json=payload)
    assert r.status_code == 201 and len(r.json()) == 2
    assert Template.objects.count() == 2


def test_import_is_all_or_nothing():
    payload = {"templates": [body(), body(title="Cassée", blocks=[])]}
    r = client.post("/training/templates/import", json=payload)
    assert r.status_code == 400 and "Cassée" in r.json()["detail"]
    assert not Template.objects.exists()
    too_many = {"text": "Footing 45'\n" * 61, "per_line": True}
    assert client.post("/training/templates/import/preview", json=too_many).status_code == 400
    assert client.post("/training/templates/import/preview", json={"text": " "}).status_code == 400


# --- Dans un plan ---------------------------------------------------------------------


@pytest.fixture
def plan():
    plan = Plan.objects.create(title="Test", start_date=MONDAY, brief={"ref_10k": "38:00"})
    for number in (1, 2):
        Week.objects.create(
            plan=plan,
            number=number,
            monday=MONDAY + timedelta(weeks=number - 1),
            phase=Phase.DEVELOP,
        )
    return plan


def session(plan, role="run_quality", duration=60, **more):
    data = {"date": str(TODAY), "role": role, "title": "Séance", "duration": duration, **more}
    r = client.post(f"/training/plans/{plan.id}/sessions", json=data)
    assert r.status_code == 201, r.json()
    return r.json()


def swap(row, key=None):
    return client.post(f"/training/sessions/{row['id']}/swap", json={"key": key})


def test_swap_with_a_chosen_session(plan):
    row = session(plan)
    r = swap(row, "run-400")
    assert r.status_code == 200, r.json()
    assert r.json()["title"] == catalog.BY_KEY["run-400"].title
    assert r.json()["hard"] and r.json()["duration"] <= 60
    assert "× 400 m" in r.json()["content"] and "/km" in r.json()["content"]


def test_swapped_session_is_a_copy(plan):
    mine = created()
    row = swap(session(plan), mine["key"]).json()
    client.put(f"/training/templates/{mine['key']}", json=body(title="Changée"))
    client.delete(f"/training/templates/{mine['key']}")
    assert Session.objects.get(pk=row["id"]).title == "Mon seuil"


def test_another_proposal_walks_through_every_equivalent(plan):
    row = session(plan, role="swim", duration=60)
    seen = [swap(row).json()["title"] for _ in range(30)]
    options = client.get(f"/training/sessions/{row['id']}/options").json()
    assert len(set(seen)) >= 12
    assert all(a != b for a, b in zip(seen, seen[1:], strict=False))
    assert all(o["template"]["sport"] == "swim" for o in options)


def test_another_proposal_is_never_harder(plan):
    row = session(plan, role="bike_easy", duration=60)
    created(
        role="bike_easy",
        title="Intervalles",
        phases=[],
        blocks=[effort(10), effort(20, "vo2")],
    )
    titles = {swap(row).json()["title"] for _ in range(20)}
    assert "Intervalles" not in titles and len(titles) > 2


def test_options_put_the_ones_that_fit_first(plan):
    row = session(plan, duration=45)
    options = client.get(f"/training/sessions/{row['id']}/options").json()
    fits = [o["fits"] for o in options]
    assert fits == sorted(fits, reverse=True) and True in fits and False in fits
    client.patch("/training/templates/run-8x1", json={"usage": "off"})
    keys = [
        o["template"]["key"] for o in client.get(f"/training/sessions/{row['id']}/options").json()
    ]
    assert "run-8x1" not in keys and "run-test-5k" in keys


def test_swap_refusals(plan):
    row = session(plan)
    assert swap(row, "swim-css-100").status_code == 400
    assert swap(row, "inconnue").status_code == 404
    client.post(f"/training/sessions/{row['id']}/result", json={"result": "done"})
    assert swap(row, "run-400").status_code == 400
    assert client.get(f"/training/sessions/{row['id']}/options").status_code == 400
    rest = session(plan, role="recovery", duration=20)
    assert swap(rest).status_code == 400


def test_session_goes_to_the_bank_with_its_blocks(plan):
    row = swap(session(plan), "run-400").json()
    data = client.get(f"/training/sessions/{row['id']}/template").json()
    assert [b["kind"] for b in data["blocks"]] == ["effort", "repeat", "effort"]
    assert client.post("/training/templates", json=data).status_code == 201


def test_rewritten_session_goes_to_the_bank_from_its_text(plan):
    row = swap(session(plan), "run-400").json()
    url = f"/training/sessions/{row['id']}"
    client.patch(url, json={"content": row["content"], "title": "Renommée"})
    assert Session.objects.get(pk=row["id"]).blocks
    client.patch(url, json={"content": "20' EF + 4x2 km seuil R=2' + 10' RC"})
    assert Session.objects.get(pk=row["id"]).blocks == []
    data = client.get(f"{url}/template").json()
    assert data["blocks"][1]["reps"] == 4 and data["title"] == "Renommée"
    client.patch(url, json={"content": "Au feeling avec le club", "duration": 70})
    (block,) = client.get(f"{url}/template").json()["blocks"]
    assert block["kind"] == "text" and block["value"] == 70


def test_preview_uses_the_bank():
    created(title="Ma favorite", favorite=True, phases=[])
    brief = client.get("/training/defaults").json()
    brief |= {"title": "Test", "start": "2026-12-07", "weeks": 8}
    weeks = client.post("/training/preview", json=brief).json()["weeks"]
    assert "Ma favorite" in [s["title"] for w in weeks for s in w["sessions"]]


def test_plan_sessions_keep_where_they_come_from():
    brief = client.get("/training/defaults").json()
    brief |= {"title": "Test", "start": "2026-12-07", "weeks": 8}
    assert client.post("/training/plans", json=brief).status_code == 201
    rows = Session.objects.exclude(sport=Sport.RECOVERY)
    assert all(s.blocks for s in rows)
    assert rows.exclude(template_key="").count() > 40


# --- Natation d'origine -----------------------------------------------------------------

SIMPLE_SWIMS = {"swim-end-continuous", "swim-open"}
THEMES = {
    "tech": {"drill"},
    "end": {"steady"},
    "force": {"pull"},
    "css": {"threshold"},
    "fast": {"fast", "sprint"},
}
SWIMS = [e for e in catalog.SWIM if e.key != "swim-test-400"]


def swim_parts(entry, blocks):
    """Échauffement, éducatifs, pré-série, corps, retour au calme : l'ordre fixé par `swim()`."""
    first = next(i for i, b in enumerate(entry.blocks) if b.zone == "drill")
    body = first + 1 + (entry.key not in SIMPLE_SWIMS)
    cuts = [0, first, first + 1, body, len(blocks) - 1, len(blocks)]
    return [blocks[a:b] for a, b in zip(cuts, cuts[1:], strict=False)]


@pytest.mark.parametrize("entry", SWIMS, ids=lambda e: e.key)
def test_an_origin_swim_is_a_whole_session_at_any_length(entry):
    for minutes in range(30, 91, 5):
        fitted = blocks_lib.fit(entry.blocks, entry.role, minutes)
        assert blocks_lib.total_minutes(fitted, entry.role) <= minutes
        assert all(blocks_lib.swim_meters([b], 0) % 50 == 0 for b in fitted), "mauvais côté"
        meters = [blocks_lib.swim_meters(p, 0) for p in swim_parts(entry, fitted)]
        warm, drills, before, body, out = (m / sum(meters) for m in meters)
        assert 0.12 <= warm <= 0.25 and out <= 0.12, (minutes, meters)
        if entry.key not in SIMPLE_SWIMS:
            assert 0.07 <= drills <= 0.15 and 0.07 <= before <= 0.15, (minutes, meters)
            assert 0.42 <= body <= 0.60, (minutes, meters)


@pytest.mark.parametrize("entry", SWIMS, ids=lambda e: e.key)
def test_an_origin_swim_keeps_its_theme(entry):
    """Les éducatifs et la pré-série ne prennent pas le pas sur ce que le titre annonce."""
    expected = THEMES.get(entry.key.split("-")[1])
    if expected:
        assert blocks_lib.focus(entry.blocks, entry.role) in expected
