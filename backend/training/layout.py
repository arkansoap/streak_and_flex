"""
Quelles séances dans la semaine, et quel jour.

Le nombre de séances n'est jamais donné d'avance : il découle du volume de la semaine, de 3 à 15,
puis de ce que les journées peuvent contenir. Si tout ne tient pas, les moins utiles à l'objectif
sont laissées de côté ; un plan n'est pas refusé pour ça.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field, replace
from datetime import time

from .models import ROLE_SPORT, TRIATHLONS, RaceKind, Role, Sport

MIN_SESSIONS, MAX_SESSIONS = 3, 15
MAX_A_DAY = 4
MAX_HARD_DAYS = 3
DOUBLE_RUN_MINUTES = 600
MIN_MINUTES = {
    Role.RUN_LONG: 45,
    Role.RUN_QUALITY: 40,
    Role.RUN_EASY: 25,
    Role.BIKE_LONG: 60,
    Role.BIKE_QUALITY: 40,
    Role.BIKE_EASY: 30,
    Role.SWIM: 30,
    Role.STRENGTH: 20,
}
# Volume de la semaine (min) : séances au début et à la fin de la tranche.
BANDS = [
    (0, 180, 3, 4),
    (180, 270, 5, 6),
    (270, 420, 7, 9),
    (420, 600, 9, 11),
    (600, 840, 11, 13),
    (840, 1080, 13, 15),
]
IDEAL_MINUTES = {Sport.RUN: 55, Sport.BIKE: 75, Sport.SWIM: 55}
EASY_ROLE = {Sport.RUN: Role.RUN_EASY, Sport.BIKE: Role.BIKE_EASY, Sport.SWIM: Role.SWIM}
LONG_ROLES = (Role.RUN_LONG, Role.BIKE_LONG)
LEAD_BONUS = 1.6
SEARCH_STEPS = 700

MON, TUE, WED, THU, FRI, SAT, SUN = range(7)
PREFERENCES = {
    Role.RUN_QUALITY: [TUE, THU, WED, FRI, MON, SAT, SUN],
    Role.RUN_EASY: [THU, WED, FRI, TUE, MON, SAT, SUN],
    Role.BIKE_QUALITY: [THU, WED, FRI, TUE, MON, SAT, SUN],
    Role.BIKE_EASY: [WED, THU, FRI, TUE, MON, SAT, SUN],
    Role.SWIM: [WED, FRI, MON, THU, TUE, SAT, SUN],
    Role.STRENGTH: [FRI, THU, MON, TUE, WED, SAT, SUN],
}


@dataclass(frozen=True)
class FixedSlot:
    """
    Un créneau imposé par l'emploi du temps. `kind` : `easy`, `quality` ou `long` ; vide, il se
    déduit (`hard` vaut qualité, sinon la durée décide). `content` : `club` (le club décide) ou
    `bank` (une séance de la banque, choisie par le plan).
    """

    sport: str
    label: str
    minutes: int
    time: time | None = None
    hard: bool = False
    kind: str = ""
    content: str = "club"


@dataclass
class Day:
    """Temps disponible un jour donné. `limit` : séances au plus, si Thibault en fixe un."""

    minutes: int
    limit: int | None = None
    fixed: list[FixedSlot] = field(default_factory=list)


@dataclass(frozen=True)
class Item:
    """
    Une séance à caser. `extra` : elle vient après l'essentiel et se laisse de côté. `bonus` : un
    footing qui remplace un sport absent, hors de la règle des +10 %.
    """

    role: str
    hard: bool = False
    extra: bool = False
    bonus: bool = False

    @property
    def sport(self) -> str:
        return ROLE_SPORT[self.role]


@dataclass
class Placed:
    item: Item
    day: int
    fixed: FixedSlot | None = None
    # Séance déjà au plan (faite, retouchée) : elle occupe sa place et ne se construit pas.
    kept: bool = False


@dataclass
class Frame:
    """Ce que la semaine permet : jours fermés, calmes, courts, sans course à pied."""

    days: list[Day]
    rest_day: int
    races: frozenset[int] = frozenset()
    closed: frozenset[int] = frozenset()
    calm: frozenset[int] = frozenset()
    no_run: frozenset[int] = frozenset()
    short: frozenset[int] = frozenset()
    double_run: bool = False
    # Durée visée des sorties longues, arrondie à la demi-heure : elles vont où elles tiennent.
    needs: tuple[tuple[str, int], ...] = ()
    # Semaine à part : sports impossibles tel jour, jours déjà vécus, séances déjà au plan.
    out: frozenset[tuple[str, int]] = frozenset()
    lived: frozenset[int] = frozenset()
    kept: tuple[Placed, ...] = ()
    # Peu de temps : garder les séances dures plutôt que le plus de séances possible.
    hard_first: bool = False

    def key(self) -> tuple:
        sets = (self.races, self.closed, self.calm, self.no_run, self.short, self.hard_first)
        days = tuple((d.minutes, d.limit) for d in self.days)
        kept = tuple((p.item, p.day, p.fixed.minutes if p.fixed else 0) for p in self.kept)
        return (self.rest_day, *sets, self.double_run, self.needs, self.out, self.lived, days, kept)


def session_count(minutes: float) -> int:
    """De 3 à 15 séances selon le volume de la semaine."""
    for low, high, first, last in BANDS:
        if minutes < high:
            return first + int((minutes - low) / (high - low) * (last - first + 1))
    return MAX_SESSIONS


def week_items(
    count: int,
    minutes: dict[str, float],
    easy: dict[str, float],
    kind: str,
    easy_only: bool,
    emphasis: str,
    double: bool,
    runs: int = 5,
    no_more_runs: bool = False,
) -> list[Item]:
    """
    Les séances voulues, de la plus utile à la moins utile. D'abord l'essentiel de l'objectif,
    ensuite les courses à pied voulues (`runs`), 2 natations et 2 vélos, puis des séances en plus là
    où le volume d'un sport est le moins réparti, avec une préférence pour la course à pied, la plus
    simple à caser, sauf pour un triathlon.

    `easy` : ce qui reste à chaque sport, longue et qualité déduites ; une séance de plus n'est
    ajoutée que si ce reste la remplit, sinon elle gonflerait la charge. `no_more_runs` : semaine
    allégée ou d'affûtage, sans course à pied ajoutée.
    """
    swim, bike, run = (EASY_ROLE[s] for s in (Sport.SWIM, Sport.BIKE, Sport.RUN))
    if easy_only and kind == RaceKind.SWIMRUN:
        core = [Item(r) for r in (swim, run, run, swim, bike, run, swim)]
    elif easy_only:
        core = [Item(r) for r in (swim, bike, run, run, swim, bike, run)]
    elif kind in TRIATHLONS:
        core = [
            Item(Role.BIKE_LONG),
            Item(Role.RUN_LONG, hard=True),
            Item(swim),
            Item(Role.RUN_QUALITY, hard=True),
            Item(bike),
            Item(swim),
            *[Item(run)] * max(0, runs - 2),
        ]
    elif kind == RaceKind.SWIMRUN:
        # Course et natation mènent ; le vélo garde une sortie souple, en dernier.
        core = [
            Item(Role.RUN_LONG, hard=True),
            Item(swim),
            Item(Role.RUN_QUALITY, hard=True),
            Item(swim),
            *[Item(run)] * min(2, max(0, runs - 2)),
            Item(swim),
            *[Item(run)] * max(0, runs - 4),
            Item(bike),
        ]
    else:
        other = [Item(Role.BIKE_LONG), Item(swim)]
        if minutes.get(Sport.SWIM, 0) > minutes.get(Sport.BIKE, 0):
            other.reverse()
        core = [
            Item(Role.RUN_LONG, hard=True),
            Item(Role.RUN_QUALITY, hard=True),
            other[0],
            *[Item(run)] * min(2, max(0, runs - 2)),
            other[1],
            *[Item(run)] * max(0, runs - 4),
            Item(bike),
            Item(swim),
        ]
    items = core[:count]
    total = Counter(i.sport for i in items)
    small = Counter(i.sport for i in items if i.role in EASY_ROLE.values())
    lead = set(IDEAL_MINUTES) if kind in TRIATHLONS else {Sport.RUN}
    if kind == RaceKind.SWIMRUN:
        lead = {Sport.RUN, Sport.SWIM}

    most_runs = runs if no_more_runs else 9 if double else 6

    def fills(sport):
        return easy.get(sport, 0) / (small[sport] + 1) >= MIN_MINUTES[EASY_ROLE[sport]]

    while len(core) <= len(items) < count:
        open_sports = [
            s for s in IDEAL_MINUTES if total[s] < (most_runs if s == Sport.RUN else 6) and fills(s)
        ]
        if not open_sports:
            break

        def need(sport):
            bonus = (LEAD_BONUS if sport in lead else 1) * (1.5 if sport == emphasis else 1)
            return easy[sport] / max(1, small[sport]) / IDEAL_MINUTES[sport] * bonus

        sport = max(open_sports, key=need)
        items.append(Item(EASY_ROLE[sport], extra=True))
        total[sport] += 1
        small[sport] += 1
    if emphasis and fills(emphasis) and len(items) >= len(core) and not easy_only:
        items.append(Item(EASY_ROLE[emphasis], extra=True))
    return items


def arrange(items: list[Item], strength: int, frame: Frame) -> list[Placed]:
    """
    La meilleure disposition possible. L'essentiel se place par recherche avec retour en arrière ;
    s'il ne tient pas, on assouplit les séances dures, puis on renonce à la moins utile. Les
    séances en plus et le renfo se posent ensuite, chacun s'il reste une place.
    """
    core = [i for i in items if not i.extra]
    # Le renfo demandé garde sa place : ce sont les séances en plus qui cèdent à quinze.
    extras = [i for i in items if i.extra][: max(0, MAX_SESSIONS - strength - len(core))]
    best: list[Placed] = []
    for rest_day in _rest_days(frame):
        found = _arrange_core(core, replace(frame, rest_day=rest_day))
        if len(found) > len(best):
            best = found
        if len([p for p in best if not p.fixed]) >= len(core):
            break
    rest = _rest_of(frame, best)
    final = replace(frame, rest_day=rest)
    strength = max(0, strength - sum(p.item.role == Role.STRENGTH for p in frame.kept))
    for item in [*extras, *[Item(Role.STRENGTH, extra=True)] * strength]:
        if len(best) >= MAX_SESSIONS:
            break
        day = next((d for d in _candidates(final, item, best) if _fits(final, item, d, best)), None)
        if day is not None:
            best = [*best, Placed(item, day)]
    return best


def _rest_days(frame: Frame) -> list[int]:
    """Le jour de récupération ; si une course tombe dessus, ses remplaçants, lendemain d'abord."""
    taken = frame.races
    if frame.rest_day not in taken:
        return [frame.rest_day]
    after = [(frame.rest_day + shift) % 7 for shift in range(1, 7)]
    return [d for d in after if d not in taken and not frame.days[d].fixed] or [frame.rest_day]


def _rest_of(frame: Frame, placed: list[Placed]) -> int:
    used = {p.day for p in placed}
    options = _rest_days(frame)
    return next((d for d in options if d not in used), options[0])


# Dès cette durée, un créneau sans type est une sortie longue.
LONG_SLOT_MINUTES = {Sport.RUN: 90, Sport.BIKE: 120}
SLOT_ROLES = {
    Sport.RUN: {"easy": Role.RUN_EASY, "quality": Role.RUN_QUALITY, "long": Role.RUN_LONG},
    Sport.BIKE: {"easy": Role.BIKE_EASY, "quality": Role.BIKE_QUALITY, "long": Role.BIKE_LONG},
}
HARD_SLOT_ROLES = (Role.RUN_QUALITY, Role.BIKE_QUALITY, Role.RUN_LONG)


def slot_kind(slot: FixedSlot) -> str:
    """Le type du créneau : celui choisi, sinon déduit. Natation et renfo restent faciles."""
    if slot.sport not in SLOT_ROLES:
        return "easy"
    if slot.kind:
        return slot.kind
    if slot.hard:
        return "quality"
    return "long" if slot.minutes >= LONG_SLOT_MINUTES[slot.sport] else "easy"


def slot_role(slot: FixedSlot) -> str:
    if slot.sport == Sport.SWIM:
        return Role.SWIM
    if slot.sport == Sport.STRENGTH:
        return Role.STRENGTH
    return SLOT_ROLES[slot.sport][slot_kind(slot)]


def slot_hard(slot: FixedSlot) -> bool:
    """Un créneau qui compte comme un jour dur : qualité, ou sortie longue à pied."""
    return slot_role(slot) in HARD_SLOT_ROLES


def fixed_placed(frame: Frame) -> list[Placed]:
    """
    Les créneaux fixes qui ont lieu, chacun à la place de la séance de son type. Un créneau dur
    un jour calme est pris en souplesse.
    """
    found = list(frame.kept)
    mine = {(p.item.sport, p.day) for p in frame.kept}
    for index, day in enumerate(frame.days):
        if index in frame.races or index in frame.closed or index in frame.lived:
            continue
        for slot in day.fixed:
            if slot.sport == Sport.RUN and index in frame.no_run:
                continue
            if (slot.sport, index) in frame.out or (slot.sport, index) in mine:
                continue
            if slot.minutes > day.minutes:
                continue
            hard = slot_hard(slot) and index not in frame.calm
            role = slot_role(slot)
            found.append(Placed(Item(role, hard), index, slot))
    return found


def _without_fixed(core: list[Item], fixed: list[Placed]) -> list[Item]:
    """Un créneau fixe tient lieu de la séance équivalente."""
    left = list(core)
    swaps = {
        Role.RUN_QUALITY: [Role.RUN_QUALITY, Role.RUN_EASY],
        Role.RUN_EASY: [Role.RUN_EASY],
        Role.RUN_LONG: [Role.RUN_LONG],
        Role.BIKE_LONG: [Role.BIKE_LONG],
        Role.BIKE_QUALITY: [Role.BIKE_QUALITY, Role.BIKE_EASY],
        Role.BIKE_EASY: [Role.BIKE_EASY, Role.BIKE_QUALITY],
        Role.SWIM: [Role.SWIM],
    }
    for placed in fixed:
        for role in swaps.get(placed.item.role, []):
            match = next((i for i in left if i.role == role), None)
            if match:
                left.remove(match)
                break
    return left


def _softened(items: list[Item], level: int) -> list[Item]:
    """1 : la qualité devient facile. 2 : les sorties longues aussi."""
    swaps = {}
    if level >= 1:
        swaps |= {Role.RUN_QUALITY: Role.RUN_EASY, Role.BIKE_QUALITY: Role.BIKE_EASY}
    if level >= 2:
        swaps |= {Role.RUN_LONG: Role.RUN_EASY, Role.BIKE_LONG: Role.BIKE_EASY}
    return [Item(swaps[i.role], extra=i.extra) if i.role in swaps else i for i in items]


def _arrange_core(core: list[Item], frame: Frame) -> list[Placed]:
    fixed = fixed_placed(frame)
    wanted = _without_fixed(core, fixed)
    room = sum(_room(frame, d) for d in range(7))
    most = min(len(wanted), room - sum(_open(frame, p.day) for p in fixed))
    order = [(size, level) for size in range(most, -1, -1) for level in (0, 1, 2)]
    if len(core) < 7 or frame.hard_first:
        # L'équilibre ne tient plus : une séance dure gardée vaut mieux que deux faciles de plus.
        order.sort(key=lambda choice: most - choice[0] + 2.5 * choice[1])
    tried: list[list[Item]] = []
    for size, level in order:
        items = _softened(wanted[:size], level)
        if items in tried:
            continue
        tried.append(items)
        # Les plus contraintes d'abord : dures, puis longues.
        ordered = sorted(items, key=lambda i: (not i.hard, -MIN_MINUTES[i.role]))
        found = _search(frame, ordered, list(fixed), [SEARCH_STEPS])
        if found is not None:
            return found
    return fixed


def _open(frame: Frame, day: int) -> bool:
    blocked = frame.races | frame.closed | frame.lived
    return day not in blocked and day != frame.rest_day


def _room(frame: Frame, day: int) -> int:
    """Nombre de séances qu'un jour peut porter, au mieux."""
    if not _open(frame, day):
        return 0
    slot = frame.days[day]
    by_time = slot.minutes // min(MIN_MINUTES.values())
    return max(len(slot.fixed), min(_limit(slot), by_time))


def _limit(slot: Day) -> int:
    return MAX_A_DAY if slot.limit is None else min(slot.limit, MAX_A_DAY)


def _candidates(frame: Frame, item: Item, placed: list[Placed]) -> list[int]:
    """Les jours à essayer, du plus naturel au moins naturel, les jours vides d'abord."""
    here = Counter(p.day for p in placed)
    if item.role in LONG_ROLES:
        # Une longue par jour, là où elle tient ; à temps suffisant, l'habitude du week-end.
        weekend = [SAT, SUN] if item.role == Role.BIKE_LONG else [SUN, SAT]
        tie = [*weekend, FRI, WED, THU, TUE, MON]
        need = max(90, dict(frame.needs).get(item.role, 0))
        taken = {p.day for p in placed if p.item.role in LONG_ROLES}
        return sorted(
            range(7), key=lambda d: (d in taken, -min(frame.days[d].minutes, need), tie.index(d))
        )
    prefer = PREFERENCES[item.role]
    if item.role == Role.STRENGTH:
        # Après une séance facile plutôt que sur un jour dur ou très rempli.
        hard = {p.day for p in placed if p.item.hard}
        return sorted(prefer, key=lambda d: (d in hard, here[d] > 1, prefer.index(d)))
    return sorted(prefer, key=lambda d: (here[d], prefer.index(d)))


def _search(frame, items, placed, budget) -> list[Placed] | None:
    """Recherche en profondeur : premier placement qui respecte tout, dans l'ordre préféré."""
    if not items:
        return placed
    budget[0] -= 1
    if budget[0] < 0:
        return None
    item, rest = items[0], items[1:]
    for day in _candidates(frame, item, placed):
        if not _fits(frame, item, day, placed):
            continue
        found = _search(frame, rest, [*placed, Placed(item, day)], budget)
        if found is not None:
            return found
    return None


def _fits(frame: Frame, item: Item, day: int, placed: list[Placed]) -> bool:
    if not _open(frame, day):
        return False
    if item.sport == Sport.RUN and day in frame.no_run:
        return False
    if (item.sport, day) in frame.out:
        return False
    if day in frame.short and item.role in LONG_ROLES:
        return False
    slot, here = frame.days[day], [p for p in placed if p.day == day]
    if len(here) >= max(_limit(slot), len(slot.fixed)):
        return False
    same = [p for p in here if p.item.sport == item.sport]
    if same and not (
        frame.double_run and item.role == Role.RUN_EASY and item.extra and len(same) == 1
    ):
        return False
    used = sum(_reserved(frame, p) if item.extra else floor_of(p) for p in here)
    if used + MIN_MINUTES[item.role] > slot.minutes:
        return False
    if not item.hard:
        return True
    if day in frame.calm or any(p.item.hard for p in here):
        return False
    hard = {p.day for p in placed if p.item.hard}
    near = {(day - 1) % 7, (day + 1) % 7}
    return not near & hard and len(hard) < MAX_HARD_DAYS


def _reserved(frame: Frame, placed: Placed) -> int:
    """Ce qu'une séance en plus doit laisser à celle déjà posée : la durée qu'elle vise."""
    if placed.fixed:
        return placed.fixed.minutes
    return max(floor_of(placed), dict(frame.needs).get(placed.item.role, 0))


def floor_of(placed: Placed) -> int:
    return placed.fixed.minutes if placed.fixed else MIN_MINUTES[placed.item.role]


def add_bonus_runs(frame: Frame, placed: list[Placed], wanted: int) -> list[Placed]:
    """
    Des footings à la place d'un sport absent : un par jour, jamais un jour qui a déjà une course à
    pied, les jours vides d'abord.
    """
    item = Item(Role.RUN_EASY, extra=True, bonus=True)
    frame = replace(frame, double_run=False, rest_day=_rest_of(frame, placed))
    for _ in range(wanted):
        days = _candidates(frame, item, placed)
        day = next((d for d in days if _fits(frame, item, d, placed)), None)
        if day is None:
            break
        placed = [*placed, Placed(item, day)]
    return placed
