"""Dossards : poids, espacement des principaux, alertes, contrat de l'API."""

from datetime import date, timedelta

import pytest

from config.api import api
from config.testing import LoggedInClient
from training import races
from training.models import Race

client = LoggedInClient(api)
TODAY = date(2026, 12, 2)
DAY = date(2027, 4, 11)
pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def frozen_today(monkeypatch):
    monkeypatch.setattr("training.services.today", lambda: TODAY)


def body(**changes):
    return {
        "date": DAY.isoformat(),
        "discipline": "road",
        "status": "side",
        "form": "marathon",
    } | changes


def trail(km, climb, **changes):
    return body(discipline="trail", form="", distance_km=km, elevation=climb, **changes)


def tri(form, **changes):
    return body(discipline="tri", form=form, **changes)


def road(km, **changes):
    return body(form="other", distance_km=km, **changes)


def preview(data):
    response = client.post("/training/races/preview", json=data)
    assert response.status_code == 200, response.json()
    return response.json()


def create(data):
    response = client.post("/training/races", json=data)
    assert response.status_code == 201, response.json()
    return response.json()


def refused(data):
    response = client.post("/training/races", json=data)
    assert response.status_code == 400, response.json()
    return response.json()["detail"]


@pytest.mark.parametrize(
    ("data", "weight"),
    [
        (body(form="run10"), "light"),
        (body(form="half"), "medium"),
        (body(form="marathon"), "big"),
        (road(5), "light"),
        (road(20), "medium"),
        (road(50), "big"),
        (road(100), "huge"),
        (trail(12, 300), "light"),
        (trail(30, 1500), "medium"),
        (trail(40, 3400), "medium"),
        (trail(40, 3500), "big"),
        # Plat : le km-effort est faible, la distance dépasse pourtant le marathon.
        (trail(50, 0), "big"),
        (trail(100, 1400), "big"),
        (trail(100, 1500), "huge"),
        (trail(100.5, 0), "huge"),
        (trail(85, 5000), "huge"),
        (tri("tri_xs"), "light"),
        (tri("tri_s"), "light"),
        (tri("tri_m"), "medium"),
        (tri("tri_half"), "big"),
        (tri("tri_l"), "big"),
        (tri("tri_xl"), "big"),
        (tri("tri_xxl"), "huge"),
    ],
)
def test_weight_comes_from_the_race(data, weight):
    assert preview(data)["weight_used"] == weight


def test_weight_can_be_imposed_and_released():
    race = create(body(form="half", weight="huge"))
    assert (race["weight_auto"], race["weight_used"]) == ("medium", "huge")
    back = client.put(f"/training/races/{race['id']}", json=body(form="half")).json()
    assert (back["weight"], back["weight_used"]) == ("", "medium")


def test_ultra_is_deduced_and_explained():
    shown = preview(trail(85, 5000))
    assert shown["ultra"] and shown["shape"] == "Ultra-trail 85 km, 5 000 m D+"
    assert shown["reason"] == "85 km + 5 000 m D+ = 135 km-effort"
    assert not preview(trail(50, 2000))["ultra"]
    assert not preview(road(100))["ultra"]


def test_every_weight_says_what_it_costs():
    assert set(races.PROFILES) == set(Race.Weight.values)
    shown = preview(tri("tri_xxl"))
    assert shown["prep"] and shown["before"] and shown["after"]


def test_triathlon_distances_come_from_the_format_and_can_be_corrected():
    assert preview(tri("tri_m"))["reason"] == "1 500 m, 40 km, 10 km"
    race = create(tri("tri_m", bike_km=43.5, elevation=600))
    assert (race["swim_m"], race["bike_km"], race["run_km"]) == (1500, 43.5, 10)
    assert race["distance_km"] is None and race["shape"] == "Triathlon M, 600 m D+"


def test_changing_discipline_drops_the_old_distances():
    race = create(tri("tri_half"))
    changed = client.put(f"/training/races/{race['id']}", json=trail(30, 900)).json()
    assert changed["swim_m"] is None and changed["bike_km"] is None
    assert changed["form"] == "trail" and changed["distance_km"] == 30


def test_a_trail_needs_its_climb_unless_it_is_only_considered():
    assert "D+" in refused(trail(60, None))
    assert "D+" in refused(trail(60, None, status="main"))
    assert create(trail(60, None, status="maybe"))["incomplete"]
    assert not create(trail(60, 0))["incomplete"]


@pytest.mark.parametrize(
    "data", [body(form=""), body(form="tri_m"), tri("marathon"), road(None), trail(None, 500)]
)
def test_an_inconsistent_race_is_refused(data):
    assert refused(data)
    assert Race.objects.count() == 0


@pytest.mark.parametrize(
    ("data", "text", "seconds"),
    [
        (body(form="run10"), "38:00", 2280),
        (body(form="marathon"), "2:59", 10740),
        (body(form="marathon"), "3h", 10800),
        (road(100), "12h", 43200),
        (trail(85, 5000), "14h30", 52200),
        (trail(30, 900), "3:15", 11700),
        (trail(120, 7000), "26:00:30", 93630),
        (tri("tri_xxl"), "10h", 36000),
        (tri("tri_xs"), "0:45", 2700),
        (trail(30, 900), "", None),
    ],
)
def test_goal_is_read_and_stays_readable(data, text, seconds):
    race = create(data | {"goal": text})
    assert Race.objects.get().goal_seconds == seconds
    again = client.put(f"/training/races/{race['id']}", json=data | {"goal": race["goal"]})
    assert again.status_code == 200, again.json()
    assert Race.objects.get().goal_seconds == seconds


@pytest.mark.parametrize("text", ["abc", "12", "0:05", "4:75", "200h", "h", "1:2:3:4", "²h"])
def test_an_unreadable_goal_is_refused(text):
    assert refused(trail(85, 5000, goal=text))


@pytest.mark.parametrize(("days", "accepted"), [(76, False), (77, True), (-76, False)])
def test_two_main_races_leave_recovery_and_eight_weeks(days, accepted):
    """Après un marathon (gros) : 3 semaines de récupération puis 8 de préparation."""
    create(body(status="main", name="Marathon de Paris"))
    other = body(status="main", date=(DAY + timedelta(days=days)).isoformat())
    if accepted:
        assert preview(other)["conflict"] == ""
        create(other)
        return
    assert "Marathon de Paris" in refused(other)
    shown = preview(other)
    assert "11 semaines" in shown["conflict"]
    # La sortie proposée : le même en secondaire.
    assert create(other | {"status": "side"})["status"] == "side"


def test_two_close_main_races_are_signalled():
    create(body(status="main", name="Marathon de Paris"))
    other = body(status="main", date=(DAY + timedelta(weeks=11)).isoformat())
    alerts = preview(other)["alerts"]
    assert any("Deux principaux" in a and "bloc court" in a for a in alerts)
    far = body(status="main", date=(DAY + timedelta(weeks=24)).isoformat())
    assert not any("Deux principaux" in a for a in preview(far)["alerts"])


def test_a_considered_race_neither_blocks_nor_is_blocked():
    create(body(status="maybe"))
    create(body(status="main", date=(DAY + timedelta(days=30)).isoformat()))
    create(body(status="maybe", date=(DAY + timedelta(days=30)).isoformat()))


def test_a_main_race_can_be_edited_without_conflicting_with_itself():
    race = create(body(status="main"))
    edited = body(status="main", name="Paris", date=(DAY + timedelta(days=7)).isoformat())
    assert client.put(f"/training/races/{race['id']}", json=edited).status_code == 200
    shown = client.post(f"/training/races/preview?race_id={race['id']}", json=edited).json()
    assert shown["conflict"] == "" and shown["same_day"] == "" and shown["alerts"] == []


def test_turning_a_side_race_into_a_main_one_obeys_the_gap():
    create(body(status="main"))
    side = create(body(date=(DAY + timedelta(days=60)).isoformat()))
    data = body(status="main", date=(DAY + timedelta(days=60)).isoformat())
    assert client.put(f"/training/races/{side['id']}", json=data).status_code == 400
    assert Race.objects.get(pk=side["id"]).status == "side"


def test_two_firm_races_do_not_share_a_day():
    create(body(name="Paris"))
    assert "Paris" in refused(body(form="run10"))


def test_preview_writes_nothing():
    race = create(body(name="Paris"))
    client.post(f"/training/races/preview?race_id={race['id']}", json=body(name="Autre"))
    preview(body(name="Encore"))
    assert [r.name for r in Race.objects.all()] == ["Paris"]


def notes(first, second, days):
    create(first)
    return preview(second | {"date": (DAY + timedelta(days=days)).isoformat()})["alerts"]


def test_a_huge_side_race_close_to_the_main_one_shows_its_cost():
    create(body(status="main", name="Marathon"))
    ultra = trail(110, 5000, name="Ultra")
    note = preview(ultra | {"date": (DAY - timedelta(weeks=8)).isoformat()})["alerts"]
    assert len(note) == 1 and "3 semaines pour le préparer" in note[0]
    assert "passe-le en principal" in note[0]
    soon = preview(ultra | {"date": (DAY - timedelta(weeks=4)).isoformat()})["alerts"]
    assert "ne resterait rien" in soon[0]
    far = preview(ultra | {"date": (DAY - timedelta(weeks=12)).isoformat()})["alerts"]
    assert not any("vrai objectif" in n for n in far)
    # Signalé, jamais bloqué.
    assert create(ultra | {"date": (DAY - timedelta(weeks=4)).isoformat()})


def test_recovery_comes_first():
    assert "tombe pendant la récupération" in notes(body(name="A"), body(name="B"), 10)[0]
    Race.objects.all().delete()
    assert "avant l'allègement" in notes(body(name="A"), body(name="B"), 25)[0]
    Race.objects.all().delete()
    assert "avant la préparation" in notes(body(name="A"), body(name="B"), 50)[0]
    Race.objects.all().delete()
    assert notes(body(name="A"), body(name="B"), 120) == []


def test_ordinary_calendars_stay_silent():
    create(body(status="main", name="Marathon"))
    for weeks, data in ((12, body(form="run10")), (6, body(form="half")), (3, road(5))):
        shown = preview(data | {"date": (DAY - timedelta(weeks=weeks)).isoformat()})
        assert shown["alerts"] == [], weeks


def test_the_list_says_each_pair_once():
    first = create(body(name="A"))
    second = create(body(name="B", date=(DAY + timedelta(days=10)).isoformat()))
    maybe = create(body(name="C", status="maybe", date=(DAY - timedelta(days=8)).isoformat()))
    rows = {r["id"]: r["alerts"] for r in client.get("/training/races").json()["races"]}
    assert rows[first["id"]] == []
    assert len(rows[second["id"]]) == 1 and "«\u00a0A\u00a0»" in rows[second["id"]][0]
    assert rows[maybe["id"]]


def test_weekend_budget_only_lives_on_heavy_races():
    assert create(trail(110, 5000, weekend_minutes=600))["weekend_minutes"] == 600
    day = (DAY + timedelta(days=200)).isoformat()
    assert create(body(form="run10", date=day, weekend_minutes=600))["weekend_minutes"] is None


def test_list_is_sorted_and_counts_days():
    create(body(name="Loin"))
    create(body(name="Passé", date=(TODAY - timedelta(days=3)).isoformat()))
    data = client.get("/training/races").json()
    assert [(r["name"], r["days_left"]) for r in data["races"]] == [("Passé", -3), ("Loin", 130)]
    assert {f["discipline"] for f in data["forms"]} == {"road", "trail", "tri", "swimrun"}
    assert len([f for f in data["forms"] if f["discipline"] == "tri"]) == 7


def test_a_name_is_optional():
    assert create(body())["label"] == "Marathon"
    assert create(trail(30, 900, status="maybe"))["label"] == "Trail 30 km, 900 m D+"


def test_delete_and_unknown():
    race = create(body())
    assert client.delete(f"/training/races/{race['id']}").status_code == 204
    assert client.delete(f"/training/races/{race['id']}").status_code == 404
    assert client.put(f"/training/races/{race['id']}", json=body()).status_code == 404
    unknown = client.post("/training/races/preview?race_id=999", json=body())
    assert unknown.status_code == 404


# --- Swimrun ----------------------------------------------------------------------------------


def swimrun(swim_m=7000, run_km=30, elevation=800, **changes):
    return body(
        discipline="swimrun",
        form="",
        swim_m=swim_m,
        run_km=run_km,
        elevation=elevation,
        sections=12,
        **changes,
    )


def test_a_swimrun_counts_the_swim_four_times():
    shown = preview(swimrun())
    assert shown["form"] == "swimrun"
    assert shown["weight_auto"] == "big"
    assert "7 km de nage × 4 + 30 km de course + 800 m D+ = 66 km-effort" in shown["reason"]
    assert shown["shape"] == "Swimrun 7 km de nage, 30 km de course, 800 m D+"
    assert preview(swimrun(elevation=2000))["weight_auto"] == "huge"
    assert preview(swimrun(swim_m=2000, run_km=10, elevation=0))["weight_auto"] == "medium"


def test_a_swimrun_needs_its_distances_and_climb():
    assert "natation totale" in refused(swimrun(swim_m=None))
    assert "D+" in refused(swimrun(elevation=None))
    assert create(swimrun(elevation=None, status="maybe"))["incomplete"] is True


def test_a_swimrun_keeps_its_sections():
    assert create(swimrun())["sections"] == 12
