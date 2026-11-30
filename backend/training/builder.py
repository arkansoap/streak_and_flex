"""
Constructeur de plan : des réponses de l'assistant (`Brief`) à un plan complet (`Draft`).

Fonctions pures, sans base de données ni hasard : les mêmes réponses donnent le même plan,
donc l'aperçu montre exactement ce qui sera créé. Trois étapes :

1. les semaines : phases en remontant depuis la course, charge de chacune ;
2. la disposition : quelle séance quel jour, sous contraintes (recherche avec retour en
   arrière, une seule fois pour les semaines ordinaires) ;
3. le contenu et les durées, puis l'écrêtage de la charge.

Les contraintes sont revérifiées sur le résultat par `checks.py`, qui ne partage pas ce code.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, time, timedelta

from . import library
from .library import Paces, floor5
from .models import ROLE_SPORT, TRIATHLONS, Phase, RaceKind, Role, Sport

MIN_WEEKS, MAX_WEEKS = 4, 52
MAX_RAMP = 1.10
GROWTH, MAX_GROWTH, LIGHT_FACTOR = 1.06, 1.6, 0.7
TAPER_FACTORS = {1: [], 2: [0.7], 3: [0.8, 0.6]}
TAPER_WEEKS = {
    RaceKind.RUN10: 1,
    RaceKind.HALF: 2,
    RaceKind.MARATHON: 3,
    RaceKind.TRAIL: 3,
    RaceKind.TRI_S: 1,
    RaceKind.TRI_M: 2,
    RaceKind.TRI_L: 3,
}
LONG_RUN_CAP = {
    RaceKind.RUN10: 100,
    RaceKind.HALF: 120,
    RaceKind.MARATHON: 165,
    RaceKind.TRAIL: 240,
    RaceKind.TRI_S: 75,
    RaceKind.TRI_M: 105,
    RaceKind.TRI_L: 150,
}
MIN_MINUTES = {
    Role.RUN_LONG: 45,
    Role.RUN_QUALITY: 40,
    Role.RUN_EASY: 30,
    Role.BIKE_LONG: 60,
    Role.BIKE_EASY: 30,
    Role.SWIM: 30,
    Role.STRENGTH: 20,
}
MON, TUE, WED, THU, FRI, SAT, SUN = range(7)
DAY_NAMES = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]
PREFERENCES = {
    Role.RUN_QUALITY: [TUE, THU, WED, FRI, MON, SAT, SUN],
    Role.RUN_EASY: [THU, WED, FRI, TUE, MON, SAT, SUN],
    Role.BIKE_EASY: [WED, THU, FRI, TUE, MON, SAT, SUN],
    Role.SWIM: [WED, FRI, MON, THU, TUE, SAT, SUN],
    Role.STRENGTH: [FRI, THU, MON, TUE, WED, SAT, SUN],
}
FOCUS = {
    Phase.BASE: "Endurance et technique : monter le volume doucement",
    Phase.DEVELOP: "Développer la capacité aérobie : VMA et seuil",
    Phase.SPECIFIC: "Travailler à l'allure de la course",
    Phase.TAPER: "Affûtage : moins de volume, garder du rythme",
    Phase.RACE: "Arriver frais le jour J",
    Phase.RECOVER: "Récupérer, sans objectif",
}


class BuilderError(Exception):
    """Plan impossible avec ces réponses ; le message dit quoi changer."""


@dataclass
class FixedSlot:
    sport: str
    label: str
    minutes: int
    time: time | None = None
    hard: bool = False


@dataclass
class Day:
    sessions: int
    minutes: int
    fixed: list[FixedSlot] = field(default_factory=list)


@dataclass
class SideRace:
    date: date
    kind: str
    name: str


@dataclass
class CustomTemplate:
    role: str
    phases: list[str]
    title: str
    content: str
    duration: int | None


@dataclass
class Brief:
    start: date
    days: list[Day]
    rest_day: int
    minutes: dict[str, int]
    weeks: int = 8
    race_kind: str = ""
    race_date: date | None = None
    race_name: str = ""
    ref_10k: float | None = None
    goal: float | None = None
    side_races: list[SideRace] = field(default_factory=list)
    emphasis: str = ""
    strength: int = 0
    trail: bool = False
    templates: list[CustomTemplate] = field(default_factory=list)


@dataclass
class DraftSession:
    date: date
    role: str
    title: str
    content: str = ""
    duration: int = 0
    hard: bool = False
    time: time | None = None
    race_kind: str = ""
    fixed: bool = False
    auto: bool = False
    sport: str = ""
    # Titre et contenu pour une durée donnée : rappelé si l'écrêtage raccourcit la séance.
    render: Callable[[int], tuple[str, str]] | None = field(default=None, repr=False)

    def shorten(self, minutes: int) -> None:
        self.duration -= minutes
        if self.render:
            self.title, self.content = self.render(self.duration)

    def __post_init__(self):
        self.sport = self.sport or ROLE_SPORT[self.role]


@dataclass
class DraftWeek:
    number: int
    monday: date
    phase: str
    light: bool
    focus: str
    sessions: list[DraftSession] = field(default_factory=list)

    @property
    def exempt(self) -> bool:
        return self.phase in (Phase.RACE, Phase.RECOVER)

    @property
    def minutes(self) -> int:
        return sum(s.duration for s in self.sessions if s.role not in (Role.RECOVERY, Role.RACE))


@dataclass
class Item:
    """Une séance à caser dans la semaine."""

    role: str
    hard: bool = False
    optional: bool = False

    @property
    def sport(self) -> str:
        return ROLE_SPORT[self.role]


@dataclass
class Placed:
    item: Item
    day: int
    fixed: FixedSlot | None = None


def monday_of(day: date) -> date:
    return day - timedelta(days=day.weekday())


def build(brief: Brief) -> list[DraftWeek]:
    """Le plan complet. Lève `BuilderError` si une contrainte ne peut pas être tenue."""
    _validate(brief)
    weeks = _skeleton(brief)
    factors = _factors(weeks)
    standard = _layout(brief, {}, frozenset())
    paces = library.build_paces(brief.ref_10k, brief.race_kind, brief.goal)

    hard_sunday = False
    for week, factor in zip(weeks, factors, strict=True):
        if week.phase == Phase.RACE:
            week.sessions = _race_week(brief, week, paces)
        elif week.phase == Phase.RECOVER:
            week.sessions = []
        else:
            races = {
                (r.date - week.monday).days: r
                for r in brief.side_races
                if monday_of(r.date) == week.monday
            }
            calm = _calm_days(brief, week, races, hard_sunday)
            layout = standard
            if races or any(p.item.hard and p.day in calm for p in standard):
                layout = _layout(brief, races, calm)
            week.sessions = _fill(brief, week, layout, races, factor, paces)
        _add_recovery(week)
        week.sessions.sort(key=lambda s: (s.date, s.time or time(23, 59)))
        hard_sunday = any(s.hard and s.date.weekday() == SUN for s in week.sessions)
    _cap_ramp(weeks)
    return weeks


def _calm_days(
    brief: Brief, week: DraftWeek, races: dict[int, SideRace], hard_sunday: bool
) -> frozenset[int]:
    """
    Jours de la semaine où une séance dure est interdite : la veille et le lendemain d'une
    course, y compris quand elle tombe dans la semaine d'à côté.
    """
    calm = {day + shift for day in races for shift in (-1, 1)}
    if hard_sunday:
        calm.add(MON)
    next_monday = week.monday + timedelta(weeks=1)
    if next_monday == brief.race_date or any(r.date == next_monday for r in brief.side_races):
        calm.add(SUN)
    return frozenset(calm)


def _validate(brief: Brief) -> None:
    if brief.start.weekday() != MON:
        raise BuilderError("Un plan commence un lundi.")
    if brief.race_date:
        if not brief.race_kind:
            raise BuilderError("Choisis le type de la course principale.")
        count = (monday_of(brief.race_date) - brief.start).days // 7 + 1
        if count < MIN_WEEKS:
            raise BuilderError(
                f"La course est trop proche : il faut au moins {MIN_WEEKS} semaines, "
                "semaine de course comprise."
            )
        if count > MAX_WEEKS:
            raise BuilderError(
                f"La course est trop loin : {MAX_WEEKS} semaines au plus. "
                "Commence par un plan d'entretien."
            )
    elif brief.race_kind:
        raise BuilderError("Il manque la date de la course principale.")
    elif not MIN_WEEKS <= brief.weeks <= MAX_WEEKS:
        raise BuilderError(f"Un plan dure de {MIN_WEEKS} à {MAX_WEEKS} semaines.")
    if not any(brief.minutes.values()):
        raise BuilderError("Indique ton volume actuel, même approximatif.")

    rest = brief.days[brief.rest_day]
    if rest.fixed:
        raise BuilderError(
            f"Le {DAY_NAMES[brief.rest_day]} est ton jour de récupération "
            "et il porte un créneau fixe : déplace l'un des deux."
        )
    for index, day in enumerate(brief.days):
        if sum(f.minutes for f in day.fixed) > day.minutes and day.fixed:
            raise BuilderError(
                f"Le {DAY_NAMES[index]}, les créneaux fixes dépassent la durée disponible."
            )
        if any(n > 1 for n in Counter(f.sport for f in day.fixed).values()):
            raise BuilderError(
                f"Le {DAY_NAMES[index]}, deux créneaux fixes du même sport : "
                "un doublé mélange deux sports."
            )
        if sum(f.hard for f in day.fixed) > 1:
            raise BuilderError(f"Le {DAY_NAMES[index]} porte deux créneaux fixes durs.")
    for index in range(7):
        following = (index + 1) % 7
        if any(f.hard for f in brief.days[index].fixed) and any(
            f.hard for f in brief.days[following].fixed
        ):
            raise BuilderError(
                f"Créneaux fixes durs {DAY_NAMES[index]} et {DAY_NAMES[following]} : "
                "jamais deux jours durs de suite."
            )

    last = brief.race_date or brief.start + timedelta(weeks=brief.weeks, days=-1)
    seen: set[date] = set()
    for race in brief.side_races:
        label = race.name or RaceKind(race.kind).label
        if not brief.start <= race.date <= last:
            raise BuilderError(f"« {label} » tombe hors du plan.")
        if brief.race_date and race.date >= monday_of(brief.race_date):
            raise BuilderError(f"« {label} » tombe la semaine de la course principale.")
        if monday_of(race.date) in seen:
            raise BuilderError("Une seule course secondaire par semaine.")
        seen.add(monday_of(race.date))


def _skeleton(brief: Brief) -> list[DraftWeek]:
    """Les semaines et leur phase, en remontant depuis la course."""
    if brief.race_date:
        total = (monday_of(brief.race_date) - brief.start).days // 7 + 1
        taper = min(TAPER_WEEKS[brief.race_kind] - 1, max(0, total - 3))
        build_weeks = total - 1 - taper
        specific = min(8, round(build_weeks * 0.4))
        develop = min(8, round((build_weeks - specific) * 0.55))
        phases = [Phase.BASE] * (build_weeks - specific - develop)
        phases += [Phase.DEVELOP] * develop + [Phase.SPECIFIC] * specific
        phases += [Phase.TAPER] * taper + [Phase.RACE, Phase.RECOVER]
    else:
        half = (brief.weeks + 1) // 2
        phases = [Phase.BASE] * half + [Phase.DEVELOP] * (brief.weeks - half)

    weeks = []
    for index, phase in enumerate(phases):
        building = phase in (Phase.BASE, Phase.DEVELOP, Phase.SPECIFIC)
        following = phases[index + 1] if index + 1 < len(phases) else None
        # Pas d'allégée juste avant l'affûtage ou la course : la charge y baisse déjà.
        light = building and index % 4 == 3 and following not in (Phase.TAPER, Phase.RACE)
        weeks.append(
            DraftWeek(
                number=index + 1,
                monday=brief.start + timedelta(weeks=index),
                phase=phase,
                light=light,
                focus="Semaine allégée : assimiler le travail" if light else FOCUS[phase],
            )
        )
    return weeks


def _factors(weeks: list[DraftWeek]) -> list[float]:
    """Charge de chaque semaine, rapportée au volume de départ."""
    level, factors, tapered = 1.0, [], 0
    taper_total = sum(w.phase == Phase.TAPER for w in weeks)
    taper = TAPER_FACTORS[min(taper_total + 1, 3)]
    for week in weeks:
        if week.phase == Phase.TAPER:
            factors.append(level * taper[min(tapered, len(taper) - 1)])
            tapered += 1
        elif week.exempt:
            factors.append(level * 0.3)
        elif week.light:
            factors.append(level * LIGHT_FACTOR)
        else:
            if factors:
                level = min(level * GROWTH, MAX_GROWTH)
            factors.append(level)
    return factors


def _hard_on(layout: list[Placed], day: int) -> bool:
    return any(p.day == day and p.item.hard for p in layout)


def _items(brief: Brief, races: dict[int, SideRace], relaxed: bool) -> list[Item]:
    """
    Ce qu'il faut caser, du plus contraint au plus souple, créneaux fixes et courses déduits.

    Une course secondaire remplace la sortie longue ; un triathlon remplace aussi le vélo
    long et une natation. `relaxed` transforme la séance de qualité en footing : dernier
    recours quand une course laisse trop peu de jours pour l'espacer.
    """
    items = [
        Item(Role.BIKE_LONG),
        Item(Role.RUN_LONG, hard=True),
        Item(Role.RUN_EASY) if relaxed else Item(Role.RUN_QUALITY, hard=True),
        Item(Role.RUN_EASY),
        Item(Role.SWIM),
        Item(Role.SWIM),
        Item(Role.BIKE_EASY),
    ]
    extra = {Sport.SWIM: Role.SWIM, Sport.BIKE: Role.BIKE_EASY, Sport.RUN: Role.RUN_EASY}
    if brief.emphasis:
        items.append(Item(extra[brief.emphasis], optional=True))
    items += [Item(Role.STRENGTH, optional=True)] * brief.strength

    def remove(*roles: str) -> None:
        for role in roles:
            found = next((i for i in items if i.role == role), None)
            if found:
                items.remove(found)
                return

    for race in races.values():
        remove(Role.RUN_LONG)
        if race.kind in TRIATHLONS:
            remove(Role.BIKE_LONG)
            remove(Role.SWIM)
    for index, day in enumerate(brief.days):
        if index in races:
            continue
        for slot in day.fixed:
            if slot.sport == Sport.RUN and slot.hard:
                remove(Role.RUN_QUALITY, Role.RUN_EASY)
            elif slot.sport == Sport.RUN:
                remove(Role.RUN_EASY)
            elif slot.sport == Sport.BIKE:
                remove(Role.BIKE_EASY)
            elif slot.sport == Sport.SWIM:
                remove(Role.SWIM)
            elif slot.sport == Sport.STRENGTH:
                remove(Role.STRENGTH)
    return items


def _fixed_item(slot: FixedSlot, calm: bool) -> Item:
    """Un créneau fixe dur tombant un jour calme est pris en souplesse."""
    roles = {
        Sport.RUN: Role.RUN_QUALITY if slot.hard else Role.RUN_EASY,
        Sport.BIKE: Role.BIKE_EASY,
        Sport.SWIM: Role.SWIM,
        Sport.STRENGTH: Role.STRENGTH,
    }
    return Item(roles[slot.sport], hard=slot.hard and not calm)


def _layout(brief: Brief, races: dict[int, SideRace], calm: frozenset[int]) -> list[Placed]:
    """
    Répartit les séances sur les jours. Essaie d'abord tout, puis renonce aux options
    (renfo, séance en plus), puis, les semaines de course secondaire, à la séance de qualité.
    Les minimums hebdomadaires ne sont jamais sacrifiés : s'ils ne tiennent pas, on le dit.
    """
    fixed = [
        Placed(_fixed_item(slot, index in calm), index, slot)
        for index, day in enumerate(brief.days)
        if index not in races
        for slot in day.fixed
    ]
    for relaxed in (False, True) if races or calm else (False,):
        items = _items(brief, races, relaxed)
        while True:
            for rest_day in _rest_days(brief, races):
                placed = _search(brief, items, list(fixed), {*races, rest_day}, calm)
                if placed is not None:
                    return placed
            droppable = [i for i in items if i.optional]
            if not droppable:
                break
            items.remove(droppable[-1])
    where = ""
    if races:
        day = next(iter(races.values())).date
        where = f" la semaine du {monday_of(day):%d/%m}"
    raise BuilderError(
        f"Impossible de caser 2 natations, 2 vélos et 3 courses à pied{where} avec ces "
        "disponibilités : ouvre un jour, autorise un doublé ou allonge une journée. "
        "Il faut aussi deux jours non consécutifs pour les séances dures."
    )


def _rest_days(brief: Brief, races: dict[int, SideRace]) -> list[int]:
    """Le jour de récupération ; si une course tombe dessus, les remplaçants possibles, en
    commençant par le lendemain de la course."""
    if brief.rest_day not in races:
        return [brief.rest_day]
    after = [(brief.rest_day + shift) % 7 for shift in range(1, 7)]
    return [d for d in after if d not in races and not brief.days[d].fixed]


def _candidates(brief: Brief, role: str) -> list[int]:
    if role == Role.BIKE_LONG:
        tie = [SAT, SUN, FRI, WED, THU, TUE, MON]
    elif role == Role.RUN_LONG:
        tie = [SUN, SAT, FRI, WED, THU, TUE, MON]
    else:
        return PREFERENCES[role]
    return sorted(range(7), key=lambda d: (-brief.days[d].minutes, tie.index(d)))


def _search(brief, items, placed, closed, calm) -> list[Placed] | None:
    """Recherche en profondeur : premier placement qui respecte tout, dans l'ordre préféré."""
    if not items:
        return placed
    item, rest = items[0], items[1:]
    for day in _candidates(brief, item.role):
        if not _fits(brief, item, day, placed, closed, calm):
            continue
        found = _search(brief, rest, [*placed, Placed(item, day)], closed, calm)
        if found is not None:
            return found
    return None


def _fits(brief, item, day, placed, closed, calm) -> bool:
    if day in closed:
        return False
    here = [p for p in placed if p.day == day]
    slot = brief.days[day]
    if len(here) >= max(slot.sessions, len(slot.fixed)):
        return False
    if any(p.item.sport == item.sport for p in here):
        return False
    used = sum(p.fixed.minutes if p.fixed else MIN_MINUTES[p.item.role] for p in here)
    if used + MIN_MINUTES[item.role] > slot.minutes:
        return False
    if not item.hard:
        return True
    if any(p.item.hard for p in here):
        return False
    neighbours = {(day - 1) % 7, (day + 1) % 7}
    return day not in calm and not any(p.item.hard and p.day in neighbours for p in placed)


def _pick(brief: Brief, week: DraftWeek, role: str, index: int, cap: int) -> CustomTemplate | None:
    """Une séance de la banque personnelle, une fois sur deux, si elle tient dans le créneau."""
    options = [
        t
        for t in brief.templates
        if t.role == role
        and (not t.phases or week.phase in t.phases)
        and (t.duration is None or t.duration <= cap)
    ]
    turn = week.number + index
    return options[turn // 2 % len(options)] if options and turn % 2 == 0 else None


def _targets(brief: Brief, layout: list[Placed], factor: float) -> dict[int, int]:
    """Durée visée de chaque séance placée, d'après le volume de son sport."""
    run, bike, swim = (
        brief.minutes.get(s, 0) * factor for s in (Sport.RUN, Sport.BIKE, Sport.SWIM)
    )
    counts = Counter(p.item.role for p in layout)
    boost = 1.1
    run *= boost if brief.emphasis == Sport.RUN else 1
    bike *= boost if brief.emphasis == Sport.BIKE else 1
    swim *= boost if brief.emphasis == Sport.SWIM else 1
    long_cap = LONG_RUN_CAP.get(brief.race_kind, 120)
    wanted = {
        Role.RUN_LONG: min(run * 0.42, long_cap),
        Role.RUN_QUALITY: run * 0.3,
        Role.RUN_EASY: run * 0.28 / max(1, counts[Role.RUN_EASY]),
        Role.BIKE_LONG: bike * 0.65,
        Role.BIKE_EASY: bike * 0.35 / max(1, counts[Role.BIKE_EASY]),
        Role.SWIM: min(swim / max(1, counts[Role.SWIM]), 90),
        Role.STRENGTH: 30,
    }
    return {
        i: p.fixed.minutes
        if p.fixed
        else max(MIN_MINUTES[p.item.role], floor5(wanted[p.item.role]))
        for i, p in enumerate(layout)
    }


def _fill(brief, week, layout, races, factor, paces) -> list[DraftSession]:
    """
    Donne à chaque séance placée sa durée et son contenu. Jour par jour, dans l'ordre de
    placement : chaque séance peut prendre ce qui reste de la journée, moins le minimum de
    celles qui suivent. La journée tient donc toujours dans ses disponibilités.
    """
    targets = _targets(brief, layout, factor)
    sessions: list[DraftSession] = []
    seen: Counter = Counter()
    for offset in range(7):
        here = [i for i, p in enumerate(layout) if p.day == offset]
        left = brief.days[offset].minutes
        day = week.monday + timedelta(days=offset)
        for rank, i in enumerate(here):
            placed, role = layout[i], layout[i].item.role
            index = seen[role]
            seen[role] += 1
            if placed.fixed:
                session = _fixed_session(placed, day)
            else:
                cap = left - sum(_floor_of(layout[j]) for j in here[rank + 1 :])
                minutes = floor5(min(targets[i], cap))
                session = _session(brief, week, role, day, index, minutes, cap, paces)
                session.hard = placed.item.hard
            left -= session.duration
            sessions.append(session)
    for offset, race in races.items():
        sessions.append(
            DraftSession(
                week.monday + timedelta(days=offset),
                Role.RACE,
                race.name or RaceKind(race.kind).label,
                "Course secondaire : elle remplace la sortie longue, sans chercher la performance.",
                hard=True,
                race_kind=race.kind,
            )
        )
    return sessions


def _floor_of(placed: Placed) -> int:
    return placed.fixed.minutes if placed.fixed else MIN_MINUTES[placed.item.role]


def _fixed_session(placed: Placed, day: date) -> DraftSession:
    slot = placed.fixed
    assert slot is not None
    title = slot.label or f"{Sport(slot.sport).label} (créneau fixe)"
    eased = slot.hard and not placed.item.hard
    content = "Créneau fixe." + (
        " À prendre souple : une course est toute proche." if eased else ""
    )
    return DraftSession(
        day,
        placed.item.role,
        title,
        content,
        slot.minutes,
        placed.item.hard,
        slot.time,
        fixed=True,
    )


def _session(
    brief: Brief,
    week: DraftWeek,
    role: str,
    day: date,
    index: int,
    minutes: int,
    cap: int,
    paces: Paces,
) -> DraftSession:
    custom = _pick(brief, week, role, index, cap)
    if custom:
        duration = custom.duration or minutes
        return DraftSession(day, role, custom.title, custom.content, duration)
    if role == Role.RUN_QUALITY:
        return _quality(brief, week, day, minutes, cap, paces)
    if role == Role.RUN_LONG:

        def long_run(m):
            return library.long_run(week.phase, week.light, week.number, m, paces, brief.trail)

        return DraftSession(day, role, *long_run(minutes), minutes, render=long_run)
    if role == Role.RUN_EASY:
        name = "Footing + 6 lignes droites" if (week.number + index) % 2 else "Footing"

        def easy_run(m):
            return name, f"{m}' {paces.easy}."

        return DraftSession(day, role, *easy_run(minutes), minutes, render=easy_run)
    if role == Role.BIKE_LONG:

        def long_bike(m):
            return library.bike_long(week.phase, week.light, week.number, m)

        return DraftSession(day, role, *long_bike(minutes), minutes, render=long_bike)
    if role == Role.BIKE_EASY:

        def easy_bike(m):
            return "Vélo souple", f"{m}' souples, cadence autour de 90."

        return DraftSession(day, role, *easy_bike(minutes), minutes, render=easy_bike)
    sets = library.SWIM_SETS if role == Role.SWIM else library.STRENGTH_SETS
    title, content = sets[(week.number + index) % len(sets)]
    return DraftSession(day, role, title, content, minutes)


def _quality(brief, week, day, minutes, cap, paces) -> DraftSession:
    """
    La séance de répétitions du jour : on tourne dans la liste de la phase en gardant
    celles qui tiennent dans le créneau, et en préférant celles proches de la durée visée.
    """
    options = library.quality_options(week.phase, brief.race_kind)
    limit = min(cap, max(minutes * 1.25, 55))
    if week.light:
        limit = min(limit, 55)
    fitting = [o for o in options if o.total(paces) <= limit]
    if not fitting:
        fitting = [o for o in (library.SHORTEST,) if o.total(paces) <= cap]
    if not fitting:
        return DraftSession(
            day,
            Role.RUN_QUALITY,
            "Fartlek court",
            f"{MIN_MINUTES[Role.RUN_QUALITY]}' dont 6 × 1' vives, 1' souple entre chaque.",
            MIN_MINUTES[Role.RUN_QUALITY],
        )
    chosen = fitting[week.number % len(fitting)]
    return DraftSession(
        day, Role.RUN_QUALITY, chosen.title(), chosen.content(paces), chosen.total(paces)
    )


def _race_week(brief: Brief, week: DraftWeek, paces: Paces) -> list[DraftSession]:
    """
    Semaine de la course principale : trois rappels courts et rien d'autre. Ni natation ni
    renfo imposés avant une course à pied (bilan du 10 km d'octobre 2024).
    """
    assert brief.race_date is not None
    triathlon = brief.race_kind in TRIATHLONS
    plan = [
        (5, Role.SWIM, "Natation souple", "30' faciles, quelques accélérations.", 30)
        if triathlon
        else (5, Role.RUN_EASY, "Footing", f"40' {paces.easy}.", 40),
        (4, Role.BIKE_EASY, "Vélo souple", "45' souples, 3 × 1' vives.", 45) if triathlon else None,
        (3, Role.RUN_EASY, "Rappel d'allure", f"30' dont 3 × 1' {paces.text('race')}.", 30),
        (1, Role.RUN_EASY, "Déblocage", "20' très souples et 4 lignes droites.", 20),
    ]
    sessions = []
    for entry in plan:
        if entry is None:
            continue
        before, role, title, content, minutes = entry
        day = brief.race_date - timedelta(days=before)
        if day >= week.monday:
            sessions.append(DraftSession(day, role, title, content, minutes))
    sessions.append(
        DraftSession(
            brief.race_date,
            Role.RACE,
            brief.race_name or RaceKind(brief.race_kind).label,
            "Course principale.",
            hard=True,
            race_kind=brief.race_kind,
        )
    )
    return sessions


def recovery_session(day: date) -> DraftSession:
    return DraftSession(
        day,
        Role.RECOVERY,
        library.RECOVERY_TITLE,
        library.RECOVERY_CONTENT,
        library.RECOVERY_MINUTES,
        auto=True,
    )


def _add_recovery(week: DraftWeek) -> None:
    """Tout jour sans séance devient un jour de récupération."""
    taken = {s.date for s in week.sessions}
    for offset in range(7):
        day = week.monday + timedelta(days=offset)
        if day not in taken:
            week.sessions.append(recovery_session(day))


def _cap_ramp(weeks: list[DraftWeek]) -> None:
    """
    Écrête la charge : une semaine ne dépasse jamais de plus de 10 % la plus grosse semaine
    déjà faite. Les arrondis et le choix des séances de qualité peuvent y conduire ; on
    raccourcit alors les séances longues, par pas de cinq minutes, sans toucher aux créneaux
    fixes ni aux répétitions. Une semaine de course ne sert pas de référence : l'effort de la
    course n'est pas dans ses minutes.
    """
    reducible = {Role.RUN_LONG, Role.RUN_EASY, Role.BIKE_LONG, Role.BIKE_EASY, Role.SWIM}
    peak = 0
    for week in weeks:
        if week.exempt:
            continue
        limit = peak * MAX_RAMP if peak else None
        while limit is not None and week.minutes > limit:
            options = [
                s
                for s in week.sessions
                if s.role in reducible and not s.fixed and s.duration - 5 >= MIN_MINUTES[s.role]
            ]
            if not options:
                break
            max(options, key=lambda s: s.duration).shorten(5)
        if not any(s.role == Role.RACE for s in week.sessions):
            peak = max(peak, week.minutes)
