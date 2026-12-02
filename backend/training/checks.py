"""
Vérification d'un plan, sans rien partager avec le constructeur.

Sert trois fois : dans l'aperçu (le plan construit tient-il ses promesses ?), dans la vue
semaine (une semaine modifiée à la main les tient-elle encore ?) et dans les tests, comme
juge indépendant. Travaille sur des lignes simples, qu'elles viennent d'un brouillon ou de
la base. Les chiffres des dossards sont recopiés ici exprès : lus dans `season.py`, une erreur y
passerait inaperçue.

Une règle (`goal` faux) ne doit jamais être trahie par le constructeur. Un objectif (`goal` vrai),
comme les séances par sport, se tient quand le temps le permet et s'affiche sinon.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date, timedelta

from .library import SPORT_MINIMUMS
from .models import TRIATHLONS, Phase, Role, Sport

RAMP_LIMIT = 1.10
RESUME_LIMIT = 0.90
TAPER_LIMIT = 0.70
MAX_SESSIONS = 15
MAX_HARD_DAYS = 3
DOUBLE_RUN_MINUTES = 600
# Par poids : jours allégés avant, de repos après, sans séance dure après, sans course à pied.
LEAD = {"light": 0, "medium": 4, "big": 14, "huge": 14}
REST = {"light": 0, "medium": 2, "big": 3, "huge": 3}
NO_HARD = {"light": 1, "medium": 7, "big": 21, "huge": 35}
NO_RUN = {"light": 0, "medium": 0, "big": 0, "huge": 7}
HEAVY = ("big", "huge")
SWIMRUN = "swimrun"


def without_bike(week: WeekLines, marks: list[Mark]) -> bool:
    """Vers un swimrun principal, le vélo n'est plus un objectif : une sortie souple au plus."""
    goal = min(
        (m for m in marks if m.main and m.date >= week.monday), key=lambda m: m.date, default=None
    )
    return goal is not None and goal.kind == SWIMRUN


@dataclass
class Line:
    date: date
    sport: str
    role: str
    duration: int
    hard: bool
    race_kind: str = ""


@dataclass
class Mark:
    """Un dossard secondaire, ou le principal (`main`), vu par le contrôle."""

    date: date
    weight: str
    main: bool = False
    weekend: int | None = None
    kind: str = ""


@dataclass
class WeekLines:
    number: int
    monday: date
    phase: str
    light: bool
    lines: list[Line]

    @property
    def special(self) -> bool:
        """Semaine de la course principale, ou celle d'après."""
        return self.phase in (Phase.RACE, Phase.RECOVER)


@dataclass
class Check:
    code: str
    ok: bool
    text: str
    weeks: list[int] = field(default_factory=list)
    goal: bool = False


def sport_counts(lines: list[Line]) -> dict[str, int]:
    """Séances par sport. Une course à pied compte pour la course, un triathlon pour les trois."""
    counts: Counter = Counter()
    for line in lines:
        if line.sport != Sport.RACE:
            counts[line.sport] += 1
        elif line.race_kind in TRIATHLONS:
            counts.update([Sport.SWIM, Sport.BIKE, Sport.RUN])
        elif line.race_kind == SWIMRUN:
            counts.update([Sport.SWIM, Sport.RUN])
        else:
            counts[Sport.RUN] += 1
    return {sport: counts[sport] for sport in SPORT_MINIMUMS}


def _gaps(week: WeekLines, mark: Mark) -> list[int]:
    """Jours entre la course et chaque jour de la semaine : négatif avant, positif après."""
    start = (week.monday - mark.date).days
    return list(range(start, start + 7))


def _near(week: WeekLines, mark: Mark, before: int, after: int) -> bool:
    return any(-before <= gap < 0 or 0 < gap <= after for gap in _gaps(week, mark))


def suspended(week: WeekLines, marks: list[Mark]) -> bool:
    """L'objectif par sport ne s'applique pas : course principale, ou abords d'un gros dossard."""
    return week.special or any(
        _near(week, m, 0 if m.main else LEAD[m.weight], NO_HARD[m.weight])
        for m in marks
        if m.weight in HEAVY
    )


def targets(week: WeekLines, runs: int = 3, absent: set[str] | None = None) -> dict[str, int]:
    """Séances visées par sport ; moins de courses les semaines allégées ou d'affûtage."""
    base = week.phase in (Phase.BASE, Phase.DEVELOP, Phase.SPECIFIC) and not week.light
    wanted = {
        **SPORT_MINIMUMS,
        Sport.RUN: runs if base else min(runs, SPORT_MINIMUMS[Sport.RUN]),
    }
    return {sport: 0 if sport in (absent or ()) else low for sport, low in wanted.items()}


def missing(
    week: WeekLines,
    marks: list[Mark] | None = None,
    runs: int = 3,
    absent: set[str] | None = None,
) -> dict[str, int]:
    """
    Séances qui manquent à l'objectif de la semaine (vide si tenu, ou s'il est suspendu). `absent` :
    les sports qu'une semaine à part rend impossibles, que l'objectif ne compte pas.
    """
    if suspended(week, marks or []):
        return {}
    counts = sport_counts(week.lines)
    wanted = targets(week, runs, absent)
    return {s: low - counts[s] for s, low in wanted.items() if counts[s] < low}


def training_minutes(week: WeekLines) -> int:
    return sum(x.duration for x in week.lines if x.role not in (Role.RECOVERY, Role.RACE))


def load_minutes(week: WeekLines) -> int:
    """La charge : natation, vélo et course à pied. Le renfo ne la fait pas monter."""
    return sum(x.duration for x in _loaded(week.lines))


def _loaded(lines: list[Line]) -> list[Line]:
    return [x for x in _training(lines) if x.role != Role.STRENGTH]


def _training(lines: list[Line]) -> list[Line]:
    return [x for x in lines if x.role not in (Role.RECOVERY, Role.RACE)]


def check_plan(
    weeks: list[WeekLines],
    marks: list[Mark] | None = None,
    runs: int = 3,
    rest_days: bool = True,
    apart: dict[date, set[str]] | None = None,
) -> list[Check]:
    """
    Toutes les contraintes, chacune avec les semaines en défaut. `apart` : les semaines à part, par
    leur lundi, avec les sports absents toute la semaine. Leur charge n'est ni jugée ni prise pour
    référence : des footings y remplacent un sport, et rien ne s'y rattrape.
    """
    marks, apart = marks or [], apart or {}
    sides = [m for m in marks if not m.main]
    by_day: dict[date, list[Line]] = defaultdict(list)
    for week in weeks:
        for line in week.lines:
            by_day[line.date].append(line)

    broken: dict[str, set[int]] = defaultdict(set)
    for week in weeks:
        resting, hard_days = 0, 0
        for offset in range(7):
            day = week.monday + timedelta(days=offset)
            lines = by_day[day]
            if not lines:
                broken["empty"].add(week.number)
            if lines and all(x.sport == Sport.RECOVERY for x in lines):
                resting += 1
            hard = [x for x in lines if x.hard]
            hard_days += any(x.role != Role.RACE for x in hard)
            if len(hard) > 1 and any(x.role != Role.RACE for x in hard):
                broken["hard_day"].add(week.number)
            tomorrow = [x for x in by_day.get(day + timedelta(days=1), []) if x.hard]
            # Deux courses de suite : c'est son choix, pas une erreur du plan.
            if hard and tomorrow and any(x.role != Role.RACE for x in [*hard, *tomorrow]):
                broken["hard_row"].add(week.number)
            for sport, number in Counter(x.sport for x in _training(lines)).items():
                big = load_minutes(week) >= DOUBLE_RUN_MINUTES
                if number > (2 if sport == Sport.RUN and big else 1):
                    broken["double"].add(week.number)
            for mark in marks:
                gap = (day - mark.date).days
                if 0 < gap <= REST[mark.weight] and _training(lines):
                    broken["recover"].add(week.number)
                if 0 < gap <= NO_HARD[mark.weight] and any(x.role != Role.RACE for x in hard):
                    broken["recover"].add(week.number)
                if 0 < gap <= NO_RUN[mark.weight] and any(x.sport == Sport.RUN for x in lines):
                    broken["recover"].add(week.number)
        if resting == 0:
            broken["rest"].add(week.number)
        if len(_training(week.lines)) > MAX_SESSIONS:
            broken["count"].add(week.number)
        if hard_days > MAX_HARD_DAYS:
            broken["hard_count"].add(week.number)

    _check_load(weeks, marks, by_day, broken, set(apart))
    _check_shocks(weeks, marks, broken)

    def absent(week: WeekLines) -> set[str]:
        return set(apart.get(week.monday) or ()) | (
            {Sport.BIKE} if without_bike(week, marks) else set()
        )

    low = [w.number for w in weeks if missing(w, marks, runs, absent(w))]
    aim = f"2 natations, 2 vélos et {runs} courses à pied (3 les semaines allégées)"

    def rule(code: str, text: str) -> Check:
        return Check(code, not broken[code], text, sorted(broken[code]))

    checks = [
        Check("minimum", not low, aim, low, goal=True),
        rule("count", "Quinze séances au plus"),
        rule("hard_day", "Jamais deux séances dures le même jour"),
        rule("hard_row", "Jamais deux jours durs de suite"),
        rule("hard_count", "Trois jours durs au plus par semaine"),
        rule("double", "Deux séances le même jour : deux sports (course à pied dès 10 h exceptée)"),
        rule("ramp", "Charge en hausse de 10 % au plus"),
        rule("empty", "Une séance ou une récupération chaque jour"),
    ]
    if marks:
        checks.append(rule("recover", "La récupération après chaque dossard est respectée"))
    if sides:
        checks += [
            rule("taper", "La charge est allégée avant chaque gros dossard"),
            rule("resume", "La reprise après un gros dossard est progressive"),
        ]
    if any(m.weekend for m in marks):
        checks.append(rule("shock", "Week-ends chocs espacés, dans la limite d'heures fixée"))
    if rest_days:
        checks.append(rule("rest", "Un jour de récupération par semaine"))
    return checks


def _check_load(weeks, marks, by_day, broken, apart) -> None:
    """Hausse, reprise et allègement, rapportés à la plus grosse semaine ordinaire déjà faite."""
    sides = [m for m in marks if not m.main]
    peak, skipped = 0, False
    peaks: dict[date, int] = {}
    previous: WeekLines | None = None
    for week in weeks:
        peaks[week.monday] = peak
        if week.special:
            previous = week
            continue
        minutes = load_minutes(week)
        # Après une semaine à part, la progression reprend où elle en était : une marche sautée.
        limit = peak * (RAMP_LIMIT**2 if skipped else RAMP_LIMIT)
        if peak and minutes > limit and week.monday not in apart:
            broken["ramp"].add(week.number)
        heavy = [m for m in marks if m.weight in HEAVY]
        before = previous and any(_near(previous, m, 0, NO_HARD[m.weight]) for m in heavy)
        still = any(_near(week, m, 0, NO_HARD[m.weight]) for m in heavy)
        if before and not still and peak and minutes > peak * RESUME_LIMIT:
            broken["resume"].add(week.number)
        # L'effort d'une course n'a pas de durée prévue, et un dossard fait baisser ses abords :
        # ces semaines paraissent trop légères pour servir de référence aux suivantes.
        raced = any(x.sport == Sport.RACE for x in week.lines)
        lowered = any(
            _near(week, m, 0 if m.main else LEAD[m.weight], NO_HARD[m.weight])
            for m in marks
            if m.weight != "light"
        )
        if week.monday in apart:
            skipped = True
        elif not raced and not lowered:
            peak, skipped = max(peak, minutes), False
        previous = week
    for mark in sides:
        if mark.weight not in HEAVY:
            continue
        days = [mark.date - timedelta(days=gap) for gap in range(1, 8)]
        inside = [w for w in weeks if w.monday <= days[-1] + timedelta(days=6) and not w.special]
        reference = peaks[inside[-1].monday] if inside else 0
        ordinary = [d for d in days if any(0 <= (d - w.monday).days < 7 for w in inside)]
        total = sum(x.duration for d in ordinary for x in _loaded(by_day.get(d, [])))
        if reference and total > reference * TAPER_LIMIT + 1:
            broken["taper"].update(
                w.number for w in inside if any(0 <= (d - w.monday).days < 7 for d in days)
            )


def _check_shocks(weeks, marks, broken) -> None:
    """Un week-end choc se reconnaît à deux sorties longues du même sport dans la semaine."""
    last: date | None = None
    for index, week in enumerate(weeks):
        longs = [x for x in week.lines if x.role in (Role.RUN_LONG, Role.BIKE_LONG)]
        double = [n for n in Counter(x.role for x in longs).values() if n > 1]
        if not double:
            continue
        ahead = [
            m
            for m in marks
            if m.weekend and m.weight in HEAVY and (m.date - week.monday).days - 6 >= 21
        ]
        total = sum(x.duration for x in longs)
        following = weeks[index + 1] if index + 1 < len(weeks) else None
        calmer = (
            following is None
            or following.light
            or suspended(following, marks)
            or following.phase == Phase.TAPER
        )
        fits = any(total <= m.weekend for m in ahead)
        if not fits or not calmer or (last and (week.monday - last).days < 14):
            broken["shock"].add(week.number)
        last = week.monday
