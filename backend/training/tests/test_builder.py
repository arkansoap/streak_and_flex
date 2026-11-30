"""
Le constructeur, jugé par `checks.py` : quelles que soient les réponses, soit le plan tient
toutes ses promesses, soit il est refusé avec un message.
"""

import random
from datetime import date, time, timedelta

import pytest

from training import library
from training.builder import (
    MIN_WEEKS,
    Brief,
    BuilderError,
    CustomTemplate,
    Day,
    FixedSlot,
    SideRace,
    build,
)
from training.checks import Line, WeekLines, check_plan, sport_counts
from training.models import TRIATHLONS, Phase, RaceKind, Role, Sport

START = date(2026, 12, 7)
ORDINARY = (Phase.BASE, Phase.DEVELOP, Phase.SPECIFIC, Phase.TAPER)


def days():
    """La semaine type de Thibault : récupération lundi, doublé mercredi, week-end long."""
    return [
        Day(1, 30),
        Day(1, 75),
        Day(2, 150),
        Day(1, 75),
        Day(1, 60),
        Day(1, 240),
        Day(1, 180),
    ]


def brief(**changes):
    values = {
        "start": START,
        "days": days(),
        "rest_day": 0,
        "minutes": {Sport.RUN: 200, Sport.BIKE: 180, Sport.SWIM: 90},
        "race_kind": RaceKind.MARATHON,
        "race_date": START + timedelta(weeks=16, days=-1),
        "ref_10k": 38 * 60.0,
    }
    return Brief(**{**values, **changes})


def lines(weeks):
    return [
        WeekLines(
            w.number,
            w.monday,
            w.phase,
            w.light,
            [Line(s.date, s.sport, s.role, s.duration, s.hard, s.race_kind) for s in w.sessions],
        )
        for w in weeks
    ]


def failed(weeks):
    return [(c.code, c.weeks) for c in check_plan(lines(weeks)) if not c.ok]


def test_marathon_plan_keeps_every_promise():
    weeks = build(brief())
    assert failed(weeks) == []
    assert len(weeks) == 17
    assert [w.phase for w in weeks[-4:]] == [
        Phase.TAPER,
        Phase.TAPER,
        Phase.RACE,
        Phase.RECOVER,
    ]


def test_standard_week_matches_his_usual_week():
    """Sa semaine type Notion : qualité mardi, vélo long samedi, sortie longue dimanche."""
    week = build(brief())[1]
    by_role = {s.role: s.date.weekday() for s in week.sessions}
    assert by_role[Role.RUN_QUALITY] == 1
    assert by_role[Role.RUN_EASY] == 3
    assert by_role[Role.BIKE_LONG] == 5
    assert by_role[Role.RUN_LONG] == 6
    assert by_role[Role.RECOVERY] == 0
    assert sport_counts(lines([week])[0].lines) == {Sport.SWIM: 2, Sport.BIKE: 2, Sport.RUN: 3}


def test_same_answers_give_the_same_plan():
    first, second = build(brief()), build(brief())
    assert [[(s.date, s.title, s.duration) for s in w.sessions] for w in first] == [
        [(s.date, s.title, s.duration) for s in w.sessions] for w in second
    ]


def test_days_never_exceed_what_is_available():
    b = brief()
    for week in build(b):
        if week.phase not in ORDINARY:
            continue
        for offset, day in enumerate(b.days):
            here = [s for s in week.sessions if (s.date - week.monday).days == offset]
            assert sum(s.duration for s in here) <= day.minutes
            assert len(here) <= max(1, day.sessions)


def test_light_weeks_are_lighter_and_one_in_four():
    weeks = build(brief())
    light = [w.number for w in weeks if w.light]
    assert light and all(n % 4 == 0 for n in light)
    for w in weeks:
        if w.light:
            assert w.minutes < weeks[w.number - 2].minutes


def test_taper_decreases():
    weeks = build(brief())
    peak = max(w.minutes for w in weeks)
    taper = [w.minutes for w in weeks if w.phase == Phase.TAPER]
    assert peak > taper[0] > taper[1]


def test_race_week_imposes_no_swim_bike_or_strength_before_a_run():
    week = next(w for w in build(brief(strength=2)) if w.phase == Phase.RACE)
    assert {s.sport for s in week.sessions} <= {Sport.RUN, Sport.RECOVERY, Sport.RACE}
    race = next(s for s in week.sessions if s.role == Role.RACE)
    assert race.date == START + timedelta(weeks=16, days=-1)
    recover = build(brief())[-1]
    assert all(s.role == Role.RECOVERY for s in recover.sessions)


def test_no_race_plan():
    weeks = build(brief(race_kind="", race_date=None, weeks=8))
    assert len(weeks) == 8
    assert failed(weeks) == []


def test_secondary_race_replaces_the_long_run_and_is_protected():
    day = START + timedelta(weeks=6, days=6)
    weeks = build(brief(side_races=[SideRace(day, RaceKind.HALF, "Semi")]))
    assert failed(weeks) == []
    week = weeks[6]
    assert not any(s.role == Role.RUN_LONG for s in week.sessions)
    assert not any(s.hard for s in week.sessions if s.date == day - timedelta(days=1))
    assert not any(s.hard for s in weeks[7].sessions if s.date == day + timedelta(days=1))


def test_secondary_triathlon_counts_for_the_three_sports():
    day = START + timedelta(weeks=6, days=6)
    weeks = build(brief(side_races=[SideRace(day, RaceKind.TRI_L, "Tri L")]))
    assert failed(weeks) == []


def test_fixed_club_slots_are_kept_every_ordinary_week():
    d = days()
    d[2] = Day(2, 150, [FixedSlot(Sport.SWIM, "Club natation", 60, time(19, 0))])
    weeks = build(brief(days=d))
    assert failed(weeks) == []
    for week in weeks:
        club = [s for s in week.sessions if s.title == "Club natation"]
        assert len(club) == (1 if week.phase in ORDINARY else 0)
        assert all(s.time == time(19, 0) and s.duration == 60 for s in club)


def test_race_on_a_monday_protects_the_sunday_before():
    day = START + timedelta(weeks=6)
    weeks = build(brief(side_races=[SideRace(day, RaceKind.HALF, "")]))
    assert failed(weeks) == []
    assert not any(s.hard for s in weeks[5].sessions if s.date == day - timedelta(days=1))


def test_hard_club_slot_next_to_a_race_is_eased():
    d = days()
    d[3] = Day(1, 75, [FixedSlot(Sport.RUN, "Piste", 60, time(19, 0), hard=True)])
    race = START + timedelta(weeks=6, days=4)
    weeks = build(brief(days=d, side_races=[SideRace(race, RaceKind.RUN10, "")]))
    assert failed(weeks) == []
    club = [s for s in weeks[6].sessions if s.title == "Piste"][0]
    assert not club.hard and "souple" in club.content
    assert [s for s in weeks[5].sessions if s.title == "Piste"][0].hard


def test_custom_template_is_used_when_it_fits():
    mine = CustomTemplate(Role.RUN_QUALITY, [], "Ma séance", "Piste.", 60)
    too_long = CustomTemplate(Role.RUN_QUALITY, [], "Trop longue", "", 200)
    titles = [s.title for w in build(brief(templates=[mine, too_long])) for s in w.sessions]
    assert "Ma séance" in titles
    assert "Trop longue" not in titles


def test_shortened_session_keeps_its_text_in_step():
    """L'écrêtage raccourcit une séance : le texte doit annoncer la même durée."""
    for week in build(brief(minutes={Sport.RUN: 330, Sport.BIKE: 300, Sport.SWIM: 120})):
        for s in week.sessions:
            if s.role in (Role.RUN_LONG, Role.RUN_EASY, Role.BIKE_EASY) and not s.race_kind:
                assert s.content.startswith(f"{s.duration}'"), (s.title, s.duration, s.content)


@pytest.mark.parametrize(
    ("changes", "words"),
    [
        ({"days": [Day(1, 30), *[Day(1, 60)] * 2, *[Day(0, 0)] * 4]}, "Impossible de caser"),
        ({"race_date": START + timedelta(days=10)}, "trop proche"),
        ({"race_date": START + timedelta(weeks=70)}, "trop loin"),
        ({"race_kind": ""}, "type de la course"),
        ({"minutes": {}}, "volume actuel"),
        ({"start": START + timedelta(days=1)}, "lundi"),
        ({"race_date": None}, "date de la course"),
    ],
)
def test_impossible_answers_are_explained(changes, words):
    with pytest.raises(BuilderError, match=words):
        build(brief(**changes))


def test_fixed_slot_on_the_rest_day_is_refused():
    d = days()
    d[0] = Day(1, 60, [FixedSlot(Sport.SWIM, "Club", 60)])
    with pytest.raises(BuilderError, match="jour de récupération"):
        build(brief(days=d))


def test_random_answers_are_either_kept_or_refused():
    """Quatre cents réponses au hasard (graine fixe) : jamais de plan qui trahit une contrainte."""
    rng = random.Random(20261130)
    built = 0
    for _ in range(400):
        rest = rng.randrange(7)
        week = []
        for index in range(7):
            count = 0 if index == rest else rng.choice([1, 1, 1, 2, 2, 0])
            week.append(Day(count, count * rng.choice([45, 60, 90, 120, 180])))
        if rng.random() < 0.4:
            index = rng.choice([i for i in range(7) if i != rest])
            sport = rng.choice([Sport.SWIM, Sport.BIKE, Sport.RUN])
            week[index] = Day(2, 150, [FixedSlot(sport, "Club", 60, hard=rng.random() < 0.3)])
        kind = rng.choice([*RaceKind.values, ""])
        count = rng.randint(MIN_WEEKS, 30)
        race = START + timedelta(weeks=count - 1, days=rng.choice([5, 6, 2, 0])) if kind else None
        b = Brief(
            start=START,
            days=week,
            rest_day=rest,
            minutes={
                Sport.RUN: rng.choice([60, 150, 300]),
                Sport.BIKE: rng.choice([0, 120, 300]),
                Sport.SWIM: rng.choice([0, 60, 120]),
            },
            weeks=count,
            race_kind=kind,
            race_date=race,
            ref_10k=rng.choice([None, 2280.0, 3300.0]),
            emphasis=rng.choice(["", Sport.RUN, Sport.SWIM, Sport.BIKE]),
            strength=rng.choice([0, 1, 2]),
            side_races=(
                [
                    SideRace(
                        START + timedelta(days=rng.randrange(35)), rng.choice(RaceKind.values), ""
                    )
                ]
                if rng.random() < 0.5 and count > 6
                else []
            ),
            trail=rng.random() < 0.3,
        )
        try:
            weeks = build(b)
        except BuilderError:
            continue
        built += 1
        assert failed(weeks) == [], b
        for w in weeks:
            if w.phase in ORDINARY:
                for offset, day in enumerate(b.days):
                    total = sum(
                        s.duration
                        for s in w.sessions
                        if (s.date - w.monday).days == offset and s.role != Role.RECOVERY
                    )
                    assert total <= day.minutes, (b, w.number, offset)
    assert built > 60


def test_parse_time():
    assert library.parse_time("38:00", 10) == 2280
    assert library.parse_time("1:20:00", 21.0975) == 4800
    assert library.parse_time("2h59", 42.195) == 10740
    assert library.parse_time("2:59", 42.195) == 10740
    assert library.parse_time("", 10) is None
    for bad in ("abc", "1:2:3:4", "5:00", "38"):
        with pytest.raises(library.TimeError):
            library.parse_time(bad, 10)


def test_paces_match_his_known_references():
    """10 km en 38' : marathon vers 4'09/km, son plan vise 4'10."""
    paces = library.build_paces(2280, RaceKind.MARATHON, None)
    assert 245 <= paces.table["marathon"] <= 252
    goal = library.build_paces(2280, RaceKind.MARATHON, 10740)
    assert library.format_pace(goal.table["race"]) == "4'15"
    assert "4'15/km" in goal.text("race")
    assert "/km" not in library.build_paces(None, "", None).text("10k")


def test_triathlon_set():
    assert RaceKind.TRI_M in TRIATHLONS and RaceKind.TRAIL not in TRIATHLONS
