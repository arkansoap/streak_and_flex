"""Semaine à part : ce qui remplace, ce qui ne bouge pas, et ce qui revient en annulant."""

from datetime import date, timedelta

import pytest

from config.api import api
from config.testing import LoggedInClient
from training import services
from training.models import Plan, Race, Result, Role, Session, SpecialWeek, Sport

client = LoggedInClient(api)
START = date(2026, 12, 14)
NEXT = "2026-12-21"
WEEK = list(range(7))
pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def clock(monkeypatch):
    now = {"day": date(2026, 12, 9)}
    monkeypatch.setattr("training.services.today", lambda: now["day"])
    monkeypatch.setattr("streaks.services.today", lambda: now["day"])
    return now


@pytest.fixture
def plan(clock):
    """Un plan commencé lundi ; on est mercredi 16 décembre."""
    race("2027-03-28", "main", "marathon")
    data = client.get("/training/defaults").json() | {"title": "P", "start": START.isoformat()}
    assert client.post("/training/plans", json=data | {"strength": 1}).status_code == 201
    clock["day"] = date(2026, 12, 16)
    return Plan.objects.get()


def race(day, status="side", form="half", **changes):
    km = {"run10": 10.0, "half": 21.0975, "marathon": 42.195}.get(form)
    values = {"discipline": "road", "distance_km": km, "name": form, **changes}
    return Race.objects.create(date=date.fromisoformat(day), status=status, form=form, **values)


def preview(monday=NEXT, drop=(), **what):
    body = {"out": what.get("out", {}), "minutes": what.get("minutes"), "drop": list(drop)}
    response = client.post(f"/training/special/{monday}/preview", json=body)
    assert response.status_code == 200, response.json()
    return response.json()


def put(monday=NEXT, drop=(), **what):
    signature = preview(monday, drop, **what)["signature"]
    body = {"out": what.get("out", {}), "minutes": what.get("minutes"), "drop": list(drop)}
    response = client.put(f"/training/special/{monday}", json=body | {"signature": signature})
    assert response.status_code == 200, response.json()
    return response.json()


def cancel(monday=NEXT):
    response = client.delete(f"/training/special/{monday}")
    assert response.status_code == 204, response.json()


def rows(plan, monday=None):
    found = Session.objects.filter(week__plan=plan).exclude(role=Role.RECOVERY)
    if monday:
        found = found.filter(week__monday=monday)
    return list(
        found.order_by("date", "id").values_list(
            "id", "date", "title", "duration", "content", "hard"
        )
    )


def sports(version):
    return [s["sport"] for s in version["sessions"]]


def without(*names):
    return {name: WEEK for name in names}


# --- Ce qui remplace --------------------------------------------------------------------


@pytest.mark.parametrize("sport", ["bike", "swim", "run", "strength"])
def test_an_absent_sport_disappears(plan, sport):
    shown = preview(out=without(sport))
    assert sport in sports(shown["current"]) and sport not in sports(shown["proposed"])


@pytest.mark.parametrize("sport", ["bike", "swim"])
def test_running_takes_over_softly(plan, sport):
    shown = preview(out=without(sport))

    def runs(version):
        return [s for s in version["sessions"] if s["sport"] == "run"]

    before, after = runs(shown["current"]), runs(shown["proposed"])
    assert sum(s["duration"] for s in after) > sum(s["duration"] for s in before)
    assert len(after) > len(before)
    # La qualité et la sortie longue prévues restent ; ce qui s'ajoute est facile.
    assert sum(s["hard"] for s in after) == sum(s["hard"] for s in before)
    days = [s["date"] for s in after]
    assert len(days) == len(set(days))
    for role in ("run_long", "run_quality"):
        longest = [max(s["duration"] for s in v if s["role"] == role) for v in (before, after)]
        assert longest[1] <= longest[0], role
    easy = [s for s in after if s["role"] == "run_easy"]
    assert easy and all(s["duration"] <= 60 and not s["hard"] for s in easy)


def test_without_bike_nor_swim_running_goes_beyond_ten_percent(plan):
    shown = preview(out=without("bike", "swim"))
    running = [
        sum(s["duration"] for s in shown[v]["sessions"] if s["sport"] == "run")
        for v in ("current", "proposed")
    ]
    assert running[1] > 1.1 * running[0]
    assert shown["proposed"]["minutes"] <= shown["current"]["minutes"]
    assert shown["warnings"] == []


def test_without_swimming_the_upper_body_is_kept(plan):
    shown = preview(out=without("swim"))
    strength = [sports(shown[v]).count("strength") for v in ("current", "proposed")]
    assert strength[1] == strength[0] + 1


def test_without_running_the_hard_work_goes_to_the_bike(plan):
    shown = preview(out=without("run"))
    roles = [s["role"] for s in shown["proposed"]["sessions"]]
    assert "bike_long" in roles and "bike_quality" in roles
    long = {
        v: max(s["duration"] for s in shown[v]["sessions"] if s["role"] == "bike_long")
        for v in ("current", "proposed")
    }
    assert long["proposed"] > 1.5 * long["current"]


def test_no_shoes_means_no_brick_either(plan):
    """Un enchaînement vélo puis course passe pour du vélo, mais demande des chaussures."""
    from training import catalog

    bricks = {e.title for e in catalog.ENTRIES if any(b.sport == "run" for b in e.blocks)}
    for number in range(1, 8):
        monday = (START + timedelta(weeks=number)).isoformat()
        shown = preview(monday, out=without("run"))
        assert not bricks & {s["title"] for s in shown["proposed"]["sessions"]}


def test_some_days_only(plan):
    shown = preview(out={"swim": [1, 2, 3]})
    days = [
        date.fromisoformat(s["date"]).weekday()
        for s in shown["proposed"]["sessions"]
        if s["sport"] == "swim"
    ]
    assert days and not set(days) & {1, 2, 3}


def test_less_time_keeps_the_most_useful(plan):
    shown = preview(minutes=[0, 45, 0, 45, 0, 60, 75])
    sessions = shown["proposed"]["sessions"]
    assert 2 <= len(sessions) < len(shown["current"]["sessions"])
    assert {"run_long", "run_quality"} & {s["role"] for s in sessions}
    by_day = {}
    for s in sessions:
        by_day[s["date"]] = by_day.get(s["date"], 0) + s["duration"]
    limits = {"2026-12-22": 45, "2026-12-24": 45, "2026-12-26": 60, "2026-12-27": 75}
    assert all(minutes <= limits[day] for day, minutes in by_day.items())


def test_nothing_at_all_this_week(plan):
    put(minutes=[0] * 7)
    week = plan.weeks.get(monday=NEXT)
    assert {s.role for s in week.sessions.all()} == {Role.RECOVERY}
    assert week.sessions.count() == 7


def test_everything_absent_leaves_only_recovery(plan):
    shown = preview(out=without("run", "bike", "swim", "strength"))
    assert shown["proposed"]["sessions"] == []


def test_a_tapering_week_is_not_filled_up(plan, clock):
    """À l'affûtage, rien ne remplace : on allège pour de bon."""
    clock["day"] = date(2027, 2, 24)
    client.get("/training/current")
    taper = plan.weeks.filter(phase="taper").first().monday.isoformat()
    shown = preview(taper, out=without("bike"))
    running = [
        sum(s["duration"] for s in shown[v]["sessions"] if s["sport"] == "run")
        for v in ("current", "proposed")
    ]
    assert running[1] <= running[0] * 1.15


# --- L'aperçu et l'application ----------------------------------------------------------


def test_the_preview_writes_nothing(plan):
    before = rows(plan)
    preview(out=without("bike"))
    assert rows(plan) == before and not SpecialWeek.objects.exists()


def test_what_is_applied_is_what_was_shown(plan):
    shown = preview(out=without("bike"))
    put(out=without("bike"))
    week = next(
        w for w in client.get("/training/current").json()["plan"]["weeks"] if w["monday"] == NEXT
    )
    kept = "date title role duration hard content".split()
    stored = sorted([s[k] for k in kept] for s in week["sessions"] if s["role"] != "recovery")
    wanted = sorted([s[k] for k in kept] for s in shown["proposed"]["sessions"])
    assert stored == wanted
    assert week["special"] and "sans vélo" in week["focus"]
    assert len({s["date"] for s in week["sessions"]}) == 7


def test_the_other_weeks_do_not_move(plan):
    others = {w.monday: rows(plan, w.monday) for w in plan.weeks.all()}
    put(out=without("bike", "swim"))
    for monday, before in others.items():
        if monday.isoformat() != NEXT:
            assert rows(plan, monday) == before


def test_a_changed_week_is_not_overwritten_blindly(plan):
    signature = preview(out=without("bike"))["signature"]
    mine = plan.weeks.get(monday=NEXT).sessions.filter(role=Role.SWIM).first()
    client.patch(f"/training/sessions/{mine.id}", json={"title": "À moi"})
    before = rows(plan)
    body = {"out": without("bike"), "signature": signature}
    response = client.put(f"/training/special/{NEXT}", json=body)
    assert response.status_code == 400 and "a changé" in response.json()["detail"]
    assert rows(plan) == before


@pytest.mark.parametrize(
    ("monday", "body", "words"),
    [
        ("2026-12-07", {"out": {"bike": WEEK}}, "passée"),
        ("2026-12-22", {"out": {"bike": WEEK}}, "lundi"),
        ("2028-01-03", {"out": {"bike": WEEK}}, "trop loin"),
        (NEXT, {}, "Dis ce qui manque"),
        (NEXT, {"out": {"bike": []}}, "Dis ce qui manque"),
        (NEXT, {"minutes": [30, 75, 150, 75, 75, 240, 180]}, "Dis ce qui manque"),
    ],
)
def test_refusals_are_readable(plan, monday, body, words):
    response = client.post(f"/training/special/{monday}/preview", json=body)
    assert response.status_code == 400 and words in response.json()["detail"]


def test_an_old_plan_has_no_special_week(plan):
    Plan.objects.update(continuous=False)
    assert client.get(f"/training/special/{NEXT}").status_code == 400


def test_cancelling_an_ordinary_week_is_refused(plan):
    assert client.delete(f"/training/special/{NEXT}").status_code == 400


# --- Annuler ----------------------------------------------------------------------------


@pytest.mark.parametrize(
    "what",
    [
        {"out": without("bike")},
        {"out": without("run", "swim")},
        {"minutes": [0] * 7},
        {"out": {"swim": [1, 2]}, "minutes": [0, 30, 30, 30, 30, 60, 60]},
    ],
)
def test_cancelling_gives_the_original_week_back(plan, what):
    week = plan.weeks.get(monday=NEXT)
    before = rows(plan), (week.phase, week.light, week.focus, week.state, week.inputs)
    put(**what)
    assert rows(plan) != before[0]
    cancel()
    week.refresh_from_db()
    assert (rows(plan), (week.phase, week.light, week.focus, week.state, week.inputs)) == before
    assert not SpecialWeek.objects.exists()
    assert client.get("/training/proposals").json()["proposals"] == []


def test_changing_ones_mind_starts_from_the_original_week(plan):
    before = rows(plan)
    direct = preview(out=without("swim"))["proposed"]
    put(out=without("bike", "run"))
    assert preview(out=without("swim"))["proposed"] == direct
    put(out=without("swim"))
    assert SpecialWeek.objects.count() == 1
    cancel()
    assert rows(plan) == before


def test_what_was_validated_meanwhile_stays(plan, clock):
    put(out=without("bike"))
    clock["day"] = date(2026, 12, 23)
    week = plan.weeks.get(monday=NEXT)
    done = week.sessions.filter(date="2026-12-23").exclude(role=Role.RECOVERY).first()
    client.post(f"/training/sessions/{done.id}/result", json={"result": "done"})
    cancel()
    done.refresh_from_db()
    assert done.result == Result.DONE
    same = week.sessions.filter(date=done.date, sport=done.sport)
    assert same.count() == 1


def test_the_past_does_not_come_back(plan, clock):
    put(out=without("bike", "swim"))
    clock["day"] = date(2026, 12, 25)
    week = plan.weeks.get(monday=NEXT)
    lived = list(week.sessions.filter(date__lt="2026-12-25").values_list("id", "title"))
    cancel()
    assert list(week.sessions.filter(date__lt="2026-12-25").values_list("id", "title")) == lived
    assert week.sessions.filter(date__gte="2026-12-25", sport=Sport.BIKE).exists()


# --- La semaine en cours ----------------------------------------------------------------


def test_only_the_days_left_change(plan):
    """Mercredi : lundi et mardi ne bougent pas, même s'ils ne sont pas validés."""
    current = START.isoformat()
    lived = [r for r in rows(plan, START) if r[1] < date(2026, 12, 16)]
    put(current, out=without("bike"))
    after = rows(plan, START)
    assert [r for r in after if r[1] < date(2026, 12, 16)] == lived
    later = Session.objects.filter(week__monday=START, date__gte="2026-12-16")
    assert not later.filter(sport=Sport.BIKE).exists()
    assert later.exclude(role=Role.RECOVERY).exists()


def test_cancelling_the_current_week_gives_the_days_left_back(plan):
    before = rows(plan, START)
    put(START.isoformat(), out=without("bike"))
    cancel(START.isoformat())
    assert rows(plan, START) == before


def test_what_is_validated_today_stays(plan):
    today = Session.objects.filter(date="2026-12-16").exclude(role=Role.RECOVERY).first()
    client.post(f"/training/sessions/{today.id}/result", json={"result": "done"})
    put(START.isoformat(), out=without(today.sport))
    today.refresh_from_db()
    assert today.result == Result.DONE


def test_a_quality_session_already_lived_is_not_asked_twice(plan):
    quality = Session.objects.get(week__monday=START, role=Role.RUN_QUALITY)
    assert quality.date < date(2026, 12, 16)
    shown = preview(START.isoformat(), out=without("bike"))
    roles = [s["role"] for s in shown["proposed"]["sessions"]]
    assert roles.count("run_quality") == 1


def test_hard_days_stay_apart_from_those_already_lived(plan, clock):
    clock["day"] = date(2026, 12, 16)
    for sport in ("bike", "swim", "strength"):
        shown = preview(START.isoformat(), out=without(sport))
        assert not any("dur" in w for w in shown["warnings"]), shown["warnings"]


# --- Les séances à soi ------------------------------------------------------------------


def mine(plan, role=Role.SWIM, **changes):
    session = plan.weeks.get(monday=NEXT).sessions.filter(role=role).first()
    data = changes or {"title": "À moi"}
    client.patch(f"/training/sessions/{session.id}", json=data)
    session.refresh_from_db()
    return session


def test_a_touched_session_in_the_absent_sport_is_a_question(plan):
    session = mine(plan)
    shown = preview(out=without("swim"))
    assert [c["id"] for c in shown["conflicts"]] == [session.id]
    assert "À moi" in [s["title"] for s in shown["proposed"]["sessions"]]
    dropped = preview(out=without("swim"), drop=[session.id])
    assert "À moi" not in [s["title"] for s in dropped["proposed"]["sessions"]]
    assert dropped["signature"] != shown["signature"]


def test_a_dropped_session_comes_back_when_cancelling(plan):
    session = mine(plan)
    before = rows(plan, NEXT)
    put(drop=[session.id], out=without("swim"))
    assert not Session.objects.filter(pk=session.pk).exists()
    # Changer d'avis garde la question ouverte sur la même séance.
    assert [c["id"] for c in preview(out=without("swim"))["conflicts"]] == [session.id]
    cancel()
    assert rows(plan, NEXT) == before
    session.refresh_from_db()
    assert session.touched


def test_only_conflicting_sessions_can_be_dropped(plan):
    """`drop` ne sert pas à supprimer n'importe quoi."""
    session = mine(plan, Role.RUN_LONG)
    put(drop=[session.id], out=without("swim"))
    assert Session.objects.filter(pk=session.pk).exists()


def test_a_kept_session_holds_its_place(plan):
    session = mine(plan)
    put(out=without("bike"))
    same = Session.objects.filter(date=session.date, sport=Sport.SWIM)
    assert list(same) == [session]


def test_a_touched_session_on_a_closed_day_is_a_question_too(plan):
    session = mine(plan)
    minutes = [75] * 7
    minutes[session.date.weekday()] = 0
    assert [c["id"] for c in preview(minutes=minutes)["conflicts"]] == [session.id]


# --- Dossards ---------------------------------------------------------------------------


def test_a_race_in_the_absent_sport_stays_and_is_announced(plan):
    race("2026-12-27", form="run10", name="Corrida")
    client.get("/training/proposals")
    shown = preview(out=without("run"))
    assert any("Corrida" in w and "reste au plan" in w for w in shown["warnings"])


def test_the_week_of_the_main_race_can_be_special(plan, clock):
    clock["day"] = date(2027, 3, 20)
    client.get("/training/current")
    put("2027-03-22", out=without("swim", "bike"))
    week = plan.weeks.get(monday="2027-03-22")
    assert week.sessions.filter(role=Role.RACE).count() == 1


# --- Avec le reste du plan --------------------------------------------------------------


def test_a_special_week_gets_no_proposal(plan):
    put(out=without("bike"))
    url = f"/training/plans/{plan.id}/settings"
    settings = client.get(url).json() | {"minutes": {"run": 240, "bike": 180, "swim": 90}}
    client.put(url, json=settings)
    mondays = [p["monday"] for p in client.get("/training/proposals").json()["proposals"]]
    assert mondays and NEXT not in mondays


def test_a_special_week_does_not_make_the_next_ones_propose(plan):
    put(out=without("bike", "swim"))
    assert client.get("/training/proposals").json()["proposals"] == []


def test_the_progression_resumes_where_it_was(plan):
    """La semaine d'après garde la charge prévue : une marche sautée n'est pas une règle trahie."""
    put(minutes=[0] * 7)
    body = client.get("/training/current").json()["plan"]
    assert next(c for c in body["checks"] if c["code"] == "ramp")["ok"]
    assert client.get("/training/proposals").json()["proposals"] == []


def test_three_weeks_off_make_the_return_gentler(plan):
    """Une marche, pas trois : après un long arrêt, l'app propose de reprendre plus bas."""
    for week in range(1, 4):
        put((START + timedelta(weeks=week)).isoformat(), minutes=[0] * 7)
    found = client.get("/training/proposals").json()["proposals"]
    assert all(p["proposed"]["minutes"] <= p["current"]["minutes"] for p in found)


def test_a_special_week_lived_does_not_lower_the_plan(plan, clock):
    """Une semaine sans vélo ni piscine, faite : ce n'est pas « moins que prévu »."""
    put(out=without("bike", "swim"))
    plan.weeks.get(number=1).sessions.exclude(role=Role.RECOVERY).update(result=Result.DONE)
    plan.weeks.get(monday=NEXT).sessions.exclude(role=Role.RECOVERY).update(result=Result.DONE)
    clock["day"] = date(2026, 12, 29)
    assert client.get("/training/proposals").json()["proposals"] == []


def test_the_rules_and_the_objective_know_the_special_week(plan):
    put(out=without("bike", "swim"))
    body = client.get("/training/current").json()["plan"]
    week = next(w for w in body["weeks"] if w["monday"] == NEXT)
    assert week["targets"]["bike"] == week["targets"]["swim"] == 0
    assert week["missing"] == {}
    assert [c for c in body["checks"] if not c["ok"] and not c["goal"]] == []


def test_a_special_week_can_be_announced_long_before(plan, clock):
    """Des vacances dans quinze semaines : la semaine naît à part, et sait redevenir ordinaire."""
    far = "2027-04-26"
    shown = preview(far, out=without("bike"))
    assert "bike" in sports(shown["current"]) and "bike" not in sports(shown["proposed"])
    put(far, out=without("bike"))
    season = client.get("/training/season").json()["weeks"]
    row = next(w for w in season if w["monday"] == far)
    assert row["special"] and row["number"] is None
    for _ in range(14):
        clock["day"] += timedelta(weeks=1)
        client.get("/training/current")
    week = plan.weeks.get(monday=far)
    assert not week.sessions.filter(sport=Sport.BIKE).exists()
    assert "sans vélo" in week.focus
    cancel(far)
    assert week.sessions.filter(sport=Sport.BIKE).exists()
    week.refresh_from_db()
    assert "à part" not in week.focus


def test_cancelling_before_the_week_is_detailed(plan):
    far = "2027-04-26"
    before = client.get("/training/season").json()
    put(far, out=without("bike"))
    cancel(far)
    assert client.get("/training/season").json() == before


def test_current_choices_are_readable(plan):
    put(out={"bike": WEEK, "swim": [2, 1, 1]}, minutes=[0, 60, 60, 60, 60, 60, 60])
    shown = client.get(f"/training/special/{NEXT}").json()
    assert shown["active"] and shown["number"] == 2
    assert shown["out"] == {"bike": WEEK, "swim": [1, 2]}
    assert shown["minutes"][0] == 0 and shown["usual"][2] == 150


def test_the_streak_is_untouched(plan):
    from streaks.models import CheckIn

    put(out=without("bike"))
    cancel()
    assert not CheckIn.objects.exists()
    assert services.active_plan().weeks.count() == 8


# --- Recalculer la fin de la semaine en cours ------------------------------------------------

THIS = "2026-12-14"


def refresh():
    response = client.get("/training/week/refresh")
    assert response.status_code == 200, response.json()
    return response.json()


def settings_with(plan, day, slot):
    url = f"/training/plans/{plan.id}/settings"
    data = client.get(url).json()
    data["days"][day]["minutes"] = max(data["days"][day]["minutes"], slot["minutes"])
    data["days"][day]["fixed"] = [slot]
    assert client.put(url, json=data).status_code == 200


def test_nothing_to_refresh_when_settings_did_not_change(plan):
    assert refresh()["unchanged"] is True


def test_a_new_fixed_slot_lands_in_the_current_week(plan):
    before = rows(plan, THIS)
    slot = {"sport": "swim", "label": "Club", "minutes": 60, "time": "19:00:00"}
    settings_with(plan, 4, slot)
    assert rows(plan, THIS) == before
    seen = refresh()
    assert seen["unchanged"] is False
    assert "Club" in [s["title"] for s in seen["proposed"]["sessions"]]
    assert rows(plan, THIS) == before
    response = client.post("/training/week/refresh", json={"signature": seen["signature"]})
    assert response.status_code == 204
    after = rows(plan, THIS)
    assert "Club" in [r[2] for r in after]
    assert [r for r in after if r[1] < date(2026, 12, 16)] == [
        r for r in before if r[1] < date(2026, 12, 16)
    ]
    assert not SpecialWeek.objects.exists()


def test_refresh_keeps_my_sessions(plan):
    mine = Session.objects.filter(week__monday=THIS, date__gte=date(2026, 12, 17)).exclude(
        role=Role.RECOVERY
    )[0]
    client.patch(f"/training/sessions/{mine.id}", json={"title": "À moi"})
    settings_with(plan, 4, {"sport": "swim", "label": "Club", "minutes": 60, "time": None})
    seen = refresh()
    client.post("/training/week/refresh", json={"signature": seen["signature"]})
    assert Session.objects.get(pk=mine.pk).title == "À moi"


def test_refresh_refuses_a_stale_preview(plan):
    signature = refresh()["signature"]
    settings_with(plan, 4, {"sport": "swim", "label": "Club", "minutes": 60, "time": None})
    response = client.post("/training/week/refresh", json={"signature": signature})
    assert response.status_code == 400
