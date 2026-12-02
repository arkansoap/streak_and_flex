"""
Le constructeur, jugé par `checks.py` : quelles que soient les réponses et les dossards, aucune
règle n'est trahie. Les objectifs (2/2/3) se tiennent quand le temps le permet.
"""

import random
from collections import Counter
from dataclasses import replace
from datetime import date, time, timedelta

import pytest

from training import blocks, catalog, layout, library, races, season
from training.builder import (
    MIN_WEEKS,
    Brief,
    BuilderError,
    Day,
    Event,
    FixedSlot,
    PastWeek,
    build,
    extend,
)
from training.checks import Line, Mark, WeekLines, check_plan, sport_counts
from training.models import ROLE_SPORT, TRIATHLONS, Phase, Race, RaceKind, Role, Sport

START = date(2026, 12, 7)
ORDINARY = (Phase.BASE, Phase.DEVELOP, Phase.SPECIFIC, Phase.TAPER)


def days():
    """La semaine type de Thibault : récupération lundi, doublé mercredi, week-end long."""
    return [Day(30), Day(75), Day(150), Day(75), Day(60), Day(240), Day(180)]


def brief(**changes):
    values = {
        "start": START,
        "days": days(),
        "rest_day": 0,
        "minutes": {Sport.RUN: 200, Sport.BIKE: 180, Sport.SWIM: 90},
        "main": main(),
        "ref_10k": 38 * 60.0,
    }
    return Brief(**{**values, **changes})


def main(kind=RaceKind.MARATHON, weeks=16, days=-1, weight="big", weekend=None):
    """La course principale, par défaut un dimanche, seize semaines après le début."""
    return Event(START + timedelta(weeks=weeks, days=days), kind, "", weight, weekend, main=True)


def side(week, weight="light", kind=RaceKind.HALF, weekday=6, weekend=None, name=""):
    """Un dossard secondaire, dans la semaine `week` du plan (la première porte le numéro 1)."""
    day = START + timedelta(weeks=week - 1, days=weekday)
    return Event(day, kind, name, weight, weekend)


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


def marks(b):
    return [Mark(e.date, e.weight, e.main, e.weekend, e.kind) for e in b.events]


def failed(weeks, b=None):
    checks = check_plan(lines(weeks), marks(b) if b else None)
    return [(c.code, c.weeks) for c in checks if not c.ok and not c.goal]


def unmet(weeks, b=None):
    checks = check_plan(lines(weeks), marks(b) if b else None, b.runs if b else 5)
    return [week for c in checks if c.goal for week in c.weeks]


def day_of(week, session):
    return (session.date - week.monday).days


def test_marathon_plan_keeps_every_promise():
    weeks = build(brief())
    assert failed(weeks) == [] and unmet(weeks) == []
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
    by_role = {s.role: s.date.weekday() for s in week.sessions if not s.extra}
    assert by_role[Role.RUN_QUALITY] == 1
    assert by_role[Role.BIKE_LONG] == 5
    assert by_role[Role.RUN_LONG] == 6
    assert by_role[Role.RECOVERY] == 0
    found = sport_counts(lines([week])[0].lines)
    assert found[Sport.SWIM] >= 2 and found[Sport.BIKE] >= 2 and found[Sport.RUN] >= 3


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
            assert sum(s.duration for s in here if s.role != Role.RECOVERY) <= day.minutes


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
    weeks = build(brief(main=None, weeks=8))
    assert len(weeks) == 8
    assert failed(weeks) == []


def test_secondary_race_replaces_the_long_run_and_is_protected():
    race = side(7)
    day, b = race.date, brief(sides=[race])
    weeks = build(b)
    assert failed(weeks, b) == []
    week = weeks[6]
    assert not any(s.role == Role.RUN_LONG for s in week.sessions)
    assert not any(s.hard for s in week.sessions if s.date == day - timedelta(days=1))
    assert not any(s.hard for s in weeks[7].sessions if s.date == day + timedelta(days=1))


def test_secondary_triathlon_counts_for_the_three_sports():
    b = brief(sides=[side(7, kind=RaceKind.TRI_M)])
    assert failed(build(b), b) == []


def test_fixed_club_slots_are_kept_every_ordinary_week():
    d = days()
    d[2] = Day(150, None, [FixedSlot(Sport.SWIM, "Club natation", 60, time(19, 0))])
    weeks = build(brief(days=d))
    assert failed(weeks) == []
    for week in weeks:
        club = [s for s in week.sessions if s.title == "Club natation"]
        assert len(club) == (1 if week.phase in ORDINARY else 0)
        assert all(s.time == time(19, 0) and s.duration == 60 for s in club)


def test_race_on_a_monday_protects_the_sunday_before():
    race = side(7, weekday=0)
    day, b = race.date, brief(sides=[race])
    weeks = build(b)
    assert failed(weeks, b) == []
    assert not any(s.hard for s in weeks[5].sessions if s.date == day - timedelta(days=1))


def test_hard_club_slot_next_to_a_race_is_eased():
    d = days()
    d[3] = Day(75, None, [FixedSlot(Sport.RUN, "Piste", 60, time(19, 0), hard=True)])
    b = brief(days=d, sides=[side(7, kind=RaceKind.RUN10, weekday=4)])
    weeks = build(b)
    assert failed(weeks, b) == []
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
        return titles(with_bank(mine, main=main(weeks=30))).count("Ma séance")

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
    days_ = sorted({s.date for w in weeks for s in w.sessions if s.hard})
    assert "Intervalles vélo" in titles(weeks)
    assert all((b - a).days > 1 for a, b in zip(days_, days_[1:], strict=False))
    d = days()
    d[3] = Day(150)
    open_week = build(brief(days=d, library=[hard], emphasis=Sport.BIKE, strength=0))
    assert failed(open_week) == []


def test_triathlon_gets_a_bike_quality_session():
    weeks = build(brief(main=main(RaceKind.TRI_M, weight="medium")))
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
        ({"days": [Day(60), *[Day(0)] * 6]}, "Aucun jour"),
        ({"days": [Day(60), *[Day(60, 0)] * 6]}, "Aucun jour"),
        ({"main": main(weeks=2)}, "trop proche"),
        ({"main": main(weeks=70)}, "trop loin"),
        ({"main": None, "weeks": 2}, "Un plan dure"),
        ({"minutes": {}}, "volume actuel"),
        ({"start": START + timedelta(days=1)}, "lundi"),
    ],
)
def test_impossible_answers_are_explained(changes, words):
    with pytest.raises(BuilderError, match=words):
        build(brief(**changes))


def test_fixed_slot_on_the_rest_day_is_refused():
    d = days()
    d[0] = Day(60, None, [FixedSlot(Sport.SWIM, "Club", 60)])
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


def random_brief(rng):
    rest = rng.randrange(7)
    week = []
    for index in range(7):
        closed = index == rest or rng.random() < 0.15
        minutes = 0 if closed else rng.choice([20, 30, 45, 60, 90, 120, 180, 300, 480])
        week.append(Day(minutes, rng.choice([None, None, None, 0, 1, 2])))
    if rng.random() < 0.4:
        index = rng.choice([i for i in range(7) if i != rest])
        sport = rng.choice([Sport.SWIM, Sport.BIKE, Sport.RUN])
        length = rng.choice([45, 60, 60, 90, 120, 180])
        kind = rng.choice(["", "", "easy", "quality", "long"])
        content = rng.choice(["club", "club", "bank"])
        slot = FixedSlot(sport, "Club", length, hard=rng.random() < 0.3, kind=kind, content=content)
        week[index] = Day(max(150, length), rng.choice([None, 2]), [slot])
    count = rng.randint(MIN_WEEKS, 30)
    weights = Race.Weight.values
    goal = None
    if rng.random() < 0.75:
        goal = main(
            rng.choice(RaceKind.values),
            count - 1,
            rng.choice([5, 6, 2, 0]),
            rng.choice(weights),
            rng.choice([None, 300, 600]),
        )
    sides = [
        Event(
            START + timedelta(days=rng.randrange(-30, count * 7)),
            rng.choice(RaceKind.values),
            "",
            rng.choice(weights),
            rng.choice([None, 240, 480, 900]),
        )
        for _ in range(rng.choice([0, 0, 1, 1, 2, 3, 5]))
    ]
    return Brief(
        start=START,
        days=week,
        rest_day=rest,
        minutes={
            Sport.RUN: rng.choice([0, 60, 150, 300, 480]),
            Sport.BIKE: rng.choice([0, 60, 120, 300, 600]),
            Sport.SWIM: rng.choice([0, 30, 60, 120, 240]),
        },
        weeks=count,
        main=goal,
        sides=[e for e in sides if goal is None or e.date != goal.date],
        ref_10k=rng.choice([None, 2280.0, 3300.0]),
        emphasis=rng.choice(["", Sport.RUN, Sport.SWIM, Sport.BIKE]),
        strength=rng.choice([0, 1, 2]),
        runs=rng.choice([3, 4, 5, 5, 6]),
        trail=rng.random() < 0.3,
        library=rng.choice([catalog.ENTRIES, catalog.ENTRIES, random_bank(rng), []]),
    )


def test_random_answers_never_betray_a_rule():
    """Réponses et dossards au hasard (graine fixe) : aucune règle trahie, journées respectées."""
    rng = random.Random(20261201)
    built = 0
    for _ in range(150):
        b = random_brief(rng)
        try:
            weeks = build(b)
        except BuilderError:
            continue
        built += 1
        assert failed(weeks, b) == [], b
        for w in weeks:
            if w.phase not in ORDINARY:
                continue
            for offset, day in enumerate(b.days):
                here = [s for s in w.training if day_of(w, s) == offset]
                assert sum(s.duration for s in here) <= day.minutes, (b, w.number, offset)
                if day.limit is not None:
                    assert len(here) <= max(day.limit, len(day.fixed)), (b, w.number, offset)
    assert built > 130


# --- De 3 à 15 séances ------------------------------------------------------------------


def counts(b):
    return [len(w.training) for w in build(b) if w.phase in ORDINARY and not w.light]


def busy_days():
    return [Day(30), *[Day(180)] * 4, *[Day(300)] * 2]


@pytest.mark.parametrize(
    ("minutes", "expected"),
    [(0, 3), (179, 4), (180, 5), (269, 6), (270, 7), (419, 9), (420, 9), (600, 11), (840, 13)],
)
def test_the_volume_gives_the_number_of_sessions(minutes, expected):
    assert layout.session_count(minutes) == expected
    assert layout.session_count(5000) == 15


def test_little_time_gives_few_sessions_and_says_it():
    d = [Day(30), Day(60), Day(0), Day(60), Day(0), Day(0), Day(120)]
    b = brief(days=d, minutes={Sport.RUN: 80, Sport.BIKE: 40, Sport.SWIM: 20})
    weeks = build(b)
    assert failed(weeks, b) == [] and unmet(weeks, b)
    assert set(counts(b)) <= {3, 4, 5}
    roles = {s.role for s in weeks[0].training}
    assert Role.RUN_LONG in roles and Role.RUN_QUALITY in roles


@pytest.mark.parametrize(
    ("kind", "weight"), [(RaceKind.TRI_M, "medium"), (RaceKind.TRI_XXL, "huge")]
)
def test_a_small_triathlon_week_keeps_the_three_sports(kind, weight):
    b = brief(
        main=main(kind, weight=weight), minutes={Sport.RUN: 60, Sport.BIKE: 60, Sport.SWIM: 30}
    )
    assert {s.sport for s in build(b)[0].training} >= {Sport.RUN, Sport.BIKE, Sport.SWIM}


def test_a_big_volume_gives_up_to_fifteen_sessions():
    minutes = {Sport.RUN: 300, Sport.BIKE: 420, Sport.SWIM: 180}
    b = brief(days=busy_days(), minutes=minutes, strength=2)
    weeks = build(b)
    assert failed(weeks, b) == []
    assert max(counts(b)) == 15
    # Le renfo demandé garde sa place même quand la semaine est pleine.
    full = next(w for w in weeks if len(w.training) == 15)
    assert sum(s.role == Role.STRENGTH for s in full.training) == 2


def test_the_number_of_sessions_rises_by_two_at_most():
    done = counts(
        brief(days=busy_days(), minutes={Sport.RUN: 300, Sport.BIKE: 420, Sport.SWIM: 180})
    )
    best = done[0]
    for number in done[1:]:
        assert number <= best + 2
        best = max(best, number)


def test_strength_does_not_eat_the_training():
    """Ajouter du renfo ne raccourcit rien : il n'entre pas dans la charge."""
    without, with_ = build(brief()), build(brief(strength=2))
    assert all(b.load >= 0.93 * a.load for a, b in zip(without, with_, strict=True))
    assert all(w.load == w.minutes for w in without)


def test_a_day_can_be_limited():
    d = days()
    d[2] = Day(150, 1)
    for week in build(brief(days=d)):
        assert len([s for s in week.training if day_of(week, s) == 2]) <= 1


def test_requested_strength_is_in_the_plan():
    for week in build(brief(strength=2)):
        if week.phase in (Phase.BASE, Phase.DEVELOP, Phase.SPECIFIC):
            assert sum(s.role == Role.STRENGTH for s in week.training) == 2, week.number


def test_a_second_run_the_same_day_needs_ten_hours():
    minutes = {Sport.RUN: 600, Sport.BIKE: 300, Sport.SWIM: 60}
    big = build(brief(days=busy_days(), minutes=minutes))
    doubled = [
        w
        for w in big
        if any(
            sum(s.sport == Sport.RUN and day_of(w, s) == d for s in w.training) > 1
            for d in range(7)
        )
    ]
    assert doubled and all(w.load >= 600 for w in doubled)
    assert failed(big) == []


def test_long_runs_grow_for_a_marathon():
    weeks = build(brief(minutes={Sport.RUN: 150, Sport.BIKE: 120, Sport.SWIM: 60}))
    long = [
        s.duration for w in weeks for s in w.training if s.role == Role.RUN_LONG and not w.light
    ]
    assert 135 <= max(long) <= 150
    # Un 10 km n'en a pas besoin.
    short = build(brief(main=main(RaceKind.RUN10, weight="light")))
    assert max(s.duration for w in short for s in w.training if s.role == Role.RUN_LONG) <= 100


def test_trail_long_runs_come_every_other_week():
    """La case de l'assistant n'était lue nulle part."""

    def trails(wanted):
        weeks = build(brief(trail=wanted, main=main(weeks=24)))
        long = [s for w in weeks for s in w.training if s.role == Role.RUN_LONG]
        return sum(RaceKind.TRAIL in s.entry.races for s in long), len(long)

    assert trails(False)[0] == 0
    found, total = trails(True)
    assert total / 4 <= found <= total * 0.6


def test_two_long_sessions_do_not_share_a_day():
    for week in build(brief()):
        longs = [s.date for s in week.training if s.role in (Role.RUN_LONG, Role.BIKE_LONG)]
        assert len(longs) == len(set(longs))


# --- La course à pied d'abord ------------------------------------------------------------


def run_count(week):
    return sum(s.sport == Sport.RUN for s in week.training)


def test_base_weeks_have_five_runs_and_light_ones_fewer():
    weeks = build(brief())
    base = [w for w in weeks if w.phase in (Phase.BASE, Phase.DEVELOP, Phase.SPECIFIC)]
    assert all(run_count(w) >= 5 for w in base if not w.light)
    assert all(3 <= run_count(w) <= 4 for w in base if w.light)
    assert all(3 <= run_count(w) <= 5 for w in weeks if w.phase == Phase.TAPER)
    assert unmet(weeks, brief()) == []


@pytest.mark.parametrize("runs", [3, 4, 5, 6])
def test_the_number_of_runs_can_be_chosen(runs):
    weeks = build(brief(runs=runs, minutes={Sport.RUN: 200, Sport.BIKE: 120, Sport.SWIM: 60}))
    base = [w for w in weeks if w.phase == Phase.BASE and not w.light]
    assert all(run_count(w) >= runs for w in base)


def test_five_runs_do_not_inflate_the_load():
    """Son volume réel : 2 h 30 à pied, 2 h de vélo, 1 h de natation. Le total ne gonfle pas."""
    volume = {Sport.RUN: 150, Sport.BIKE: 120, Sport.SWIM: 60}
    first = build(brief(minutes=volume))[0]
    assert run_count(first) == 5 and first.minutes <= 330 * 1.1
    running = sum(s.duration for s in first.training if s.sport == Sport.RUN)
    assert running >= first.minutes * 0.45


@pytest.mark.parametrize("minutes", [(80, 60, 30), (150, 120, 60), (300, 200, 90)])
def test_running_comes_first_without_a_race_too(minutes):
    """Après la dernière course principale, l'entretien garde la course à pied en tête."""
    volume = dict(zip((Sport.RUN, Sport.BIKE, Sport.SWIM), minutes, strict=True))
    for week in build(brief(main=None, horizon=20, minutes=volume)):
        others = len(week.training) - run_count(week)
        if not week.light:
            assert run_count(week) >= min(5, others), week.number
            assert run_count(week) >= 3, week.number


# --- Plan continu -----------------------------------------------------------------------


def chain(horizon=70, gap=26, **changes):
    """Deux courses principales, puis l'entretien."""
    second = main(RaceKind.HALF, weeks=16 + gap, weight="medium")
    return brief(horizon=horizon, later=[second], **changes)


def past(weeks):
    return [
        PastWeek(w.number, w.monday, w.phase, w.light, w.sessions, w.load, w.load, False, w.state)
        for w in weeks
    ]


def rows(weeks):
    return [
        (w.monday, w.phase, w.light, [(s.date, s.title, s.duration, s.hard) for s in w.sessions])
        for w in weeks
    ]


LONG_AGO = date(2020, 1, 6)


def test_a_continuous_plan_goes_from_race_to_race():
    b = chain()
    weeks = build(b)
    assert len(weeks) == 70 and failed(weeks, b) == []
    assert sum(w.phase == Phase.RACE for w in weeks) == 2
    phases = [w.phase for w in weeks]
    first = phases.index(Phase.RACE)
    # Le marathon est « gros » : trois semaines de récupération, puis un nouveau bloc.
    assert phases[first + 1 : first + 5] == [Phase.RECOVER] * 3 + [Phase.BASE]
    assert phases[-1] in (Phase.BASE, Phase.DEVELOP)
    assert [w.number for w in weeks] == list(range(1, 71))


def test_recovery_weeks_of_a_continuous_plan_are_trained_softly():
    weeks = build(chain())
    recover = [w for w in weeks if w.phase == Phase.RECOVER]
    assert any(w.training for w in recover)
    assert not any(s.hard for w in recover[:3] for s in w.training)
    peak = max(w.minutes for w in weeks[:14])
    assert all(w.minutes < 0.8 * peak for w in recover)


def test_the_pace_follows_the_race_being_prepared():
    marathon = Event(
        START + timedelta(weeks=16, days=-1),
        RaceKind.MARATHON,
        "",
        "big",
        None,
        True,
        10740,
        42.195,
    )
    ten = main(RaceKind.RUN10, weeks=44, weight="light")
    b = brief(main=marathon, later=[ten], horizon=52)
    assert b.refs_for(marathon).goal == 10740
    assert b.refs_for(ten).goal is None
    texts = [s.content for w in build(b)[:15] for s in w.training]
    assert any("4'15/km" in t for t in texts)


def test_a_race_too_close_is_no_longer_refused():
    b = brief(main=main(weeks=2), horizon=20)
    weeks = build(b)
    assert weeks[1].phase == Phase.RACE and failed(weeks, b) == []


@pytest.mark.parametrize("cut", [1, 7, 13, 16, 18, 30, 55])
def test_building_at_once_or_in_steps_gives_the_same_plan(cut):
    b = chain(
        sides=[side(10, "big", RaceKind.TRAIL, weekend=420), side(30, "huge", RaceKind.ULTRA)]
    )
    whole = build(b)
    rest = extend(b, past(whole[:cut]), whole[cut].monday, LONG_AGO)
    assert rows(rest) == rows(whole[cut:])


def test_random_continuous_plans_hold_and_resume():
    rng = random.Random(1201)
    for _ in range(40):
        b = random_brief(rng)
        b.horizon = 30
        if b.main:
            gap = timedelta(weeks=26)
            b.later = [Event(b.main.date + gap, RaceKind.HALF, "", "medium", None, True)]
        try:
            whole = build(b)
        except BuilderError:
            continue
        assert failed(whole, b) == [], b
        cut = rng.randrange(1, 30)
        assert rows(extend(b, past(whole[:cut]), whole[cut].monday, LONG_AGO)) == rows(whole[cut:])


def lived(weeks, share):
    """Des semaines vécues, faites à `share` de ce qui était prévu."""
    return [replace(w, minutes=round(w.planned * share), judged=True) for w in past(weeks)]


def test_doing_less_than_planned_lowers_what_follows():
    b = chain()
    whole = build(b)
    today = whole[7].monday
    kept = extend(b, lived(whole[:7], 1), today, today)
    less = extend(b, lived(whole[:7], 0.5), today, today)
    assert kept[0].minutes >= 0.95 * whole[7].minutes
    assert less[0].minutes < 0.8 * kept[0].minutes
    long = [
        max(s.duration for s in w.training if s.role == Role.RUN_LONG) for w in (kept[1], less[1])
    ]
    assert long[1] < long[0]


def test_weeks_still_to_come_are_taken_as_planned():
    """Huit semaines d'avance : ce qui n'est pas encore vécu ne peut pas être « pas fait »."""
    b = chain()
    whole = build(b)
    today = whole[2].monday
    done = [*lived(whole[:2], 0.3), *past(whole[2:10])]
    rest = extend(b, done, whole[10].monday, today)
    assert rest[0].minutes >= 0.9 * whole[10].minutes


def test_after_a_long_break_the_load_starts_again_from_the_settings():
    b = chain(horizon=40, main=None)
    whole = build(b)
    empty = [replace(w, sessions=[], minutes=0, planned=0) for w in past(whole[6:20])]
    rest = extend(b, [*past(whole[:6]), *empty], whole[20].monday, LONG_AGO)
    assert rest[0].minutes <= sum(b.minutes.values()) * 1.1 + 5


# --- Dossards secondaires ---------------------------------------------------------------


def around(b, race):
    """Séances d'entraînement par écart en jours à la course."""
    found = {}
    for week in build(b):
        for s in week.training:
            found.setdefault((s.date - race.date).days, []).append(s)
    return found


@pytest.mark.parametrize(
    ("weight", "rest", "no_hard"),
    [("light", 0, 1), ("medium", 2, 7), ("big", 3, 21), ("huge", 3, 35)],
)
def test_recovery_follows_the_weight(weight, rest, no_hard):
    race = side(8, weight, kind=RaceKind.MARATHON)
    b = brief(main=main(weeks=24), sides=[race])
    by_gap = around(b, race)
    assert failed(build(b), b) == []
    assert not any(by_gap.get(g) for g in range(1, rest + 1))
    assert not any(s.hard for g in range(1, no_hard + 1) for s in by_gap.get(g, []))
    # Puis le travail reprend.
    assert any(s.hard for g in range(no_hard + 1, no_hard + 15) for s in by_gap.get(g, []))


def test_no_running_the_week_after_a_huge_race():
    race = side(8, "huge", kind=RaceKind.ULTRA)
    by_gap = around(brief(main=main(weeks=24), sides=[race]), race)
    assert not any(s.sport == Sport.RUN for g in range(1, 8) for s in by_gap.get(g, []))


def test_a_10k_and_an_ultra_no_longer_give_the_same_plan():
    """Le défaut d'avant : les deux plans étaient identiques à la séance près."""

    def rows(weight, kind):
        weeks = build(brief(main=main(weeks=24), sides=[side(12, weight, kind)]))
        return [(s.date, s.title, s.duration) for w in weeks for s in w.training]

    assert rows("light", RaceKind.RUN10) != rows("huge", RaceKind.ULTRA)


@pytest.mark.parametrize("weight", ["big", "huge"])
def test_the_load_drops_before_a_big_race_and_climbs_back_gently(weight):
    b = brief(main=main(weeks=30), sides=[side(12, weight, kind=RaceKind.MARATHON)])
    weeks = build(b)
    minutes = {w.number: w.minutes for w in weeks}
    peak = max(minutes[n] for n in range(1, 10))
    assert minutes[12] <= 0.7 * peak
    assert minutes[11] <= 0.95 * peak
    back = next(w.number for w in weeks if w.number > 12 and not w.suspended)
    assert minutes[13] < minutes[back] <= 0.9 * peak
    assert failed(weeks, b) == []


def test_the_minimum_is_suspended_around_big_races_only():
    for weight, suspended in (("medium", False), ("big", True), ("huge", True)):
        weeks = build(brief(main=main(weeks=24), sides=[side(12, weight)]))
        assert weeks[12].suspended == suspended
        assert not weeks[6].suspended


def test_the_long_run_prepares_a_big_trail():
    b = brief(main=main(weeks=30), sides=[side(18, "huge", RaceKind.ULTRA, name="Ultra")])
    weeks = build(b)
    prep = [s for w in weeks[4:15] for s in w.training]
    assert any(RaceKind.ULTRA in s.entry.races for s in prep if s.role == Role.RUN_LONG)
    assert any(RaceKind.ULTRA in s.entry.races for s in prep if s.role == Role.RUN_QUALITY)
    assert any("Ultra" in w.focus for w in weeks[4:15])


def test_a_big_side_triathlon_brings_bike_quality_to_a_marathon_plan():
    plain = build(brief(main=main(weeks=30)))
    assert not any(s.role == Role.BIKE_QUALITY for w in plain for s in w.training)
    weeks = build(brief(main=main(weeks=30), sides=[side(18, "big", RaceKind.TRI_HALF)]))
    assert any(s.role == Role.BIKE_QUALITY for w in weeks[10:16] for s in w.training)


def test_recovery_wins_over_the_preparation_of_another_race():
    races_ = [side(8, "huge", RaceKind.ULTRA), side(12, "big", RaceKind.MARATHON)]
    b = brief(main=main(weeks=24), sides=races_)
    assert failed(build(b), b) == []
    by_gap = around(b, races_[0])
    assert not any(s.hard for g in range(1, 28) for s in by_gap.get(g, []))


def test_a_race_before_the_plan_still_imposes_its_recovery():
    race = Event(START - timedelta(days=3), RaceKind.ULTRA, "", "huge")
    b = brief(sides=[race])
    weeks = build(b)
    assert failed(weeks, b) == []
    assert not any(s.hard for w in weeks[:4] for s in w.training)
    assert not any(s.role == Role.RACE for s in weeks[0].sessions)


def test_races_around_the_main_one_stay_in_the_plan():
    """La semaine de la course principale, et celle d'après."""
    b = brief(sides=[side(16, "light", RaceKind.RUN10, 1), side(17, "light", RaceKind.RUN10)])
    weeks = build(b)
    assert failed(weeks, b) == []
    assert sum(s.role == Role.RACE for w in weeks[-2:] for s in w.sessions) == 3


def test_several_races_the_same_week():
    b = brief(sides=[side(7, weekday=2), side(7, weekday=6)])
    weeks = build(b)
    assert failed(weeks, b) == []
    assert sum(s.role == Role.RACE for s in weeks[6].sessions) == 2


def test_nothing_long_right_before_a_race():
    for weight in ("medium", "big", "huge"):
        race = side(10, weight)
        by_gap = around(brief(main=main(weeks=24), sides=[race]), race)
        assert all(s.duration <= 40 for s in by_gap.get(-1, []))
        assert all(s.duration <= 60 for s in by_gap.get(-2, []))


def test_every_week_says_what_the_races_make_of_it():
    """Son calendrier : un ultra quinze jours avant le marathon, en plein affûtage."""
    ultra = side(14, "big", RaceKind.ULTRA, weekday=5, name="Éco-trail")
    weeks = build(brief(sides=[ultra]))
    focus = {w.number: w.focus for w in weeks}
    assert focus[12].startswith("Alléger avant") and "Éco-trail" in focus[12]
    assert focus[14].startswith("Arriver frais pour") and "Éco-trail" in focus[14]
    assert focus[15].startswith("Récupérer de") and "Éco-trail" in focus[15]
    assert "Récupérer de" in focus[16] and "jour J" in focus[16]
    # Ce que la phase demande d'ordinaire n'a plus cours : ni rythme, ni allure de course.
    for number in (13, 14, 15):
        assert "rythme" not in focus[number] and "allure" not in focus[number]
    assert all("Préparer aussi" not in w.focus for w in weeks if w.phase == Phase.TAPER)


# --- Week-ends chocs --------------------------------------------------------------------


def shocks(b):
    return [w for w in build(b) if w.shock]


@pytest.mark.parametrize(("weight", "expected"), [("medium", 0), ("big", 1), ("huge", 3)])
def test_shock_weekends_follow_the_weight(weight, expected):
    b = brief(main=main(weeks=30), sides=[side(20, weight, RaceKind.ULTRA, weekend=480)])
    assert len(shocks(b)) == expected
    assert failed(build(b), b) == []


def test_no_shock_weekend_without_a_limit_of_hours():
    assert shocks(brief(main=main(weeks=30), sides=[side(20, "huge", RaceKind.ULTRA)])) == []


def test_a_shock_weekend_is_bounded_spaced_and_followed_by_a_light_week():
    race = side(20, "huge", RaceKind.ULTRA, weekend=300)
    b = brief(main=main(weeks=30), sides=[race])
    weeks = build(b)
    found = [w for w in weeks if w.shock]
    for week in found:
        first, second = (
            next(s for s in week.training if day_of(week, s) == d and s.role == Role.RUN_LONG)
            for d in (5, 6)
        )
        assert first.duration + second.duration <= 300
        assert first.hard and not second.hard
        assert not any(s.hard for s in week.training if s is not first)
        assert weeks[week.number].light or weeks[week.number].suspended
        assert (race.date - second.date).days >= 21
    gaps = [(b.monday - a.monday).days for a, b in zip(found, found[1:], strict=False)]
    assert all(g >= 14 for g in gaps)


def test_the_first_shock_weekend_does_not_jump():
    b = brief(main=main(weeks=30), sides=[side(20, "huge", RaceKind.ULTRA, weekend=900)])
    longest = 0
    for week in build(b):
        today = max((s.duration for s in week.training if s.role == Role.RUN_LONG), default=0)
        if week.shock:
            assert today <= max(longest * 1.5, 120)
        longest = max(longest, today)


def test_a_main_race_gets_its_shock_weekends_too():
    b = brief(main=main(RaceKind.TRI_XXL, weeks=30, weight="huge", weekend=600), days=busy_days())
    weeks = build(b)
    assert failed(weeks, b) == []
    found = [w for w in weeks if w.shock]
    assert found and all(s.role == Role.BIKE_LONG for w in found for s in w.training if s.hard)


@pytest.mark.parametrize("change", ["closed", "rest", "fixed"])
def test_no_shock_weekend_when_the_weekend_is_taken(change):
    d, rest = days(), 0
    if change == "closed":
        d[5] = Day(240, 0)
    elif change == "rest":
        rest = 6
    else:
        d[5] = Day(240, None, [FixedSlot(Sport.BIKE, "Club", 120)])
    race = side(20, "huge", RaceKind.ULTRA, weekend=480)
    assert shocks(brief(main=main(weeks=30), days=d, rest_day=rest, sides=[race])) == []


def test_shock_sessions_are_never_proposed_elsewhere():
    for week in build(brief(main=main(RaceKind.ULTRA, weeks=24, weight="huge"))):
        assert not any(s.template_key.startswith("choc-") for s in week.training)


# --- Le juge ----------------------------------------------------------------------------


def test_the_checker_agrees_with_the_published_weights():
    """Ses chiffres sont recopiés exprès : ils doivent quand même dire la même chose."""
    from training import checks

    for weight in Race.Weight.values:
        before = max((d for d, _ in season.BEFORE[weight]), default=0)
        assert checks.LEAD[weight] == before
        assert checks.NO_HARD[weight] == season.CALM_AFTER[weight]
        assert checks.NO_RUN[weight] == season.NO_RUN_AFTER.get(weight, 0)
        assert checks.REST[weight] == max((d for d, r in season.AFTER[weight] if r == 0), default=0)
        assert races.PROFILES[weight].prep_weeks == season.PREP_WEEKS[weight]
        assert races.PROFILES[weight].recover_days == season.CALM_AFTER[weight]


def broken(b, change):
    """Les règles que le contrôle voit trahies quand on abîme un bon plan."""
    weeks = build(b)
    assert failed(weeks, b) == []
    change(weeks)
    return {code for code, _ in failed(weeks, b)}


def test_the_checker_sees_every_kind_of_fault():
    race = side(12, "huge", RaceKind.ULTRA, weekend=480)
    b = brief(main=main(weeks=30), sides=[race])

    def after(days_, **changes):
        def change(weeks):
            day = race.date + timedelta(days=days_)
            week = next(w for w in weeks if 0 <= (day - w.monday).days < 7)
            s = next(s for s in week.sessions if s.date == day)
            for name, value in {"role": Role.RUN_EASY, "sport": Sport.RUN, **changes}.items():
                setattr(s, name, value)

        return change

    assert "recover" in broken(b, after(2))
    assert "recover" in broken(b, after(6))
    assert "recover" in broken(b, after(30, hard=True))
    assert "taper" in broken(b, after(-5, duration=600, role=Role.RUN_EASY))

    def heavier(weeks):
        back = next(w for w in weeks if w.number > 12 and not w.suspended)
        back.training[0].duration += 300

    assert "resume" in broken(b, heavier)

    def longer(weeks):
        for s in next(w for w in weeks if w.shock).training:
            if s.role == Role.RUN_LONG:
                s.duration += 200

    assert "shock" in broken(b, longer)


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
    assert RaceKind.TRI_XXL in TRIATHLONS and len(TRIATHLONS) == 7


# --- Allure course en phase spécifique ----------------------------------------------------


PACE_ZONES = {
    RaceKind.MARATHON: ("race", "marathon"),
    RaceKind.HALF: ("race", "half"),
    RaceKind.RUN10: ("race", "10k"),
}


def pace_minutes(week, b, kind):
    """Compté ici sur les blocs, sans passer par le constructeur."""
    refs = b.refs_for(week.goal)
    return sum(
        blocks.zone_minutes(s.blocks, s.role, PACE_ZONES[kind], refs)
        for s in week.sessions
        if s.blocks and ROLE_SPORT[s.role] == Sport.RUN
    )


def specific_weeks(weeks):
    return [w for w in weeks if w.phase == Phase.SPECIFIC and not w.light]


@pytest.mark.parametrize("kind", [RaceKind.MARATHON, RaceKind.HALF, RaceKind.RUN10])
def test_every_specific_week_works_at_race_pace(kind):
    b = brief(main=main(kind))
    weeks = build(b)
    assert specific_weeks(weeks)
    for week in specific_weeks(weeks):
        assert pace_minutes(week, b, kind) >= 10, week.number
    assert not failed(weeks, b)


def test_race_pace_reaches_its_dose_through_the_specific_phase():
    """De 20 min la première semaine à 60 la dernière, aux trois quarts au moins."""
    b = brief()
    weeks = [w for w in build(b) if w.phase == Phase.SPECIFIC]
    for index, week in enumerate(weeks):
        wanted = 20 + 40 * index / (len(weeks) - 1)
        if not week.light:
            assert pace_minutes(week, b, RaceKind.MARATHON) >= wanted * 0.75, week.number


def test_marathon_long_run_carries_race_pace():
    b = brief()
    for week in specific_weeks(build(b)):
        long = next(s for s in week.sessions if s.role == Role.RUN_LONG)
        refs = b.refs_for(week.goal)
        assert blocks.zone_minutes(long.blocks, long.role, ("race", "marathon"), refs) > 0


def test_trail_side_race_keeps_quality_at_marathon_pace():
    """Pendant la préparation d'un gros trail, la sortie longue part en trail, la qualité reste."""
    b = brief(sides=[side(14, "big", RaceKind.TRAIL)])
    weeks = build(b)
    oriented = [w for w in specific_weeks(weeks) if w.monday >= START + timedelta(weeks=8)]
    assert oriented
    for week in oriented:
        quality = [s for s in week.sessions if s.role == Role.RUN_QUALITY]
        if not quality:
            continue
        refs = b.refs_for(week.goal)
        dose = blocks.zone_minutes(quality[0].blocks, Role.RUN_QUALITY, ("race", "marathon"), refs)
        long = next((s for s in week.sessions if s.role == Role.RUN_LONG), None)
        if long and "trail" in long.title.lower():
            assert dose > 0, week.number


def test_descents_are_not_race_pace():
    entry = next(e for e in catalog.ENTRIES if e.key == "run-ultra-descent")
    assert blocks.zone_minutes(entry.blocks, entry.role, ("race", "marathon")) == 0


# --- Créneaux fixes : type, contenu, volume -------------------------------------------------


@pytest.mark.parametrize(
    ("slot", "kind"),
    [
        (FixedSlot(Sport.RUN, "", 60), "easy"),
        (FixedSlot(Sport.RUN, "", 120), "long"),
        (FixedSlot(Sport.RUN, "", 60, hard=True), "quality"),
        (FixedSlot(Sport.RUN, "", 120, kind="easy"), "easy"),
        (FixedSlot(Sport.BIKE, "", 180), "long"),
        (FixedSlot(Sport.BIKE, "", 90), "easy"),
        (FixedSlot(Sport.SWIM, "", 90, kind="long"), "easy"),
    ],
)
def test_slot_type_is_chosen_or_follows_its_length(slot, kind):
    assert layout.slot_kind(slot) == kind


def ordinary_weeks(weeks):
    return [w for w in weeks if w.phase in ORDINARY and not w.suspended]


def test_a_long_club_run_takes_the_place_of_the_long_run():
    d = days()
    d[6] = Day(180, None, [FixedSlot(Sport.RUN, "Course club", 120, time(9))])
    weeks = build(brief(days=d))
    assert failed(weeks) == []
    for week in ordinary_weeks(weeks):
        longs = [s for s in week.sessions if s.role == Role.RUN_LONG]
        assert [s.title for s in longs] == ["Course club"], week.number


def test_a_long_club_ride_takes_the_place_of_the_long_ride():
    d = days()
    d[5] = Day(240, None, [FixedSlot(Sport.BIKE, "Vélo club", 180, time(8))])
    b = brief(days=d, minutes={Sport.RUN: 200, Sport.BIKE: 240, Sport.SWIM: 90})
    weeks = build(b)
    assert failed(weeks, b) == []
    for week in ordinary_weeks(weeks):
        longs = [s for s in week.sessions if s.role == Role.BIKE_LONG]
        assert [s.title for s in longs] == ["Vélo club"], week.number


def test_a_slot_can_take_a_session_from_the_bank():
    d = days()
    d[1] = Day(
        75, None, [FixedSlot(Sport.RUN, "Piste", 60, time(19), kind="quality", content="bank")]
    )
    weeks = build(brief(days=d))
    assert failed(weeks) == []
    week = ordinary_weeks(weeks)[0]
    track = next(s for s in week.sessions if s.title.startswith("Piste : "))
    assert track.blocks and track.fixed and track.time == time(19) and track.duration <= 60


def test_a_club_slot_says_the_club_decides():
    d = days()
    d[1] = Day(75, None, [FixedSlot(Sport.RUN, "Piste", 60, kind="quality")])
    week = ordinary_weeks(build(brief(days=d)))[0]
    track = next(s for s in week.sessions if s.title == "Piste")
    assert "club décide" in track.content and not track.blocks


def test_sessions_never_go_below_their_floor():
    d = days()
    d[5] = Day(240, None, [FixedSlot(Sport.BIKE, "Vélo club", 180)])
    weeks = build(brief(days=d, minutes={Sport.RUN: 150, Sport.BIKE: 120, Sport.SWIM: 60}))
    for week in ordinary_weeks(weeks):
        for s in week.training:
            if not s.fixed:
                assert s.duration >= 20, (week.number, s.title, s.duration)


# --- Swimrun ----------------------------------------------------------------------------------


def swimrun_brief(**changes):
    return brief(main=main(RaceKind.SWIMRUN, weeks=20), **changes)


def building(weeks):
    return [w for w in weeks if w.phase in (Phase.BASE, Phase.DEVELOP, Phase.SPECIFIC)]


def test_a_swimrun_plan_keeps_every_rule():
    b = swimrun_brief()
    weeks = build(b)
    assert failed(weeks, b) == []
    assert unmet(weeks, b) == []


def test_toward_a_swimrun_the_bike_gives_its_time_to_swimming():
    b = swimrun_brief()
    for week in building(build(b)):
        sports = Counter(s.sport for s in week.training)
        assert sports[Sport.BIKE] <= 1, week.number
        if not week.light:
            assert sports[Sport.SWIM] >= 3, week.number


def test_a_swimrun_plan_uses_swimrun_sessions_and_trail_long_runs():
    b = swimrun_brief()
    weeks = [w for w in build(b) if w.phase == Phase.SPECIFIC]
    keys = {s.template_key for w in weeks for s in w.sessions}
    assert {k for k in keys if k.startswith("swimrun-")}
    assert "long-trail" in keys


def test_a_swimrun_side_race_replaces_a_swim_too():
    b = brief(sides=[side(6, "light", RaceKind.SWIMRUN, weekday=5)])
    weeks = build(b)
    assert failed(weeks, b) == []


def test_a_marathon_then_a_swimrun_eleven_weeks_later():
    marathon = main(RaceKind.MARATHON, weeks=16)
    later = replace(main(RaceKind.SWIMRUN, weeks=27), main=True)
    b = brief(main=None, later=[], horizon=34)
    b = replace(b, main=marathon, later=[later])
    weeks = extend(b, [], START, START)
    assert failed(weeks, b) == []
    goals = [w.goal.kind if w.goal else "" for w in weeks]
    assert RaceKind.MARATHON in goals and RaceKind.SWIMRUN in goals
    block = [w for w in weeks if w.goal and w.goal.kind == RaceKind.SWIMRUN]
    assert any(w.phase == Phase.RACE for w in block)
    assert any(w.phase == Phase.SPECIFIC for w in block)
