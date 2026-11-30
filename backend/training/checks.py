"""
Vérification d'un plan, sans rien partager avec le constructeur.

Sert trois fois : dans l'aperçu (le plan construit tient-il ses promesses ?), dans la vue
semaine (une semaine modifiée à la main les tient-elle encore ?) et dans les tests, comme
juge indépendant. Travaille sur des lignes simples, qu'elles viennent d'un brouillon ou de
la base.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date, timedelta

from .library import SPORT_MINIMUMS
from .models import TRIATHLONS, Phase, Role, Sport

RAMP_LIMIT = 1.10


@dataclass
class Line:
    date: date
    sport: str
    role: str
    duration: int
    hard: bool
    race_kind: str = ""


@dataclass
class WeekLines:
    number: int
    monday: date
    phase: str
    light: bool
    lines: list[Line]

    @property
    def exempt(self) -> bool:
        """Semaine de la course principale et suivante : le minimum 2/2/3 y est suspendu."""
        return self.phase in (Phase.RACE, Phase.RECOVER)


@dataclass
class Check:
    code: str
    ok: bool
    text: str
    weeks: list[int] = field(default_factory=list)


def sport_counts(lines: list[Line]) -> dict[str, int]:
    """Séances par sport. Une course à pied compte pour la course, un triathlon pour les trois."""
    counts: Counter = Counter()
    for line in lines:
        if line.sport != Sport.RACE:
            counts[line.sport] += 1
        elif line.race_kind in TRIATHLONS:
            counts.update([Sport.SWIM, Sport.BIKE, Sport.RUN])
        else:
            counts[Sport.RUN] += 1
    return {sport: counts[sport] for sport in SPORT_MINIMUMS}


def missing(week: WeekLines) -> dict[str, int]:
    """Séances qui manquent au minimum de la semaine (vide si tenu, ou semaine exemptée)."""
    if week.exempt:
        return {}
    counts = sport_counts(week.lines)
    return {s: low - counts[s] for s, low in SPORT_MINIMUMS.items() if counts[s] < low}


def training_minutes(week: WeekLines) -> int:
    return sum(x.duration for x in week.lines if x.role not in (Role.RECOVERY, Role.RACE))


def check_plan(weeks: list[WeekLines], rest_days: bool = True) -> list[Check]:
    """Toutes les contraintes, chacune avec les semaines en défaut."""
    by_day: dict[date, list[Line]] = defaultdict(list)
    for week in weeks:
        for line in week.lines:
            by_day[line.date].append(line)

    low = [w.number for w in weeks if missing(w)]
    twice, same_sport = set(), set()
    in_a_row, empty, no_rest = set(), set(), set()
    for week in weeks:
        resting = 0
        for offset in range(7):
            day = week.monday + timedelta(days=offset)
            lines = by_day[day]
            if not lines:
                empty.add(week.number)
            if lines and all(x.sport == Sport.RECOVERY for x in lines):
                resting += 1
            hard = [x for x in lines if x.hard]
            if len(hard) > 1:
                twice.add(week.number)
            if hard and any(x.hard for x in by_day.get(day + timedelta(days=1), [])):
                in_a_row.add(week.number)
            sports = Counter(x.sport for x in lines)
            if any(n > 1 for n in sports.values()):
                same_sport.add(week.number)
        if resting == 0:
            no_rest.add(week.number)

    ramp, peak = [], 0
    for week in weeks:
        if week.exempt:
            continue
        minutes = training_minutes(week)
        if peak and minutes > peak * RAMP_LIMIT:
            ramp.append(week.number)
        # L'effort d'une course n'a pas de durée prévue : sa semaine paraît trop légère pour
        # servir de référence à la suivante.
        if all(x.sport != Sport.RACE for x in week.lines):
            peak = max(peak, minutes)

    checks = [
        Check("minimum", not low, "Au moins 2 natations, 2 vélos et 3 courses à pied", low),
        Check("hard_day", not twice, "Jamais deux séances dures le même jour", sorted(twice)),
        Check("hard_row", not in_a_row, "Jamais deux jours durs de suite", sorted(in_a_row)),
        Check("double", not same_sport, "Un doublé mélange deux sports", sorted(same_sport)),
        Check("ramp", not ramp, "Charge en hausse de 10 % au plus", ramp),
        Check("empty", not empty, "Une séance ou une récupération chaque jour", sorted(empty)),
    ]
    if rest_days:
        checks.append(
            Check("rest", not no_rest, "Un jour de récupération par semaine", sorted(no_rest))
        )
    return checks
