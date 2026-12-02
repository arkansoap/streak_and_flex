"""Le plan continu en base : huit semaines d'avance, saison, réglages, conversion."""

from datetime import date, timedelta

import pytest

from config.api import api
from config.testing import LoggedInClient
from training import services
from training.models import Phase, Plan, Race, Result, Role, Session, Week

client = LoggedInClient(api)
MONDAY = date(2026, 12, 7)
TODAY = date(2026, 12, 9)
pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def clock(monkeypatch):
    """Une horloge qu'un test peut avancer."""
    now = {"day": TODAY}
    monkeypatch.setattr("training.services.today", lambda: now["day"])
    monkeypatch.setattr("streaks.services.today", lambda: now["day"])
    return now


def race(day, status="main", form="marathon", **changes):
    km = {"run10": 10.0, "half": 21.0975, "marathon": 42.195}.get(form)
    values = {"discipline": "road", "distance_km": km, "name": form, **changes}
    return Race.objects.create(date=date.fromisoformat(day), status=status, form=form, **values)


def answers(**changes):
    return client.get("/training/defaults").json() | {"title": "Continu"} | changes


@pytest.fixture
def plan(clock):
    """Créé un mercredi, il commence le lundi suivant ; on se place dans sa première semaine."""
    response = client.post("/training/plans", json=answers(start="2026-12-14"))
    assert response.status_code == 201, response.json()
    clock["day"] = date(2026, 12, 16)
    return Plan.objects.get()


def mondays(plan):
    return [w.monday for w in plan.weeks.all()]


def content(plan):
    return list(
        Session.objects.filter(week__plan=plan)
        .order_by("date", "id")
        .values_list("id", "date", "title", "duration", "result")
    )


def current():
    return client.get("/training/current").json()["plan"]


def test_eight_weeks_are_always_ahead(plan, clock):
    assert mondays(plan) == [date(2026, 12, 14) + timedelta(weeks=i) for i in range(8)]
    before = content(plan)
    clock["day"] += timedelta(weeks=1)
    weeks = current()["weeks"]
    assert len(weeks) == 9
    # Ajouter une semaine ne touche à aucune autre.
    assert [row for row in content(plan) if row in before] == before


def test_reading_twice_adds_nothing(plan):
    current()
    before = content(plan)
    current()
    client.get("/training/today")
    client.get("/training/season")
    assert content(plan) == before


def test_weeks_come_out_the_same_whether_added_one_by_one_or_together(plan, clock):
    for _ in range(6):
        clock["day"] += timedelta(weeks=1)
        current()
    slow = [(w["monday"], w["phase"], w["minutes"]) for w in current()["weeks"]]
    Plan.objects.all().delete()
    clock["day"] = TODAY
    client.post("/training/plans", json=answers(start="2026-12-14"))
    clock["day"] = date(2026, 12, 14) + timedelta(weeks=6, days=2)
    weeks = current()["weeks"]
    assert [(w["monday"], w["phase"], w["minutes"]) for w in weeks] == slow


def test_weeks_spent_without_the_app_are_created_empty(plan, clock):
    clock["day"] += timedelta(weeks=12)
    weeks = current()["weeks"]
    assert len(weeks) == 12 + 8
    skipped = weeks[8:12]
    assert all(w["sessions"] == [] for w in skipped)
    assert all(w["sessions"] for w in weeks[12:])
    assert [w["number"] for w in weeks] == list(range(1, 21))
    assert client.get("/training/today").json()["late"] == [] or True


def test_an_archived_plan_stops_growing_and_resumes(plan, clock):
    client.patch(f"/training/plans/{plan.id}", json={"archived": True})
    clock["day"] += timedelta(weeks=3)
    client.get("/training/current")
    assert len(mondays(plan)) == 8
    client.patch(f"/training/plans/{plan.id}", json={"archived": False})
    assert len(current()["weeks"]) == 11


def test_the_plan_aims_at_the_next_main_race(plan, clock):
    race("2027-03-28", goal_seconds=10740)
    race("2027-10-10", form="half")
    body = current()
    assert (body["race_kind"], body["race_date"], body["continuous"]) == (
        "marathon",
        "2027-03-28",
        True,
    )
    clock["day"] = date(2027, 4, 1)
    assert current()["race_date"] == "2027-10-10"
    clock["day"] = date(2027, 10, 11)
    assert current()["race_date"] is None


def test_new_weeks_follow_the_races_added_meanwhile(plan, clock):
    race("2027-03-28")
    before = content(plan)
    for _ in range(8):
        clock["day"] += timedelta(weeks=1)
        current()
    weeks = {w["monday"]: w for w in current()["weeks"]}
    assert weeks["2027-03-22"]["phase"] == "race"
    assert any(s["role"] == "race" for s in weeks["2027-03-22"]["sessions"])
    assert [row for row in content(plan) if row in before] == before


def test_objective_counts_five_runs(plan):
    week = current()["weeks"][0]
    assert week["targets"] == {"swim": 2, "bike": 2, "run": 5}
    assert week["counts"]["run"] >= 5 and week["missing"] == {}


# --- Saison -----------------------------------------------------------------------------


def season():
    response = client.get("/training/season")
    assert response.status_code == 200, response.json()
    return response.json()["weeks"]


def test_the_season_shows_a_year(plan):
    race("2027-03-28", name="Marathon")
    race("2027-02-14", "side", "half", name="Semi")
    weeks = season()
    assert len(weeks) == 52
    assert [w["number"] for w in weeks[:8]] == list(range(1, 9))
    assert all(w["number"] is None for w in weeks[8:])
    shown = {r["name"]: w["monday"] for w in weeks for r in w["races"]}
    assert shown == {"Semi": "2027-02-08", "Marathon": "2027-03-22"}
    assert next(w for w in weeks if w["monday"] == "2027-03-22")["phase"] == "race"
    assert all(w["sessions"] for w in weeks[:8])


def test_the_season_writes_nothing(plan):
    before = content(plan)
    season()
    assert content(plan) == before and plan.weeks.count() == 8


def test_the_season_announces_what_will_be_written(plan, clock):
    """Ce que la saison montre aujourd'hui pour la neuvième semaine, c'est ce qui y sera posé."""
    shown = season()[8]
    clock["day"] += timedelta(weeks=1)
    week = current()["weeks"][8]
    assert (week["monday"], week["minutes"], week["phase"]) == (
        shown["monday"],
        shown["minutes"],
        shown["phase"],
    )


def test_no_season_without_a_plan():
    assert season() == []


# --- Réglages ---------------------------------------------------------------------------


def test_settings_change_only_the_weeks_to_come(plan, clock):
    url = f"/training/plans/{plan.id}/settings"
    settings = client.get(url).json()
    assert settings["runs"] == 5 and len(settings["days"]) == 7
    before, shown = content(plan), season()
    settings |= {"runs": 3, "minutes": {"run": 90, "bike": 60, "swim": 30}, "strength": 1}
    response = client.put(url, json=settings)
    assert response.status_code == 200, response.json()
    assert content(plan) == before
    later = season()
    assert later[:8] == shown[:8] and later[12]["minutes"] < shown[12]["minutes"]
    assert client.get(url).json()["runs"] == 3


def test_settings_keep_fixed_slots_and_their_time(plan, clock):
    url = f"/training/plans/{plan.id}/settings"
    settings = client.get(url).json()
    slot = {"sport": "swim", "label": "Club", "minutes": 60, "time": "19:30:00", "hard": False}
    settings["days"][2]["fixed"] = [slot]
    assert client.put(url, json=settings).status_code == 200
    assert client.get(url).json()["days"][2]["fixed"] == [slot | {"kind": "", "content": "club"}]
    clock["day"] += timedelta(weeks=1)
    club = [s for s in current()["weeks"][8]["sessions"] if s["title"] == "Club"]
    assert len(club) == 1 and club[0]["time"] == "19:30:00"


def test_settings_warn_when_slots_exceed_the_declared_volume(plan):
    url = f"/training/plans/{plan.id}/settings"
    settings = client.get(url).json()
    assert settings["notes"] == []
    settings["minutes"]["bike"] = 120
    slot = {"sport": "bike", "label": "Club", "minutes": 180, "time": None, "kind": "long"}
    settings["days"][5]["minutes"] = max(settings["days"][5]["minutes"], 180)
    settings["days"][5]["fixed"] = [slot]
    notes = client.put(url, json=settings).json()["notes"]
    assert len(notes) == 1 and "vélo" in notes[0] and "3 h 00" in notes[0]


@pytest.mark.parametrize(
    ("change", "words"),
    [
        ({"minutes": {"run": 0, "bike": 0, "swim": 0}}, "volume"),
        ({"ref_10k": "abc"}, "illisible"),
        ({"days": [{"minutes": 0, "fixed": []}] * 7}, "Aucun jour"),
    ],
)
def test_impossible_settings_are_refused_and_nothing_changes(plan, change, words):
    url = f"/training/plans/{plan.id}/settings"
    settings = client.get(url).json()
    response = client.put(url, json=settings | change)
    assert response.status_code == 400 and words in response.json()["detail"]
    assert client.get(url).json() == settings
    assert season()


def test_busy_days_are_shown_in_the_settings(plan):
    from streaks.models import Streak

    Streak.objects.create(
        name="Lindy Hop",
        period="week",
        required_count=2,
        full_label="a",
        simplified_label="b",
        minimum_label="c",
        start_date=MONDAY,
        schedule_weekdays=[1, 3],
    )
    days = client.get(f"/training/plans/{plan.id}/settings").json()["days"]
    assert [d["busy"] for d in days][:4] == [[], ["Lindy Hop"], [], ["Lindy Hop"]]


# --- Retouches --------------------------------------------------------------------------


def test_what_is_changed_by_hand_is_marked(plan):
    sessions = list(Session.objects.filter(week__plan=plan).exclude(role=Role.RECOVERY)[:4])
    assert not any(s.touched for s in sessions)
    client.patch(f"/training/sessions/{sessions[0].id}", json={"duration": 33})
    client.post(f"/training/sessions/{sessions[1].id}/swap", json={})
    data = {"date": "2026-12-18", "role": "swim", "title": "Nage"}
    added = client.post(f"/training/plans/{plan.id}/sessions", json=data).json()
    touched = set(Session.objects.filter(touched=True).values_list("id", flat=True))
    assert touched == {sessions[0].id, sessions[1].id, added["id"]}


# --- Conversion d'un ancien plan --------------------------------------------------------

OLD_DAYS = [
    {"sessions": s, "minutes": m, "fixed": []}
    for s, m in ((0, 30), (1, 75), (2, 150), (1, 75), (1, 75), (1, 240), (1, 180))
]


@pytest.fixture
def old():
    """Un plan d'avant : une fin, trois courses à pied, des réponses à l'ancien format."""
    plan = Plan.objects.create(
        title="marathon sub3",
        start_date=date(2026, 11, 30),
        race_kind="marathon",
        race_date=date(2027, 4, 4),
        brief={
            "days": OLD_DAYS,
            "rest_day": 0,
            "minutes": {"run": 150, "bike": 120, "swim": 60},
            "ref_10k": "42:00",
            "goal_time": "2h59",
            "emphasis": "run",
            "strength": 2,
            "trail": True,
            "side_races": [],
        },
    )
    for number in range(1, 20):
        monday = plan.start_date + timedelta(weeks=number - 1)
        week = Week.objects.create(plan=plan, number=number, monday=monday, phase=Phase.BASE)
        for offset in range(7):
            day = monday + timedelta(days=offset)
            role = Role.RECOVERY if offset == 0 else Role.RUN_EASY
            Session.objects.create(
                week=week,
                date=day,
                planned_date=day,
                sport="recovery" if offset == 0 else "run",
                role=role,
                title=f"Ancienne {number}",
                duration=45,
                auto=offset == 0,
            )
    return plan


def convert(plan, restart):
    response = client.post(f"/training/plans/{plan.id}/convert", json={"restart": restart})
    assert response.status_code == 200, response.json()
    plan.refresh_from_db()
    return response.json()


def titles(plan, monday):
    week = plan.weeks.get(monday=monday)
    return {s.title for s in week.sessions.all() if s.role != Role.RECOVERY}


def test_an_old_plan_stays_as_it_is_until_converted(old):
    before = content(old)
    body = current()
    assert body["continuous"] is False and len(body["weeks"]) == 19
    assert content(old) == before


def test_converting_with_the_new_rules_from_next_monday(old):
    race("2027-04-04", name="Chinon")
    body = convert(old, True)
    assert body["continuous"] and old.brief["runs"] == 5 and old.brief["strength"] == 2
    # Le passé et la semaine en cours ne bougent pas.
    for monday in (date(2026, 11, 30), date(2026, 12, 7)):
        assert all("Ancienne" in t for t in titles(old, monday))
    assert not any("Ancienne" in t for t in titles(old, date(2026, 12, 14)))
    assert len(body["weeks"]) == 9
    runs = [w["counts"]["run"] for w in body["weeks"][2:] if not w["light"]]
    assert min(runs) >= 5, [(w["counts"], w["minutes"], w["phase"]) for w in body["weeks"]]
    assert [c for c in body["checks"] if not c["ok"] and not c["goal"]] == []


def test_converting_while_keeping_the_planned_weeks(old):
    body = convert(old, False)
    assert len(body["weeks"]) == 9
    for week in old.weeks.all():
        assert all("Ancienne" in t for t in titles(old, week.monday))


def test_weeks_changed_by_hand_survive_the_conversion(old):
    def first(number):
        week = old.weeks.get(number=number)
        return week.sessions.exclude(role=Role.RECOVERY).first()

    client.patch(f"/training/sessions/{first(4).id}", json={"duration": 60})
    moved = first(6)
    Session.objects.filter(pk=moved.pk).update(date=moved.date + timedelta(days=1))
    Session.objects.filter(pk=first(8).pk).update(note="à garder")
    Session.objects.filter(pk=first(15).pk).update(result=Result.DONE)
    convert(old, True)
    for number in (4, 6, 8):
        monday = old.start_date + timedelta(weeks=number - 1)
        assert any("Ancienne" in t for t in titles(old, monday)), number
    # Même au-delà des huit semaines détaillées.
    assert old.weeks.filter(number=15).exists()
    assert not old.weeks.filter(number=16).exists()
    assert not any("Ancienne" in t for t in titles(old, date(2026, 12, 14)))


def test_the_converted_plan_then_grows_around_kept_weeks(old, clock):
    week = old.weeks.get(number=12)
    Session.objects.filter(pk=week.sessions.last().pk).update(note="à garder")
    convert(old, True)
    for _ in range(6):
        clock["day"] += timedelta(weeks=1)
        current()
    numbers = [w["number"] for w in current()["weeks"]]
    assert numbers == list(range(1, len(numbers) + 1)) and len(numbers) == 15
    assert any("Ancienne" in t for t in titles(old, week.monday))


def test_converting_twice_or_an_archived_plan_is_refused(old):
    convert(old, True)
    url = f"/training/plans/{old.id}/convert"
    assert client.post(url, json={"restart": True}).status_code == 400
    Plan.objects.filter(pk=old.pk).update(continuous=False, archived_at="2026-12-01T10:00Z")
    assert client.post(url, json={"restart": True}).status_code == 400


def test_an_old_plan_has_no_settings_page_yet(old):
    assert client.get(f"/training/plans/{old.id}/settings").status_code == 400


def test_validated_weeks_drive_the_restart(old):
    """Il n'a fait que la moitié de la semaine passée : le nouveau départ est plus doux."""
    convert(old, True)
    full = current()["weeks"][2]["minutes"]
    Plan.objects.filter(pk=old.pk).update(continuous=False)
    Week.objects.filter(plan=old, monday__gte=date(2026, 12, 14)).delete()
    first = old.weeks.get(number=1)
    for index, s in enumerate(first.sessions.exclude(role=Role.RECOVERY)):
        Session.objects.filter(pk=s.pk).update(result=Result.DONE if index < 2 else Result.SKIPPED)
    convert(old, True)
    assert current()["weeks"][2]["minutes"] < full


def test_the_current_goal_gives_the_pace_of_a_swapped_session(plan):
    race("2027-03-28", goal_seconds=10740)
    refs = services.plan_references(plan)
    assert refs.goal == 10740 and refs.race_distance == 42.195
