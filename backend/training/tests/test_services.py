"""Validation vers le streak, déplacements, récupération automatique, et contrat de l'API."""

from datetime import date, timedelta

import pytest

from config.api import api
from config.testing import LoggedInClient
from streaks.models import CheckIn, Streak
from training import services
from training.models import DayMark, Phase, Plan, Race, Result, Role, Session, Sport, Week

client = LoggedInClient(api)
MONDAY = date(2026, 11, 30)
TODAY = date(2026, 12, 9)


@pytest.fixture(autouse=True)
def frozen_today(monkeypatch):
    """Un mercredi, en semaine 2 d'un plan commencé le lundi 30 novembre."""
    monkeypatch.setattr("training.services.today", lambda: TODAY)
    monkeypatch.setattr("streaks.services.today", lambda: TODAY)


@pytest.fixture
def streak(db):
    return Streak.objects.create(
        name="RRC",
        period="day",
        full_label="La séance prévue au plan",
        simplified_label="30 min de CAP",
        minimum_label="15 min à la maison",
        start_date=MONDAY,
    )


@pytest.fixture
def plan(streak):
    plan = Plan.objects.create(title="Test", start_date=MONDAY, streak=streak)
    for number in (1, 2, 3):
        Week.objects.create(
            plan=plan,
            number=number,
            monday=MONDAY + timedelta(weeks=number - 1),
            phase=Phase.BASE,
        )
    return plan


def add(plan, day=TODAY, role=Role.RUN_EASY, **kwargs):
    data = {"date": day, "role": role, "title": "Séance", "duration": 45, **kwargs}
    return services.add_session(plan, data)


def level(streak, day=TODAY):
    checkin = CheckIn.objects.filter(streak=streak, date=day).first()
    return checkin.level if checkin else None


@pytest.mark.parametrize(
    ("result", "expected"),
    [(Result.DONE, 3), (Result.ADAPTED, 2), (Result.MINIMUM, 1), (Result.SKIPPED, None)],
)
def test_result_checks_the_streak(plan, streak, result, expected):
    services.set_result(add(plan), result)
    assert level(streak) == expected


def test_recovery_done_is_worth_the_full_level(plan, streak):
    session = add(plan, role=Role.RECOVERY)
    services.set_result(session, Result.DONE)
    assert level(streak) == 3


def test_best_session_of_the_day_wins(plan, streak):
    first, second = add(plan), add(plan, role=Role.SWIM)
    services.set_result(first, Result.MINIMUM)
    services.set_result(second, Result.DONE)
    assert level(streak) == 3
    services.set_result(second, Result.TODO)
    assert level(streak) == 1
    services.set_result(first, Result.TODO)
    assert level(streak) is None
    assert not DayMark.objects.exists()


def test_validation_never_lowers_a_manual_check(plan, streak):
    CheckIn.objects.create(streak=streak, date=TODAY, level=3, note="à la main")
    session = add(plan)
    services.set_result(session, Result.MINIMUM)
    assert level(streak) == 3
    services.set_result(session, Result.TODO)
    assert level(streak) == 3
    assert CheckIn.objects.get().note == "à la main"


def test_undo_gives_back_the_manual_check(plan, streak):
    CheckIn.objects.create(streak=streak, date=TODAY, level=1, note="étirements")
    session = add(plan)
    services.set_result(session, Result.DONE)
    assert level(streak) == 3
    services.set_result(session, Result.TODO)
    assert level(streak) == 1
    assert CheckIn.objects.get().note == "étirements"


def test_manual_change_after_validation_becomes_the_base(plan, streak):
    session = add(plan)
    services.set_result(session, Result.DONE)
    CheckIn.objects.update(level=2)
    services.set_result(session, Result.TODO)
    assert level(streak) == 2


def test_changing_the_result_follows(plan, streak):
    session = add(plan)
    services.set_result(session, Result.DONE)
    services.set_result(session, Result.SKIPPED)
    assert level(streak) is None


def test_past_session_checks_its_own_day(plan, streak):
    yesterday = TODAY - timedelta(days=1)
    services.set_result(add(plan, day=yesterday), Result.DONE)
    assert level(streak, yesterday) == 3
    assert level(streak) is None


def test_future_session_cannot_be_validated(plan):
    with pytest.raises(services.TrainingError, match="à venir"):
        services.set_result(add(plan, day=TODAY + timedelta(days=1)), Result.DONE)


def test_without_streak_or_with_an_archived_one_validation_still_works(plan, streak):
    streak.archived_at = "2026-12-01T00:00:00Z"
    streak.save()
    plan.refresh_from_db()
    services.set_result(add(plan), Result.DONE)
    assert level(streak) is None
    plan.streak = None
    plan.save()
    services.set_result(add(plan), Result.DONE)


def test_moving_keeps_both_days_filled(plan):
    session = add(plan)
    tomorrow = TODAY + timedelta(days=1)
    add(plan, day=tomorrow, role=Role.RECOVERY, title="Récup")
    Session.objects.filter(date=tomorrow).update(auto=True)
    services.update_session(session, {"date": tomorrow})
    assert [s.title for s in Session.objects.filter(date=tomorrow)] == ["Séance"]
    left = Session.objects.get(date=TODAY)
    assert left.role == Role.RECOVERY and left.auto
    session.refresh_from_db()
    assert session.planned_date == TODAY


def test_moving_to_another_week_changes_week(plan):
    session = services.update_session(add(plan), {"date": TODAY + timedelta(days=7)})
    assert session.week.number == 3
    with pytest.raises(services.TrainingError, match="hors du plan"):
        services.update_session(session, {"date": TODAY + timedelta(days=60)})


def test_a_recovery_chosen_by_hand_is_kept(plan):
    add(plan, role=Role.RECOVERY, title="Ma récup")
    add(plan)
    assert Session.objects.filter(title="Ma récup").exists()


def test_handled_session_is_locked(plan):
    session = services.set_result(add(plan), Result.DONE)
    for action in (
        lambda: services.update_session(session, {"title": "Autre"}),
        lambda: services.delete_session(session),
    ):
        with pytest.raises(services.TrainingError, match="annule d'abord"):
            action()


def test_deleting_leaves_a_recovery(plan):
    services.delete_session(add(plan))
    assert Session.objects.get(date=TODAY).sport == Sport.RECOVERY


def test_late_and_completion_ignore_recovery(plan):
    past = TODAY - timedelta(days=2)
    late = add(plan, day=past)
    add(plan, day=past - timedelta(days=1), role=Role.RECOVERY)
    services.set_result(add(plan, role=Role.SWIM), Result.ADAPTED)
    body = client.get("/training/today").json()
    assert [s["id"] for s in body["late"]] == [late.id]
    assert body["plan"]["completion"] == {"due": 2, "done": 1, "full": 0, "rate": 0.5}
    assert body["week"] == 2


def race(day="2027-01-31", status="main", form="run10", **changes):
    """Un dossard sur route, principal par défaut."""
    km = {"run10": 10.0, "half": 21.0975, "marathon": 42.195}.get(form)
    values = {"discipline": "road", "distance_km": km, "name": "", **changes}
    return Race.objects.create(date=date.fromisoformat(day), status=status, form=form, **values)


def ultra(day, status="side", **changes):
    values = {"discipline": "trail", "distance_km": 110.0, "elevation": 5000, **changes}
    return race(day, status, "trail", **values)


def brief(**changes):
    data = client.get("/training/defaults").json()
    return {**data, "title": "Marathon", "start": "2026-12-14", "weeks": 6, **changes}


@pytest.mark.django_db
def test_defaults_know_the_planned_streaks(streak):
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
    data = client.get("/training/defaults").json()
    assert [d["busy"] for d in data["days"]][1] == ["Lindy Hop"]
    assert data["streak_id"] == streak.id
    assert data["start"] == "2026-12-14"


@pytest.mark.django_db
def test_created_plan_is_the_previewed_one(streak):
    race(goal_seconds=2310)
    payload = brief(ref_10k="40:00")
    preview = client.post("/training/preview", json=payload)
    assert preview.status_code == 200, preview.json()
    assert all(c["ok"] for c in preview.json()["checks"])
    created = client.post("/training/plans", json=payload)
    assert created.status_code == 201, created.json()

    def rows(weeks):
        return [[(s["date"], s["title"], s["duration"]) for s in w["sessions"]] for w in weeks]

    def unordered(weeks):
        return [sorted(week) for week in rows(weeks)]

    body = created.json()
    assert unordered(body["weeks"]) == unordered(preview.json()["weeks"])
    assert all(c["ok"] for c in body["checks"])
    assert body["streak"]["name"] == "RRC"
    assert body["days_to_race"] == 53
    assert Plan.objects.get().brief["ref_10k"] == "40:00"


@pytest.mark.django_db
def test_one_active_plan_then_archive_and_restore():
    first = client.post("/training/plans", json=brief()).json()
    r = client.post("/training/plans", json=brief())
    assert r.status_code == 400 and "déjà en cours" in r.json()["detail"]
    r = client.patch(f"/training/plans/{first['id']}", json={"archived": True})
    assert r.json()["archived"] is True
    assert client.get("/training/current").json() == {"plan": None}
    second = client.post("/training/plans", json=brief())
    assert second.status_code == 201
    r = client.patch(f"/training/plans/{first['id']}", json={"archived": False})
    assert r.status_code == 400
    assert len(client.get("/training/plans?archived=true").json()) == 1
    assert client.delete(f"/training/plans/{first['id']}").status_code == 204


@pytest.mark.django_db
def test_plan_with_a_result_cannot_be_deleted(plan):
    services.set_result(add(plan), Result.DONE)
    r = client.delete(f"/training/plans/{plan.id}")
    assert r.status_code == 400 and "archive" in r.json()["detail"]
    assert client.get(f"/training/plans/{plan.id}").json()["deletable"] is False


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("changes", "words"),
    [
        ({"title": " "}, "nom"),
        ({"ref_10k": "bonjour"}, "illisible"),
        ({"start": "2026-12-07"}, "aujourd'hui"),
        ({"race_id": 999}, "Dossard introuvable"),
        ({"streak_id": 999}, "Streak introuvable"),
    ],
)
def test_bad_answers_are_readable(changes, words):
    r = client.post("/training/plans", json=brief(**changes))
    assert r.status_code == 400
    assert words in r.json()["detail"]
    assert not Plan.objects.exists()


@pytest.mark.django_db
def test_session_routes(plan):
    r = client.post(
        f"/training/plans/{plan.id}/sessions",
        json={"date": TODAY.isoformat(), "role": "swim", "title": "Nage", "duration": 40},
    )
    assert r.status_code == 201, r.json()
    sid = r.json()["id"]
    r = client.patch(f"/training/sessions/{sid}", json={"duration": 50, "time": "19:00"})
    assert r.json()["duration"] == 50 and r.json()["time"] == "19:00:00"
    r = client.post(f"/training/sessions/{sid}/result", json={"result": "done", "note": "bien"})
    assert r.json()["result"] == "done" and r.json()["note"] == "bien"
    assert client.patch(f"/training/sessions/{sid}", json={"duration": 10}).status_code == 400
    client.post(f"/training/sessions/{sid}/result", json={"result": "todo"})
    assert client.delete(f"/training/sessions/{sid}").status_code == 204


@pytest.mark.django_db
def test_edited_week_shows_what_is_missing(plan):
    add(plan, role=Role.SWIM)
    week = client.get("/training/current").json()["plan"]["weeks"][1]
    assert week["counts"] == {"swim": 1, "bike": 0, "run": 0}
    assert week["missing"] == {"swim": 1, "bike": 2, "run": 3}


@pytest.mark.django_db
def test_advice_warns_about_a_hard_goal_and_a_low_volume():
    race("2027-03-28", form="marathon", goal_seconds=10200)
    payload = brief(ref_10k="45:00", minutes={"run": 20, "bike": 0, "swim": 0})
    notes = " ".join(client.post("/training/preview", json=payload).json()["advice"])
    assert "ambitieux" in notes and "première semaine" in notes and "court pour" in notes


# --- L'assistant et les dossards --------------------------------------------------------


def preview(**changes):
    response = client.post("/training/preview", json=brief(**changes))
    assert response.status_code == 200, response.json()
    return response.json()


def names(shown):
    return [m["name"] for m in shown["marks"]]


@pytest.mark.django_db
def test_the_assistant_proposes_the_next_main_race():
    race("2026-12-10", name="Trop tôt")
    race("2027-05-30", name="Loin")
    wanted = race("2027-02-28", name="Prochain")
    race("2027-01-31", status="side", name="Secondaire")
    assert client.get("/training/defaults").json()["race_id"] == wanted.id


@pytest.mark.django_db
def test_every_firm_race_of_the_period_counts():
    goal = race("2027-03-28", form="marathon", name="Marathon")
    race("2027-01-31", "side", name="10 km")
    race("2027-02-14", "maybe", name="Envisagé")
    race("2027-04-04", "side", name="Semaine d'après")
    race("2027-06-01", "side", name="Après le plan")
    ultra("2026-12-06", name="Juste avant")
    race("2026-10-01", "side", name="Il y a longtemps")
    shown = preview(race_id=goal.id)
    assert names(shown) == ["Marathon", "Juste avant", "10 km", "Semaine d'après"]
    assert "Envisagé" in names(preview(race_id=goal.id, with_maybe=True))
    assert [m["main"] for m in shown["marks"]] == [True, False, False, False]


@pytest.mark.django_db
def test_a_plan_without_goal_still_respects_the_races():
    race("2027-01-10", "side", form="marathon", name="Marathon")
    shown = preview(race_id=None, weeks=8)
    assert names(shown) == ["Marathon"]
    assert any(s["role"] == "race" for w in shown["weeks"] for s in w["sessions"])
    assert all(c["ok"] or c["goal"] for c in shown["checks"])


@pytest.mark.django_db
def test_a_firm_race_wins_over_a_considered_one_the_same_day():
    race("2027-01-10", "maybe", name="Peut-être")
    race("2027-01-10", "side", name="Sûr")
    assert names(preview(race_id=None, weeks=8, with_maybe=True)) == ["Sûr"]


@pytest.mark.django_db
def test_a_main_race_too_close_is_explained():
    goal = race("2026-12-27", form="marathon")
    response = client.post("/training/preview", json=brief(race_id=goal.id))
    assert response.status_code == 400 and "trop proche" in response.json()["detail"]


@pytest.mark.django_db
def test_the_weight_imposed_by_hand_drives_the_plan():
    goal = race("2027-05-30", form="marathon")
    other = race("2027-02-28", "side", form="half")

    def rows():
        weeks = preview(race_id=goal.id)["weeks"]
        return [(s["date"], s["duration"]) for w in weeks for s in w["sessions"]]

    before = rows()
    Race.objects.filter(pk=other.pk).update(weight="huge")
    assert rows() != before


@pytest.mark.django_db
def test_advice_about_races():
    goal = race("2027-05-30", form="marathon", name="Marathon")
    ultra("2027-04-18", name="Ultra", weekend_minutes=420)
    closed = brief()["days"]
    closed[5] = closed[5] | {"limit": 0}
    notes = " ".join(preview(race_id=goal.id, days=closed)["advice"])
    assert "0 week-end choc posé sur 3" in notes
    assert "moins de 12 semaines avant" in notes


@pytest.mark.django_db
def test_advice_says_what_time_leaves_out():
    short = [d | {"minutes": 45, "limit": 1} for d in brief()["days"]]
    notes = " ".join(preview(race_id=None, days=short, strength=2)["advice"])
    assert "Le renfo demandé ne tient que" in notes


@pytest.mark.django_db
def test_a_saved_plan_keeps_its_races_even_if_they_change():
    goal = race("2027-05-30", form="marathon", goal_seconds=10740, name="Marathon")
    other = ultra("2027-02-28", name="Ultra")
    created = client.post("/training/plans", json=brief(race_id=goal.id)).json()
    assert created["race_kind"] == "marathon" and created["race_date"] == "2027-05-30"
    calm = [w["number"] for w in created["weeks"] if w["exempt"]]
    assert len(calm) > 6
    other.delete()
    goal.delete()
    again = client.get("/training/current").json()["plan"]
    assert [w["number"] for w in again["weeks"] if w["exempt"]] == calm
    assert all(c["ok"] or c["goal"] for c in again["checks"])
    refs = services.plan_references(Plan.objects.get())
    assert refs.goal == 10740 and refs.race_distance == 42.195


@pytest.mark.django_db
def test_a_plan_from_before_the_races_is_still_readable(plan):
    """Son plan « marathon sub3 » : réponses à l'ancien format, sans dossards."""
    plan.brief = {"ref_10k": "42:00", "goal_time": "2h59", "side_races": []}
    plan.race_kind = "marathon"
    plan.save()
    add(plan, role=Role.RUN_QUALITY)
    assert client.get("/training/current").status_code == 200
    refs = services.plan_references(plan)
    assert refs.goal == 10740 and refs.run_10k == 2520


@pytest.mark.django_db
def test_preview_writes_nothing():
    goal = race("2027-03-28", form="marathon")
    preview(race_id=goal.id)
    assert not Plan.objects.exists() and Race.objects.count() == 1


@pytest.mark.django_db
def test_preview_works_while_a_plan_is_running(plan):
    goal = race("2027-03-28", form="marathon")
    assert preview(race_id=goal.id)["weeks"]
    response = client.post("/training/plans", json=brief(race_id=goal.id))
    assert response.status_code == 400 and "déjà en cours" in response.json()["detail"]


@pytest.mark.django_db
def test_a_race_just_after_the_plan_is_announced():
    """Le défaut : l'éco-trail en principal, Chinon quinze jours après disparaissait sans un mot."""
    goal = race("2027-03-20", form="marathon", name="Éco-trail")
    race("2027-04-04", "side", form="marathon", name="Chinon")
    race("2027-04-11", "maybe", name="Peut-être")
    race("2027-12-05", "side", name="Très loin")
    notes = " ".join(preview(race_id=goal.id)["advice"])
    assert "Chinon" in notes and "04/04/2027" in notes and "après la fin du plan" in notes
    assert "Peut-être" not in notes and "Très loin" not in notes
    assert "Peut-être" in " ".join(preview(race_id=goal.id, with_maybe=True)["advice"])
