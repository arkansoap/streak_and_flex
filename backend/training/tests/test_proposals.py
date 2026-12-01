"""Propositions : ce qui est proposé, quand, et ce qui n'est jamais touché."""

from datetime import date, timedelta

import pytest

from config.api import api
from config.testing import LoggedInClient
from training import proposals, services
from training.models import Plan, Race, Result, Role, Session, Week

client = LoggedInClient(api)
START = date(2026, 12, 14)
TODAY = date(2026, 12, 16)
pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def clock(monkeypatch):
    now = {"day": date(2026, 12, 9)}
    monkeypatch.setattr("training.services.today", lambda: now["day"])
    monkeypatch.setattr("streaks.services.today", lambda: now["day"])
    return now


@pytest.fixture
def plan(clock):
    data = client.get("/training/defaults").json() | {"title": "P", "start": START.isoformat()}
    assert client.post("/training/plans", json=data).status_code == 201
    clock["day"] = TODAY
    return Plan.objects.get()


def race(day, status="side", form="half", **changes):
    km = {"run10": 10.0, "half": 21.0975, "marathon": 42.195}.get(form)
    values = {"discipline": "road", "distance_km": km, "name": form, **changes}
    return Race.objects.create(date=date.fromisoformat(day), status=status, form=form, **values)


def waiting():
    response = client.get("/training/proposals")
    assert response.status_code == 200, response.json()
    return response.json()["proposals"]


def decide(*choices):
    body = [{"monday": p["monday"], "signature": p["signature"], "accept": a} for p, a in choices]
    return client.post("/training/proposals", json={"choices": body})


def take_all():
    response = decide(*((p, True) for p in waiting()))
    assert response.status_code == 200, response.json()
    return response.json()["proposals"]


def content(plan, *mondays):
    rows = Session.objects.filter(week__plan=plan)
    if mondays:
        rows = rows.filter(week__monday__in=mondays)
    return list(rows.order_by("date", "id").values_list("id", "date", "title", "duration"))


def settings(plan, **changes):
    url = f"/training/plans/{plan.id}/settings"
    response = client.put(url, json=client.get(url).json() | changes)
    assert response.status_code == 200, response.json()


def done(week, result=Result.DONE):
    week.sessions.exclude(role=Role.RECOVERY).update(result=result)


def training(version):
    return [s for s in version["sessions"] if s["role"] != "race"]


# --- Quand rien ne change ---------------------------------------------------------------


def test_nothing_is_proposed_for_a_fresh_plan(plan):
    assert waiting() == []


def test_nothing_is_proposed_week_after_week_when_all_goes_as_planned(plan, clock):
    race("2027-03-28", "main", "marathon")
    take_all()
    for _ in range(12):
        week = plan.weeks.get(monday=services.builder.monday_of(clock["day"]))
        done(week)
        clock["day"] += timedelta(weeks=1)
        assert waiting() == [], clock["day"]


def test_nothing_is_proposed_when_nothing_is_validated(plan, clock):
    """Sans validation, le plan ne sait rien : il ne suppose pas que rien n'a été fait."""
    for _ in range(6):
        clock["day"] += timedelta(weeks=1)
        assert waiting() == []


def test_no_proposal_without_a_continuous_plan(plan):
    Plan.objects.update(continuous=False)
    race("2027-01-10")
    assert waiting() == []
    Plan.objects.update(continuous=True, archived_at="2026-12-01T10:00Z")
    assert waiting() == []
    assert decide().status_code == 400


# --- Ce qui fait proposer ---------------------------------------------------------------


def test_a_new_race_is_proposed_with_before_and_after(plan):
    race("2027-01-10", name="Semi")
    found = waiting()
    week = next(p for p in found if p["monday"] == "2027-01-04")
    assert week["reasons"] == ["tes dossards"] and week["warnings"] == []
    assert not any(s["role"] == "race" for s in week["current"]["sessions"])
    assert any(s["role"] == "race" for s in week["proposed"]["sessions"])
    assert week["proposed"]["minutes"] < week["current"]["minutes"]


def test_reading_proposals_writes_nothing(plan):
    race("2027-01-10")
    before = content(plan)
    waiting()
    assert content(plan) == before


def test_the_past_and_the_current_week_are_never_proposed(plan, clock):
    clock["day"] += timedelta(weeks=2)
    settings(plan, runs=3, minutes={"run": 60, "bike": 60, "swim": 30})
    race("2027-01-03")
    mondays = [p["monday"] for p in waiting()]
    assert mondays and min(mondays) == "2027-01-04"


def test_new_settings_are_proposed(plan):
    settings(plan, minutes={"run": 240, "bike": 180, "swim": 90})
    found = waiting()
    assert len(found) == 7 and {tuple(p["reasons"]) for p in found} == {("tes réglages",)}


def test_a_small_change_of_settings_is_proposed_even_if_durations_stay(plan):
    """La case trail ne change que le contenu : c'est voulu, donc proposé."""
    settings(plan, trail=True)
    assert waiting()


def test_both_reasons_are_said(plan):
    settings(plan, strength=2)
    race("2027-01-10")
    assert waiting()[0]["reasons"] == ["tes dossards", "tes réglages"]


def test_a_considered_race_changes_nothing(plan):
    race("2027-01-10", "maybe")
    assert waiting() == []


def test_a_race_beyond_the_detailed_weeks_changes_nothing_yet(plan):
    race("2027-09-19")
    assert waiting() == []


def test_a_deleted_race_is_proposed_away(plan):
    gone = race("2027-01-10")
    take_all()
    gone.delete()
    week = next(p for p in waiting() if p["monday"] == "2027-01-04")
    assert any(s["role"] == "race" for s in week["current"]["sessions"])
    assert not any(s["role"] == "race" for s in week["proposed"]["sessions"])


def test_doing_much_less_is_proposed_as_a_gentler_plan(plan, clock):
    done(plan.weeks.get(number=1), Result.MINIMUM)
    clock["day"] += timedelta(weeks=1)
    found = waiting()
    assert found and all(p["reasons"] == ["ce que tu as fait"] for p in found)
    assert all(p["proposed"]["minutes"] < p["current"]["minutes"] for p in found)


def test_one_bad_week_among_good_ones_is_not_a_reason(plan, clock):
    for number in (1, 2, 3):
        done(plan.weeks.get(number=number), Result.SKIPPED if number == 2 else Result.DONE)
        clock["day"] += timedelta(weeks=1)
    assert waiting() == []


def test_a_gentler_plan_once_taken_is_not_lowered_again(plan, clock):
    done(plan.weeks.get(number=1), Result.MINIMUM)
    clock["day"] += timedelta(weeks=1)
    take_all()
    done(plan.weeks.get(number=2))
    clock["day"] += timedelta(weeks=1)
    assert waiting() == []


# --- Décider ----------------------------------------------------------------------------


def test_taking_everything_leaves_nothing_to_propose(plan):
    race("2027-01-10")
    settings(plan, strength=2)
    before = content(plan, START)
    assert take_all() == []
    assert content(plan, START) == before
    body = client.get("/training/current").json()["plan"]
    assert [c for c in body["checks"] if not c["ok"] and not c["goal"]] == []


def test_taking_one_week_leaves_the_others(plan):
    settings(plan, minutes={"run": 240, "bike": 180, "swim": 90})
    found = waiting()
    others = [w.monday for w in plan.weeks.all() if w.monday.isoformat() != found[2]["monday"]]
    before = content(plan, *others)
    response = decide((found[2], True))
    assert response.status_code == 200
    assert content(plan, *others) == before
    left = [p["monday"] for p in response.json()["proposals"]]
    assert left == [p["monday"] for p in found if p is not found[2]]


def test_what_is_taken_is_what_was_shown(plan):
    race("2027-01-10")
    shown = next(p for p in waiting() if p["monday"] == "2027-01-04")
    decide((shown, True))
    week = next(
        w
        for w in client.get("/training/current").json()["plan"]["weeks"]
        if w["monday"] == "2027-01-04"
    )
    kept = "date time sport role title content duration hard".split()
    stored = [{k: s[k] for k in kept} for s in week["sessions"] if s["role"] != "recovery"]
    wanted = [{k: s[k] for k in kept} for s in shown["proposed"]["sessions"]]
    key = lambda s: (s["date"], s["title"])  # noqa: E731
    assert sorted(stored, key=key) == sorted(wanted, key=key)
    assert week["focus"] == shown["proposed"]["focus"]
    # Chaque jour a une séance ou une récupération.
    assert len({s["date"] for s in week["sessions"]}) == 7


def test_a_declined_week_is_not_proposed_again(plan, clock):
    race("2027-01-10")
    first = waiting()[0]
    before = content(plan)
    left = decide((first, False)).json()["proposals"]
    assert content(plan) == before
    assert first["monday"] not in [p["monday"] for p in left]
    assert first["monday"] not in [p["monday"] for p in waiting()]


def test_a_declined_week_comes_back_if_something_else_changes(plan):
    race("2027-01-10")
    # Chaque refus recalcule la suite : on relit la liste à chaque fois.
    while found := waiting():
        assert decide((found[0], False)).status_code == 200
    settings(plan, minutes={"run": 300, "bike": 200, "swim": 100})
    assert len(waiting()) == 7


def test_a_proposal_that_changed_meanwhile_is_not_applied(plan):
    race("2027-01-10")
    seen = waiting()
    settings(plan, minutes={"run": 300, "bike": 200, "swim": 100})
    before = content(plan)
    response = decide(*((p, True) for p in seen))
    assert response.status_code == 400 and "a changé" in response.json()["detail"]
    assert content(plan) == before


def test_one_wrong_choice_cancels_the_whole_decision(plan):
    race("2027-01-10")
    found = waiting()
    before = content(plan)
    response = decide((found[0], True), (found[1] | {"signature": "x" * 32}, True))
    assert response.status_code == 400 and content(plan) == before


def test_the_same_week_cannot_be_decided_after_being_taken(plan):
    race("2027-01-10")
    first = waiting()[0]
    assert decide((first, True)).status_code == 200
    assert decide((first, True)).status_code == 400


def test_the_weeks_after_a_declined_one_follow_it(plan):
    """Garder une semaine légère : la suivante ne suppose pas qu'elle a été remplacée."""
    settings(plan, minutes={"run": 320, "bike": 240, "swim": 120})
    for _ in range(3):
        decide((waiting()[0], False))
    take_all()
    body = client.get("/training/current").json()["plan"]
    assert [c for c in body["checks"] if not c["ok"] and not c["goal"]] == []
    assert waiting() == []


@pytest.mark.parametrize("pattern", ["tf", "ft", "ttf", "fft", "tffft"])
def test_any_mix_of_choices_keeps_the_rules(plan, pattern):
    settings(plan, minutes={"run": 300, "bike": 200, "swim": 100}, strength=1)
    race("2027-01-17", form="run10")
    for index in range(12):
        found = waiting()
        if not found:
            break
        assert decide((found[0], pattern[index % len(pattern)] == "t")).status_code == 200
    assert waiting() == []
    body = client.get("/training/current").json()["plan"]
    allowed = {"hard_row", "recover"} if "f" in pattern else set()
    broken = {c["code"] for c in body["checks"] if not c["ok"] and not c["goal"]}
    assert broken <= allowed


# --- Ce qui n'est jamais touché ---------------------------------------------------------


def week_of(plan, monday):
    return plan.weeks.get(monday=date.fromisoformat(monday))


def one(week, role=Role.SWIM):
    return week.sessions.filter(role=role).first()


@pytest.mark.parametrize("how", ["content", "swap", "move", "note", "added", "done"])
def test_what_is_mine_is_kept(plan, how):
    week = week_of(plan, "2027-01-04")
    mine = one(week)
    if how == "content":
        client.patch(f"/training/sessions/{mine.id}", json={"content": "Ma nage"})
    elif how == "swap":
        client.post(f"/training/sessions/{mine.id}/swap", json={})
    elif how == "move":
        day = (mine.date + timedelta(days=1)).isoformat()
        client.patch(f"/training/sessions/{mine.id}", json={"date": day})
    elif how == "note":
        Session.objects.filter(pk=mine.pk).update(note="à garder")
    elif how == "done":
        Session.objects.filter(pk=mine.pk).update(result=Result.DONE)
    else:
        data = {"date": "2027-01-05", "role": "swim", "title": "À moi", "duration": 40}
        added = client.post(f"/training/plans/{plan.id}/sessions", json=data).json()
        mine = Session.objects.get(pk=added["id"])
    mine.refresh_from_db()
    settings(plan, minutes={"run": 240, "bike": 180, "swim": 90})
    shown = next(p for p in waiting() if p["monday"] == "2027-01-04")
    kept = [s for s in shown["proposed"]["sessions"] if s["kept"]]
    assert [(s["title"], s["date"]) for s in kept] == [(mine.title, mine.date.isoformat())]
    take_all()
    after = Session.objects.get(pk=mine.pk)
    assert (after.title, after.date, after.content) == (mine.title, mine.date, mine.content)
    assert waiting() == []


def test_a_kept_session_takes_the_place_of_its_equivalent(plan):
    """Pas de doublon : la nouvelle version a toujours deux natations, pas trois."""
    mine = one(week_of(plan, "2027-01-04"))
    client.patch(f"/training/sessions/{mine.id}", json={"content": "Ma nage"})
    settings(plan, strength=2)
    shown = next(p for p in waiting() if p["monday"] == "2027-01-04")
    swims = [s for s in shown["proposed"]["sessions"] if s["sport"] == "swim"]
    plain = next(p for p in waiting() if p["monday"] == "2026-12-28")
    expected = [s for s in plain["proposed"]["sessions"] if s["sport"] == "swim"]
    assert len(swims) <= max(len(expected), 3) and sum(s["kept"] for s in swims) == 1
    days = [s["date"] for s in swims]
    assert len(days) == len(set(days))


def test_a_rule_broken_by_a_kept_session_is_announced(plan):
    race("2027-01-10", form="marathon", name="Marathon")
    data = {
        "date": "2027-01-11",
        "role": "run_quality",
        "title": "Dur",
        "duration": 60,
        "hard": True,
    }
    client.post(f"/training/plans/{plan.id}/sessions", json=data)
    shown = next(p for p in waiting() if p["monday"] == "2027-01-11")
    assert any("récupération" in text for text in shown["warnings"])
    assert decide((shown, True)).status_code == 200


def test_the_streak_and_its_marks_are_untouched(plan, clock):
    from streaks.models import CheckIn, Streak
    from training.models import DayMark

    streak = Streak.objects.create(
        name="RRC",
        period="day",
        full_label="La séance",
        simplified_label="b",
        minimum_label="c",
        start_date=START,
    )
    Plan.objects.update(streak=streak)
    mine = Session.objects.filter(date=TODAY).exclude(role=Role.RECOVERY).first()
    client.post(f"/training/sessions/{mine.id}/result", json={"result": "done"})
    marks = list(CheckIn.objects.values()), list(DayMark.objects.values())
    race("2027-01-10")
    take_all()
    assert (list(CheckIn.objects.values()), list(DayMark.objects.values())) == marks


# --- Après une conversion ---------------------------------------------------------------


def test_kept_weeks_of_an_old_plan_are_proposed_with_the_new_rules(clock):
    """« Garder les huit semaines prévues » : elles restent, et l'app propose de les adapter."""
    clock["day"] = date(2026, 12, 2)
    plan = Plan.objects.create(
        title="Ancien",
        start_date=date(2026, 11, 30),
        brief={
            "days": [{"minutes": m, "fixed": []} for m in (30, 75, 150, 75, 75, 240, 180)],
            "rest_day": 0,
            "minutes": {"run": 150, "bike": 120, "swim": 60},
            "ref_10k": "42:00",
            "emphasis": "",
            "strength": 0,
            "trail": False,
        },
    )
    for number in range(1, 12):
        monday = plan.start_date + timedelta(weeks=number - 1)
        week = Week.objects.create(plan=plan, number=number, monday=monday, phase="base")
        for offset, role in (
            (1, "run_quality"),
            (3, "run_easy"),
            (5, "bike_long"),
            (6, "run_long"),
        ):
            day = monday + timedelta(days=offset)
            Session.objects.create(
                week=week,
                date=day,
                planned_date=day,
                sport=role.split("_")[0],
                role=role,
                title="Ancienne",
                duration=50,
            )
    client.post(f"/training/plans/{plan.id}/convert", json={"restart": False})
    before = content(plan)
    found = waiting()
    assert content(plan) == before
    assert [p["number"] for p in found] == list(range(2, 9))
    assert {tuple(p["reasons"]) for p in found} == {("les nouvelles règles du plan",)}
    runs = [sum(s["sport"] == "run" for s in p["proposed"]["sessions"]) for p in found]
    assert min(runs) >= 3 and max(runs) >= 4, runs
    assert take_all() == []
    assert not Session.objects.filter(title="Ancienne", date__gte=date(2026, 12, 7)).exists()
    assert Session.objects.filter(title="Ancienne", date__lt=date(2026, 12, 7)).count() == 4


def test_weeks_written_before_proposals_existed_stay_silent(plan):
    """Une mise à jour de l'app ne propose pas de tout refaire."""
    Week.objects.update(inputs={})
    assert waiting() == []


def test_signature_is_stable(plan):
    race("2027-01-10")
    first, second = waiting(), waiting()
    assert [p["signature"] for p in first] == [p["signature"] for p in second]
    assert proposals.SMALL_SHARE < 1
