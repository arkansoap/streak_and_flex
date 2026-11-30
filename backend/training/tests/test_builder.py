"""
Le constructeur, jugé par `checks.py` : quelles que soient les réponses, soit le plan tient
toutes ses promesses, soit il est refusé avec un message.
"""

import random
from datetime import date, time, timedelta

import pytest

from training import blocks, catalog, library
from training.builder import (
    MIN_WEEKS,
    Brief,
    BuilderError,
    Day,
    FixedSlot,
    SideRace,
    build,
)
from training.checks import Line, WeekLines, check_plan, sport_counts
from training.models import ROLE_SPORT, TRIATHLONS, Phase, RaceKind, Role, Sport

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


def own(title, value, **more):
    body = [catalog.effort(value, "easy")]
    return blocks.Entry(f"m-{title}", Role.RUN_QUALITY, title, body, **more)


def with_bank(*entries, **changes):
    return build(brief(library=[*catalog.ENTRIES, *entries], **changes))


def titles(weeks):
    return [s.title for w in weeks for s in w.sessions]


def test_own_session_is_used_when_it_fits():
    weeks = with_bank(own("Ma séance", 55, favorite=True), own("Trop longue", 200))
    assert "Ma séance" in titles(weeks)
    assert "Trop longue" not in titles(weeks)


@pytest.mark.parametrize("usage", ["manual", "off"])
def test_only_sessions_open_to_plans_are_proposed(usage):
    assert "Ma séance" not in titles(with_bank(own("Ma séance", 55, usage=usage, favorite=True)))


def test_a_session_waits_three_weeks_before_coming_back():
    """Sauf quand un type n'en a pas assez pour tourner : ici la qualité en phase de base."""
    weeks = build(brief())
    for role in (Role.RUN_QUALITY, Role.SWIM):
        seen = {}
        for week in weeks:
            for s in week.sessions:
                if s.role == role and s.template_key:
                    gap = week.number - seen.get(s.template_key, -9)
                    assert gap >= 3, (s.title, week.number)
                    seen[s.template_key] = week.number


def test_the_two_swims_of_a_week_have_different_themes():
    for week in build(brief()):
        themes = [
            blocks.focus(s.entry.blocks, s.role)
            for s in week.sessions
            if s.role == Role.SWIM and s.entry.key
        ]
        assert len(themes) == len(set(themes)), week.number


def test_favorites_come_back_more_often():
    def count(favorite):
        mine = own("Ma séance", 55, favorite=favorite, phases=[Phase.DEVELOP, Phase.SPECIFIC])
        return titles(with_bank(mine, race_date=START + timedelta(weeks=30, days=-1))).count(
            "Ma séance"
        )

    assert count(True) > count(False) > 0


def test_a_hard_bike_session_never_lands_next_to_a_hard_day():
    """Le défaut d'avant : une séance ajoutée en « vélo souple » n'était jamais vue comme dure."""
    hard = blocks.Entry(
        "m-hard",
        Role.BIKE_EASY,
        "Intervalles vélo",
        [catalog.effort(10, "easy"), catalog.reps(5, 3, "min", "vo2", 2, "min")],
        favorite=True,
    )
    assert hard.is_hard
    weeks = build(brief(library=[hard]))
    assert failed(weeks) == []
    assert "Intervalles vélo" not in titles(weeks)
    # Une semaine où un jour est libre de tout effort dur à côté : elle y est acceptée.
    d = days()
    d[3] = Day(2, 150)
    open_week = build(brief(days=d, library=[hard], emphasis=Sport.BIKE, strength=0))
    assert failed(open_week) == []


def test_triathlon_gets_a_bike_quality_session():
    weeks = build(brief(race_kind=RaceKind.TRI_M))
    assert failed(weeks) == []
    assert any(s.role == Role.BIKE_QUALITY for w in weeks for s in w.sessions)
    assert not any(
        s.role == Role.BIKE_QUALITY for w in weeks if w.phase == Phase.BASE for s in w.sessions
    )


def test_an_empty_bank_still_gives_a_plan():
    weeks = build(brief(library=[]))
    assert failed(weeks) == []
    assert all(s.duration for w in weeks for s in w.sessions if s.role != Role.RACE)


def test_sessions_match_their_blocks():
    """Durée, texte et blocs disent la même chose, y compris après l'écrêtage."""
    b = brief(minutes={Sport.RUN: 330, Sport.BIKE: 300, Sport.SWIM: 120})
    for week in build(b):
        for s in week.sessions:
            if s.entry:
                assert s.duration == blocks.total_minutes(s.blocks, s.role, 0, b.refs)
                assert s.content == "\n".join(blocks.lines(s.blocks, s.role, b.refs))


def test_quality_sessions_grow_with_the_volume():
    small = build(brief(minutes={Sport.RUN: 120, Sport.BIKE: 120, Sport.SWIM: 60}))
    large = build(brief(minutes={Sport.RUN: 300, Sport.BIKE: 120, Sport.SWIM: 60}))

    def quality(weeks):
        return sum(s.duration for w in weeks for s in w.sessions if s.role == Role.RUN_QUALITY)

    assert quality(large) > quality(small)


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


def random_bank(rng):
    """Une banque au hasard : séances d'origine en vrac, plus des séances libres, dures ou non."""
    entries = rng.sample(catalog.ENTRIES, 25)
    for index in range(10):
        body = [catalog.effort(rng.choice([20, 45, 90]), "easy", to=rng.choice([None, 150]))]
        entries.append(
            blocks.Entry(
                f"m{index}",
                rng.choice([r for r in catalog.FALLBACKS if r != Role.STRENGTH]),
                f"Perso {index}",
                body,
                favorite=rng.random() < 0.5,
                hard=rng.choice([None, True, False]),
            )
        )
    return [
        e
        for e in entries
        if all(
            b.zone in blocks.ZONES[b.sport or ROLE_SPORT[e.role]] or not b.zone for b in e.blocks
        )
    ]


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
            library=rng.choice([catalog.ENTRIES, catalog.ENTRIES, random_bank(rng), []]),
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
    refs = blocks.References(run_10k=2280, race_kind=RaceKind.MARATHON)
    assert 245 <= refs.run_pace("marathon") <= 252
    goal = blocks.References(run_10k=2280, race_kind=RaceKind.MARATHON, goal=10740)
    assert library.format_pace(goal.run_pace("race")) == "4'15"
    assert goal.pace_text(Sport.RUN, "race") == "4'15/km"
    assert "/km" not in blocks.NO_REFERENCES.pace_text(Sport.RUN, "10k")


def test_triathlon_set():
    assert RaceKind.TRI_M in TRIATHLONS and RaceKind.TRAIL not in TRIATHLONS
