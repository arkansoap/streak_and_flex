"""
Constructeur de plan : des réponses de l'assistant (`Brief`) à un plan complet.

Fonctions pures, sans base de données ni hasard : les mêmes réponses donnent le même plan, donc
l'aperçu montre exactement ce qui sera créé. Semaine après semaine :

1. la charge : phase de la course principale, dossards secondaires (`season.py`), reprise ;
2. les séances et leurs jours, de 3 à 15 selon le volume (`layout.py`) ;
3. les durées et le contenu, pris dans la banque, puis l'écrêtage de la charge.

Les contraintes sont revérifiées sur le résultat par `checks.py`, qui ne partage pas ce code.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from datetime import date, time, timedelta

from . import blocks as blocks_lib
from . import catalog, library
from .blocks import Block, Entry, References
from .layout import (
    DOUBLE_RUN_MINUTES,
    MAX_HARD_DAYS,
    MIN_MINUTES,
    MON,
    SAT,
    SUN,
    Day,
    FixedSlot,
    Frame,
    Item,
    Placed,
    arrange,
    floor_of,
    session_count,
    week_items,
)
from .library import floor5
from .models import LONG_TRIATHLONS, ROLE_SPORT, TRIATHLONS, Phase, Race, RaceKind, Role, Sport
from .season import Event, Season, monday_of

MIN_WEEKS, MAX_WEEKS = 4, 52
MAX_RAMP, RESUME_LIMIT, TAPER_LIMIT = 1.10, 0.9, 0.7
REPEAT_WEEKS = 3
GROWTH, MAX_GROWTH, LIGHT_FACTOR = 1.06, 1.6, 0.7
RESUME_FACTOR, RESUME_GROWTH = 0.85, 1.1
TAPER_FACTORS = {1: [], 2: [0.7], 3: [0.8, 0.6]}
TAPER_WEEKS = {
    RaceKind.RUN10: 1,
    RaceKind.HALF: 2,
    RaceKind.MARATHON: 3,
    RaceKind.LONG_ROAD: 3,
    RaceKind.TRAIL: 3,
    RaceKind.ULTRA: 3,
    RaceKind.TRI_XS: 1,
    RaceKind.TRI_S: 1,
    RaceKind.TRI_M: 2,
    RaceKind.TRI_HALF: 2,
    RaceKind.TRI_L: 3,
    RaceKind.TRI_XL: 3,
    RaceKind.TRI_XXL: 3,
}
LONG_RUN_CAP = {
    RaceKind.RUN10: 100,
    RaceKind.HALF: 120,
    RaceKind.MARATHON: 150,
    RaceKind.LONG_ROAD: 240,
    RaceKind.TRAIL: 240,
    RaceKind.ULTRA: 360,
    RaceKind.TRI_XS: 60,
    RaceKind.TRI_S: 75,
    RaceKind.TRI_M: 105,
    RaceKind.TRI_HALF: 120,
    RaceKind.TRI_L: 150,
    RaceKind.TRI_XL: 150,
    RaceKind.TRI_XXL: 150,
}
# Courses pour lesquelles la sortie longue s'allonge d'elle-même, sans attendre le volume.
LONG_KINDS = {
    RaceKind.MARATHON,
    RaceKind.LONG_ROAD,
    RaceKind.TRAIL,
    RaceKind.ULTRA,
    RaceKind.TRI_L,
    RaceKind.TRI_XL,
    RaceKind.TRI_XXL,
}
LONG_STEP = 10
LONG_SHARE = 0.58
BIKE_LONG_SHARE = {1: 1.0, 2: 0.65, 3: 0.5}
SHOCK_SHARE = 0.7
FIRST_WEEK_FLOOR = 150
FULL_WEEK_MINUTES = 270
FOCUS = {
    Phase.BASE: "Endurance et technique : monter le volume doucement",
    Phase.DEVELOP: "Développer la capacité aérobie : VMA et seuil",
    Phase.SPECIFIC: "Travailler à l'allure de la course",
    Phase.TAPER: "Affûtage : moins de volume, garder du rythme",
    Phase.RACE: "Arriver frais le jour J",
    Phase.RECOVER: "Récupérer, sans objectif",
}
BUILDING = (Phase.BASE, Phase.DEVELOP, Phase.SPECIFIC)
DAY_NAMES = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]


class BuilderError(Exception):
    """Plan impossible avec ces réponses ; le message dit quoi changer."""


@dataclass
class Brief:
    """Les réponses. `sides` : les autres dossards, y compris ceux d'avant le plan, dont la
    récupération peut déborder sur ses premières semaines."""

    start: date
    days: list[Day]
    rest_day: int
    minutes: dict[str, int]
    weeks: int = 8
    main: Event | None = None
    sides: list[Event] = field(default_factory=list)
    ref_10k: float | None = None
    goal: float | None = None
    race_km: float | None = None
    emphasis: str = ""
    strength: int = 0
    trail: bool = False
    swim_400: float | None = None
    ftp: int | None = None
    library: list[Entry] = field(default_factory=lambda: list(catalog.ENTRIES))

    @property
    def race_kind(self) -> str:
        return self.main.kind if self.main else ""

    @property
    def race_date(self) -> date | None:
        return self.main.date if self.main else None

    @property
    def refs(self) -> References:
        return References(
            self.ref_10k, self.swim_400, self.ftp, self.race_kind, self.goal, self.race_km
        )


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
    extra: bool = False
    sport: str = ""
    template_key: str = ""
    blocks: list[Block] = field(default_factory=list)
    # La séance de banque dont elle vient : l'écrêtage s'en sert pour la raccourcir.
    entry: Entry | None = field(default=None, repr=False)

    def __post_init__(self):
        self.sport = self.sport or ROLE_SPORT[self.role]

    def apply(self, entry: Entry, minutes: int, refs: References) -> None:
        """Prend la version de `entry` qui tient dans `minutes`."""
        self.entry = entry
        self.template_key = entry.key
        self.title = entry.title
        self.blocks = blocks_lib.fit(entry.blocks, entry.role, minutes, refs)
        self.duration = blocks_lib.total_minutes(self.blocks, entry.role, 0, refs)
        self.content = "\n".join(blocks_lib.lines(self.blocks, entry.role, refs))

    def shorten(self, entry: Entry, refs: References) -> bool:
        """Raccourcit d'au moins cinq minutes, si la séance a de quoi."""
        target = self.duration - 5
        if entry.bounds(refs)[0] > target:
            return False
        self.apply(entry, target, refs)
        return True


@dataclass
class DraftWeek:
    number: int
    monday: date
    phase: str
    light: bool
    focus: str
    sessions: list[DraftSession] = field(default_factory=list)
    suspended: bool = False
    shock: Event | None = None

    @property
    def exempt(self) -> bool:
        """Le 2/2/3 ne s'applique pas cette semaine."""
        return self.phase in (Phase.RACE, Phase.RECOVER) or self.suspended

    @property
    def training(self) -> list[DraftSession]:
        return [s for s in self.sessions if s.role not in (Role.RECOVERY, Role.RACE)]

    @property
    def minutes(self) -> int:
        return sum(s.duration for s in self.training)

    def day(self, offset: int) -> date:
        return self.monday + timedelta(days=offset)


@dataclass
class History:
    """Ce que le plan a déjà posé, pour varier : dernière semaine et nombre de fois par séance."""

    last: dict[str, int] = field(default_factory=dict)
    uses: Counter = field(default_factory=Counter)

    def note(self, key: str, week: int) -> None:
        if key:
            self.last[key] = week
            self.uses[key] += 1

    def recent(self, key: str, week: int) -> bool:
        return key in self.last and week - self.last[key] < REPEAT_WEEKS


def build(brief: Brief) -> list[DraftWeek]:
    """Le plan complet. Lève `BuilderError` si les réponses ne permettent aucun plan."""
    _validate(brief)
    return _Planner(brief).run()


class _Planner:
    """
    Construit les semaines dans l'ordre. Garde ce qu'une semaine lègue à la suivante : niveau de
    charge, sortie longue atteinte, plus grosse semaine faite, nombre de séances, dernier effort.
    """

    def __init__(self, brief: Brief):
        self.brief = brief
        self.refs = brief.refs
        main = [brief.main] if brief.main else []
        sides = [e for e in brief.sides if e.date != brief.race_date]
        self.season = Season([*main, *sides])
        self.shocks = self.season.shocks()
        self.history = History()
        self.level, self.catch, self.peak = 1.0, 1.0, 0
        self.started = False
        self.most: int | None = None
        self.long = max(MIN_MINUTES[Role.RUN_LONG], brief.minutes.get(Sport.RUN, 0) * 0.42)
        self.hard_sunday = False
        self.cache: dict[tuple, list[Placed]] = {}
        self.past: list[DraftSession] = []
        self.shock_long = 0.0
        self.taper_factor = 1.0

    def run(self) -> list[DraftWeek]:
        weeks = _skeleton(self.brief)
        taper_total = sum(w.phase == Phase.TAPER for w in weeks)
        self.taper = list(TAPER_FACTORS[min(taper_total + 1, 3)])
        after_shock = after_light = False
        for week in weeks:
            week.suspended = self.season.suspended(week.monday)
            self._set_light(week, after_shock, after_light)
            self._set_focus(week)
            factor = self._factor(week)
            if week.phase == Phase.RACE:
                week.sessions = self._race_week(week)
            elif week.phase != Phase.RECOVER:
                week.sessions = self._shock_week(week) or self._ordinary_week(week, factor)
                self._limit(week)
            week.sessions += self._races(week)
            self._finish(week)
            after_shock, after_light = week.shock is not None, week.light
        return weeks

    # --- Charge ---

    def _set_light(self, week: DraftWeek, after_shock: bool, after_light: bool) -> None:
        """Allégée après un week-end choc ; jamais deux de suite, ni si un dossard allège déjà."""
        if week.phase not in BUILDING:
            return
        light = after_shock or (week.light and not after_light)
        before = week.monday - timedelta(weeks=1)
        eased = any(
            e.weight != Race.Weight.LIGHT and 0 <= (e.date - before).days < 14
            for e in self.season.sides
        )
        if week.suspended or self.season.resuming(week.monday) or (eased and not after_shock):
            light = False
        if week.monday in self.shocks and not after_shock:
            light = False
        week.light = light

    def _set_focus(self, week: DraftWeek) -> None:
        """
        Ce que vise la semaine. Autour d'un gros dossard, l'objectif de la phase n'a plus cours :
        seul ce que le dossard impose est dit. La course principale se dit toujours.
        """
        plain = "Semaine allégée : assimiler le travail" if week.light else FOCUS[week.phase]
        story = self.season.story(week.monday, preparing=week.phase in BUILDING)
        special = week.phase in (Phase.RACE, Phase.RECOVER)
        alone = week.suspended and not special
        week.focus = (story if alone and story else ". ".join(filter(None, [story, plain])))[:200]

    def _factor(self, week: DraftWeek) -> float:
        """Charge de la semaine, rapportée au volume de départ."""
        if week.phase == Phase.TAPER:
            self.taper_factor = self.taper.pop(0) if self.taper else 0.6
            return self.level * self.taper_factor
        if week.phase not in BUILDING:
            return self.level * 0.3
        if self.season.resuming(week.monday):
            self.catch = RESUME_FACTOR
        elif self.catch < 1 and not week.suspended and not week.light:
            self.catch = min(1.0, self.catch * RESUME_GROWTH)
        elif self.started and not week.light and not self.season.disturbed(week.monday):
            self.level = min(self.level * GROWTH, MAX_GROWTH)
        self.started = True
        return self.level * self.catch * (LIGHT_FACTOR if week.light else 1)

    def _minutes(self, factor: float) -> dict[str, float]:
        return {
            sport: self.brief.minutes.get(sport, 0)
            * factor
            * (1.1 if self.brief.emphasis == sport else 1)
            for sport in (Sport.RUN, Sport.BIKE, Sport.SWIM)
        }

    # --- Semaine ordinaire ---

    def _frame(self, week: DraftWeek) -> Frame:
        days = [week.day(i) for i in range(7)]
        calm = {i for i, d in enumerate(days) if self.season.calm(d)}
        if self.hard_sunday:
            calm.add(MON)
        if any(e.date == week.day(7) for e in self.season.events):
            calm.add(SUN)
        return Frame(
            days=self.brief.days,
            rest_day=self.brief.rest_day,
            races=frozenset(i for i, d in enumerate(days) if self.season.races_on(d)),
            closed=frozenset(i for i, d in enumerate(days) if self.season.rest(d)),
            calm=frozenset(calm),
            no_run=frozenset(i for i, d in enumerate(days) if self.season.no_run(d)),
            short=frozenset(i for i, d in enumerate(days) if self.season.eve(d)),
        )

    def _share(self, week: DraftWeek, frame: Frame) -> float:
        """Part de la semaine que les dossards laissent, pesée par le temps de chaque jour."""
        open_days = [
            i
            for i, d in enumerate(self.brief.days)
            if i != frame.rest_day and i not in frame.races and d.minutes
        ]
        total = sum(self.brief.days[i].minutes for i in open_days)
        kept = sum(self.brief.days[i].minutes * self.season.rate(week.day(i)) for i in open_days)
        return kept / total if total else 0.0

    def _target(self, week: DraftWeek) -> Event | None:
        """Le dossard secondaire préparé cette semaine. Un moyen ne compte qu'une fois sur deux."""
        event = self.season.toward(week.monday)
        if event is None or week.phase not in BUILDING:
            return None
        gap = (monday_of(event.date) - week.monday).days // 7
        return event if event.heavy or gap % 2 == 0 else None

    def _ordinary_week(self, week: DraftWeek, factor: float) -> list[DraftSession]:
        frame, minutes = self._frame(week), self._minutes(factor)
        share = self._share(week, frame)
        volume = sum(minutes.values()) * share
        if volume < 60 and share < 0.5:
            return self._fill(week, frame, arrange([], 0, frame), minutes, None)
        count = session_count(volume)
        if self.most is not None:
            count = min(count, self.most + 2)
        self.most = max(self.most or 0, count)
        frame.double_run = volume >= DOUBLE_RUN_MINUTES
        easy_only = len(frame.calm | frame.closed) >= 5 or len(frame.closed) >= 3
        # Une semaine allégée ou d'affûtage raccourcit les séances sans renoncer au 2/2/3.
        ordinary = sum(self._minutes(self.level * self.catch).values())
        if ordinary >= FULL_WEEK_MINUTES and not (easy_only or week.suspended):
            count = max(count, 7)
        target = self._target(week)
        kind = self.brief.race_kind or (target.kind if target else "")
        emphasis = "" if week.suspended or easy_only else self.brief.emphasis
        scaled = {sport: value * share for sport, value in minutes.items()}
        long_run = 0 if easy_only else self._long_run(week, minutes[Sport.RUN], target)
        easy = self._easy_minutes(scaled, long_run * share, easy_only)
        items = week_items(count, scaled, easy, kind, easy_only, emphasis, frame.double_run)
        items = self._without_races(items, week)
        frame.needs = (
            (Role.RUN_LONG, _half_hour(long_run)),
            (Role.BIKE_LONG, _half_hour(minutes[Sport.BIKE] * 0.6)),
            (Role.RUN_QUALITY, int(_quality_minutes(minutes[Sport.RUN], long_run) // 5 * 5)),
        )
        strength = 0 if easy_only or week.suspended else self.brief.strength
        if week.phase == Phase.TAPER:
            strength = min(1, strength)
        placed = self._arrange(items, strength, frame)
        if not easy_only and not week.light and self._wants_bike_quality(week, target):
            sharper = self._arrange(_sharpened(items), strength, frame)
            if _hard_count(sharper) > _hard_count(placed) and len(sharper) == len(placed):
                placed = sharper
        return self._fill(week, frame, placed, minutes, target, long_run)

    def _easy_minutes(self, minutes: dict, long_run: float, easy_only: bool) -> dict[str, float]:
        """Ce qui reste à chaque sport, sortie longue et qualité déduites."""
        run, bike, swim = (minutes[s] for s in (Sport.RUN, Sport.BIKE, Sport.SWIM))
        if not easy_only:
            run -= max(long_run, MIN_MINUTES[Role.RUN_LONG]) + _quality_minutes(run, long_run)
            bike -= max(bike * 0.5, MIN_MINUTES[Role.BIKE_LONG])
        return {Sport.RUN: run, Sport.BIKE: bike, Sport.SWIM: swim}

    def _arrange(self, items: list[Item], strength: int, frame: Frame) -> list[Placed]:
        key = (tuple(items), strength, frame.key())
        if key not in self.cache:
            self.cache[key] = arrange(items, strength, frame)
        return self.cache[key]

    def _without_races(self, items: list[Item], week: DraftWeek) -> list[Item]:
        """Une course remplace la sortie longue ; un triathlon, le vélo long et une natation."""
        left = list(items)
        for event in self._sides_of(week):
            roles = [Role.RUN_LONG]
            if event.tri:
                roles += [Role.BIKE_LONG, Role.SWIM]
            for role in roles:
                match = next((i for i in left if i.role == role), None)
                if match:
                    left.remove(match)
        return left

    def _wants_bike_quality(self, week: DraftWeek, target: Event | None) -> bool:
        if week.phase not in (Phase.DEVELOP, Phase.SPECIFIC) or week.suspended:
            return False
        tri = self.brief.race_kind in TRIATHLONS or (target and target.heavy and target.tri)
        return bool(tri) or self.brief.emphasis == Sport.BIKE

    # --- Durées ---

    def _long_run(self, week: DraftWeek, run: float, target: Event | None) -> float:
        """
        Durée visée de la sortie longue. Pour un marathon et plus, elle gagne dix minutes par
        semaine de charge jusqu'à son plafond, sans dépasser 58 % de la course à pied.
        """
        kinds = [self.brief.race_kind]
        if target and target.heavy and not target.tri:
            kinds.append(target.kind)
        cap = max(LONG_RUN_CAP.get(k, 120) for k in kinds)
        plain = run * 0.42
        if not any(k in LONG_KINDS for k in kinds):
            return min(plain, cap)
        if week.phase == Phase.TAPER:
            return min(self.long * self.taper_factor**2, run * LONG_SHARE)
        loading = not week.light
        if loading and not self.season.disturbed(week.monday):
            reached = min(max(self.long + LONG_STEP, plain), cap, run * LONG_SHARE)
            self.long = max(self.long, reached)
            return min(self.long, cap, run * LONG_SHARE)
        return min(max(plain, self.long * 0.7), cap, run * LONG_SHARE)

    def _targets(
        self, week: DraftWeek, placed: list[Placed], minutes: dict, long_run: float
    ) -> dict[int, int]:
        """Durée visée de chaque séance, d'après le volume de son sport et la part du jour."""
        run, bike, swim = (minutes[s] for s in (Sport.RUN, Sport.BIKE, Sport.SWIM))
        counts = Counter(p.item.role for p in placed)
        long_run = long_run if counts[Role.RUN_LONG] else 0
        quality = _quality_minutes(run, long_run)
        left = run - long_run - (quality if counts[Role.RUN_QUALITY] else 0)
        small = counts[Role.BIKE_EASY] + counts[Role.BIKE_QUALITY]
        share = BIKE_LONG_SHARE.get(small + 1, 0.45) if counts[Role.BIKE_LONG] else 0
        wanted = {
            Role.RUN_LONG: long_run,
            Role.RUN_QUALITY: quality,
            Role.RUN_EASY: min(left / max(1, counts[Role.RUN_EASY]), 100),
            Role.BIKE_LONG: bike * share,
            Role.BIKE_QUALITY: min(bike * (1 - share) / max(1, small), 120),
            Role.BIKE_EASY: min(bike * (1 - share) / max(1, small), 180),
            Role.SWIM: min(swim / max(1, counts[Role.SWIM]), 90),
            Role.STRENGTH: 30,
        }
        result = {}
        for index, p in enumerate(placed):
            rate = self.season.rate(week.day(p.day))
            if p.fixed:
                result[index] = max(20, floor5(p.fixed.minutes * rate))
            else:
                result[index] = max(MIN_MINUTES[p.item.role], floor5(wanted[p.item.role] * rate))
        return result

    def _fill(
        self,
        week: DraftWeek,
        frame: Frame,
        placed: list[Placed],
        minutes: dict,
        target: Event | None,
        long_run: float = 0,
    ) -> list[DraftSession]:
        """
        Donne à chaque séance placée sa durée et son contenu. Jour par jour, dans l'ordre de
        placement : chaque séance peut prendre ce qui reste de la journée, moins le minimum de
        celles qui suivent. La journée tient donc toujours dans ses disponibilités.
        """
        targets = self._targets(week, placed, minutes, long_run)
        sessions: list[DraftSession] = []
        hard_days = {p.day for p in placed if p.item.hard} | set(frame.races)
        themes: set[tuple[str, str]] = set()
        for offset in range(7):
            here = [i for i, p in enumerate(placed) if p.day == offset]
            left = self.brief.days[offset].minutes
            for rank, i in enumerate(here):
                p = placed[i]
                if p.fixed:
                    session = self._fixed_session(week, p, targets[i])
                else:
                    after = sum(floor_of(placed[j]) for j in here[rank + 1 :])
                    room = min(left - after, self.season.eve(week.day(offset)) or left - after)
                    ok = p.item.hard or _can_be_hard(offset, hard_days, frame.calm, week)
                    session = self._session(week, p, targets[i], room, ok, themes, target)
                    if session.hard:
                        hard_days.add(offset)
                left -= session.duration
                sessions.append(session)
        return sessions

    def _session(self, week, placed, minutes, cap, hard_ok, themes, target) -> DraftSession:
        role = placed.item.role
        entry = self._choose(week, role, floor5(min(minutes, cap)), cap, hard_ok, themes, target)
        session = DraftSession(week.day(placed.day), role, entry.title, extra=placed.item.extra)
        session.apply(entry, floor5(min(minutes, cap)), self.refs)
        session.hard = placed.item.hard or entry.is_hard
        themes.add((role, blocks_lib.focus(entry.blocks, role)))
        self.history.note(entry.key, week.number)
        return session

    def _fixed_session(self, week: DraftWeek, placed: Placed, minutes: int) -> DraftSession:
        slot = placed.fixed
        assert slot is not None
        content = "Créneau fixe."
        if slot.hard and not placed.item.hard:
            content += " À prendre souple : une course est toute proche."
        if minutes < slot.minutes:
            content += " À écourter : une course est toute proche."
        return DraftSession(
            week.day(placed.day),
            placed.item.role,
            slot.label or f"{Sport(slot.sport).label} (créneau fixe)",
            content,
            minutes,
            placed.item.hard,
            slot.time,
            fixed=True,
        )

    # --- Choix dans la banque ---

    def _choose(self, week, role, minutes, cap, hard_ok, themes, target) -> Entry:
        """
        La séance de banque du jour : parmi celles qui tiennent dans le créneau, d'abord une qu'on
        n'a pas faite récemment, propre au dossard préparé, sur un autre thème que le reste de la
        semaine, assez longue, et la moins utilisée (un favori compte à moitié).
        """
        refs, kind = self.refs, self.brief.race_kind
        limit = min(cap, max(minutes * 1.25, MIN_MINUTES[role] + 10))
        if role in (Role.RUN_QUALITY, Role.BIKE_QUALITY):
            limit = min(cap, max(minutes * 1.25, 55))
            if week.light:
                limit = min(limit, 55)
        oriented = target is not None and _is_oriented(role, target)
        tries = [(week.phase, kind), (Phase.BASE, kind), (Phase.DEVELOP, kind)]
        if oriented:
            tries = [(Phase.SPECIFIC, target.kind), *tries]
        # Une semaine sur deux seulement : l'autre garde les sorties propres à la course visée.
        trail = self.brief.trail and role == Role.RUN_LONG and week.number % 2 == 1
        trail = trail and not oriented and not week.light and week.phase in BUILDING
        if trail:
            tries = [(Phase.DEVELOP, RaceKind.TRAIL), *tries]
        # Si rien ne tient dans la phase (semaine allégée, petit créneau), on regarde les autres.
        options = []
        for group in (tries[: 2 if oriented or trail else 1], tries):
            for rank, entry in enumerate(self.brief.library):
                if entry.role != role or not any(entry.usable(p, k) for p, k in group):
                    continue
                low, high = entry.bounds(refs)
                if low > limit or high < MIN_MINUTES[role]:
                    continue
                if entry.is_hard and not hard_ok and role != Role.RUN_LONG:
                    continue
                options.append((entry, high, rank))
            if options:
                break
        if week.light and role in (Role.RUN_LONG, Role.BIKE_LONG):
            calm = [o for o in options if blocks_lib.intensity(o[0].blocks, role) == "easy"]
            options = calm or options
        if not options:
            return catalog.FALLBACKS[role]

        def order(option):
            entry, high, rank = option
            return (
                self.history.recent(entry.key, week.number),
                oriented and target.kind not in entry.races,
                trail and RaceKind.TRAIL not in entry.races,
                (role, blocks_lib.focus(entry.blocks, role)) in themes,
                high < minutes * 0.6,
                self.history.uses[entry.key] / (2 if entry.favorite else 1),
                not entry.favorite,
                rank,
            )

        return min(options, key=order)[0]

    # --- Semaines particulières ---

    def _shock_week(self, week: DraftWeek) -> list[DraftSession] | None:
        """
        Deux jours longs de suite, le second facile, dans la limite d'heures du dossard, du temps
        libre, et d'une charge qui ne dépasse toujours pas +10 %. Le reste de la semaine est souple.
        """
        event = self.shocks.get(week.monday)
        days = self.brief.days
        if event is None or week.phase not in BUILDING or not self.peak or week.light:
            return None
        frame = self._frame(week)
        pair = {SAT, SUN}
        if pair & ({frame.rest_day} | frame.races | frame.closed | frame.calm | frame.no_run):
            return None
        if any(days[d].fixed or days[d].limit == 0 for d in pair):
            return None
        limit = self.peak * MAX_RAMP
        total = min(event.weekend or 0, days[SAT].minutes + days[SUN].minutes, limit * SHOCK_SHARE)
        # Ni plus de 1,5 fois la plus longue sortie faite, ni plus de 1,25 fois le choc d'avant.
        role = Role.BIKE_LONG if event.tri else Role.RUN_LONG
        plain = [
            s.duration
            for s in self.past
            if s.role == role and not s.template_key.startswith("choc-")
        ]
        reach = max(max(plain, default=0) * 1.5, self.shock_long * 1.25)
        first = floor5(min(total * 0.55, days[SAT].minutes, reach))
        total = min(total, first / 0.55)
        second = floor5(min(total - first, days[SUN].minutes))
        if first < 75 or second < 60:
            return None
        sport = "tri" if event.tri else "run"
        sessions = []
        for day, minutes, rank in ((SAT, first, 1), (SUN, second, 2)):
            entry = self._shock_entry(f"choc-{sport}-{rank}", role)
            session = DraftSession(week.day(day), role, entry.title)
            session.apply(entry, minutes, self.refs)
            session.hard = rank == 1
            sessions.append(session)
        week.shock, week.light, self.shock_long = event, False, first
        week.focus = f"Week-end choc pour {event.label} : deux jours longs, le reste souple"[:200]
        frame.closed = frame.closed | pair
        frame.calm = frozenset(range(7))
        room = max(0.0, limit - first - second)
        ordinary = self._minutes(1.0)
        rest = {s: room * ordinary[s] / max(1.0, sum(ordinary.values())) for s in ordinary}
        items = week_items(min(session_count(room), 7), rest, rest, event.kind, True, "", False)
        placed = self._arrange(items, 0, frame)
        return sessions + self._fill(week, frame, placed, rest, None)

    def _shock_entry(self, key: str, role: str) -> Entry:
        found = next((e for e in self.brief.library if e.key == key and e.usage != "off"), None)
        return found if found and found.role == role else catalog.FALLBACKS[role]

    def _race_week(self, week: DraftWeek) -> list[DraftSession]:
        """
        Semaine de la course principale : trois rappels courts et rien d'autre. Ni natation ni
        renfo imposés avant une course à pied (bilan du 10 km d'octobre 2024).
        """
        assert self.brief.race_date is not None
        triathlon = self.brief.race_kind in TRIATHLONS
        sessions = []
        for before, entry in catalog.RACE_WEEK_TRI if triathlon else catalog.RACE_WEEK_RUN:
            day = self.brief.race_date - timedelta(days=before)
            blocked = self.season.rest(day) or self.season.races_on(day)
            if day < week.monday or blocked:
                continue
            if ROLE_SPORT[entry.role] == Sport.RUN and self.season.no_run(day):
                continue
            session = DraftSession(day, entry.role, entry.title)
            session.apply(entry, entry.bounds(self.refs)[0], self.refs)
            sessions.append(session)
        return sessions

    def _sides_of(self, week: DraftWeek) -> list[Event]:
        return [e for e in self.season.sides if 0 <= (e.date - week.monday).days < 7]

    def _races(self, week: DraftWeek) -> list[DraftSession]:
        found = []
        for event in self.season.events:
            if not 0 <= (event.date - week.monday).days < 7:
                continue
            if event.main:
                content = "Course principale."
            elif event.weight == Race.Weight.LIGHT:
                content = "Course secondaire : elle remplace la sortie longue."
            else:
                content = "Course secondaire : le plan allège avant et récupère après."
            found.append(
                DraftSession(
                    event.date,
                    Role.RACE,
                    (event.name or RaceKind(event.kind).label)[:120],
                    content,
                    hard=True,
                    race_kind=event.kind,
                )
            )
        return found

    # --- Écrêtage ---

    def _limit(self, week: DraftWeek) -> None:
        """
        Écrête la charge : jamais plus de 10 % au-dessus de la plus grosse semaine déjà faite, 90 %
        de celle-ci à la reprise, 70 % sur les sept jours qui précèdent un gros dossard.
        """
        if not self.peak:
            current = sum(self.brief.minutes.values()) * MAX_RAMP + 30 * self.brief.strength
            self._reduce(week, lambda s: True, max(current, FIRST_WEEK_FLOOR))
        else:
            most = RESUME_LIMIT if self.season.resuming(week.monday) else MAX_RAMP
            self._reduce(week, lambda s: True, self.peak * most)
            for event in self.season.sides:
                if event.heavy:

                    def close(session, race=event):
                        return 0 < (race.date - session.date).days <= 7

                    done = sum(s.duration for s in self.past if close(s))
                    self._reduce(week, close, self.peak * TAPER_LIMIT - done)
        if week.minutes < DOUBLE_RUN_MINUTES:
            _drop_double_runs(week)

    def _reduce(self, week: DraftWeek, counted, limit: float) -> None:
        def total():
            return sum(s.duration for s in week.training if counted(s))

        while total() > limit:
            chosen = [s for s in week.training if counted(s)]
            if _shorten_one(chosen, self.refs):
                continue
            if not chosen:
                return
            # Renfo, puis séances en plus, puis les plus courtes ; un créneau fixe en dernier.
            droppable = sorted(
                chosen,
                key=lambda s: (s.fixed, s.role != Role.STRENGTH, s.hard, not s.extra, s.duration),
            )
            week.sessions.remove(droppable[0])

    def _finish(self, week: DraftWeek) -> None:
        raced = any(s.role == Role.RACE for s in week.sessions)
        ordinary = week.phase not in (Phase.RACE, Phase.RECOVER)
        if ordinary and not raced and not self.season.disturbed(week.monday):
            self.peak = max(self.peak, week.minutes)
        self.past += week.training
        taken = {s.date for s in week.sessions}
        for offset in range(7):
            if week.day(offset) not in taken:
                week.sessions.append(recovery_session(week.day(offset)))
        week.sessions.sort(key=lambda s: (s.date, s.time or time(23, 59)))
        self.hard_sunday = any(s.hard and s.date.weekday() == SUN for s in week.sessions)


# --- Réponses -------------------------------------------------------------------------


def _validate(brief: Brief) -> None:
    if brief.start.weekday() != MON:
        raise BuilderError("Un plan commence un lundi.")
    if brief.main:
        count = (monday_of(brief.main.date) - brief.start).days // 7 + 1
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
    elif not MIN_WEEKS <= brief.weeks <= MAX_WEEKS:
        raise BuilderError(f"Un plan dure de {MIN_WEEKS} à {MAX_WEEKS} semaines.")
    if not any(brief.minutes.values()):
        raise BuilderError("Indique ton volume actuel, même approximatif.")
    if brief.days[brief.rest_day].fixed:
        raise BuilderError(
            f"Le {DAY_NAMES[brief.rest_day]} est ton jour de récupération "
            "et il porte un créneau fixe : déplace l'un des deux."
        )
    smallest = min(MIN_MINUTES.values())
    if not any(
        d.minutes >= smallest and d.limit != 0
        for i, d in enumerate(brief.days)
        if i != brief.rest_day
    ):
        raise BuilderError("Aucun jour ne laisse de temps pour s'entraîner : ouvres-en un.")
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


def _skeleton(brief: Brief) -> list[DraftWeek]:
    """Les semaines et leur phase, en remontant depuis la course principale."""
    if brief.main:
        total = (monday_of(brief.main.date) - brief.start).days // 7 + 1
        taper = min(TAPER_WEEKS[brief.main.kind] - 1, max(0, total - 3))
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
        following = phases[index + 1] if index + 1 < len(phases) else None
        # Pas d'allégée juste avant l'affûtage ou la course : la charge y baisse déjà.
        light = phase in BUILDING and index % 4 == 3 and following not in (Phase.TAPER, Phase.RACE)
        monday = brief.start + timedelta(weeks=index)
        weeks.append(DraftWeek(index + 1, monday, phase, light, FOCUS[phase]))
    return weeks


# --- Aides ----------------------------------------------------------------------------


def _sharpened(items: list[Item]) -> list[Item]:
    """Les mêmes séances, le petit vélo devenu une séance de qualité."""
    found = next((n for n, i in enumerate(items) if i.role == Role.BIKE_EASY and not i.extra), None)
    if found is None:
        return items
    return [*items[:found], Item(Role.BIKE_QUALITY, hard=True), *items[found + 1 :]]


def _hard_count(placed: list[Placed]) -> int:
    return sum(p.item.hard for p in placed)


def _can_be_hard(day: int, hard_days: set[int], calm: frozenset[int], week: DraftWeek) -> bool:
    """
    Une séance posée sur un créneau facile peut-elle être dure (une séance de la banque qui
    l'est) ? Seulement un jour que rien de dur ne touche, et dans une semaine ordinaire.
    """
    near = {(day - 1) % 7, day, (day + 1) % 7}
    return (
        not week.light
        and not week.suspended
        and day not in calm
        and not near & hard_days
        and len(hard_days) < MAX_HARD_DAYS
    )


def _is_oriented(role: str, target: Event) -> bool:
    """Quelles séances se tournent vers le dossard secondaire préparé."""
    if role == (Role.BIKE_LONG if target.tri else Role.RUN_LONG):
        return True
    if not target.heavy:
        return False
    if target.tri:
        long = target.kind in LONG_TRIATHLONS
        return role in (Role.BIKE_QUALITY, Role.SWIM) or (long and role == Role.RUN_LONG)
    return role in (Role.RUN_QUALITY, Role.RUN_EASY)


def _quality_minutes(run: float, long_run: float) -> float:
    """55 min au moins dès que le volume le permet : sinon rien de spécifique n'y tient."""
    least = 55 if run >= 160 else 40
    return min(max(least, run * 0.3), 95, max(least, run - long_run - 30))


def _half_hour(minutes: float) -> int:
    return int(minutes // 30 * 30)


def recovery_session(day: date) -> DraftSession:
    return DraftSession(
        day,
        Role.RECOVERY,
        library.RECOVERY_TITLE,
        library.RECOVERY_CONTENT,
        library.RECOVERY_MINUTES,
        auto=True,
    )


SOFT_ROLES = {Role.RUN_EASY, Role.BIKE_EASY, Role.SWIM}
LONG_ROLES = {Role.RUN_LONG, Role.BIKE_LONG}


def _shorten_one(sessions: list[DraftSession], refs: References) -> bool:
    """
    Raccourcit une séance : les plus longues des faciles, puis les longues, puis les autres, et
    en dernier remplace par une séance de base celle qui ne peut pas raccourcir. Les créneaux
    fixes ne bougent pas.
    """
    movable = [s for s in sorted(sessions, key=lambda s: -s.duration) if s.entry and not s.fixed]
    soft = [s for s in movable if s.role in SOFT_ROLES]
    long = [s for s in movable if s.role in LONG_ROLES]
    firm = [s for s in movable if s.role not in SOFT_ROLES | LONG_ROLES]
    ordered = [*soft, *long, *firm]
    long_enough = [s for s in ordered if s.duration - 5 >= MIN_MINUTES[s.role]]
    tries = [(s, s.entry) for s in long_enough]
    tries += [(s, catalog.FALLBACKS[s.role]) for s in [*long_enough, *ordered]]
    return any(s.shorten(entry, refs) for s, entry in tries)


def _drop_double_runs(week: DraftWeek) -> None:
    """Deux courses à pied le même jour seulement dans les grosses semaines."""
    seen: set[date] = set()
    for session in [s for s in week.training if s.sport == Sport.RUN and not s.extra]:
        seen.add(session.date)
    for session in [s for s in week.training if s.sport == Sport.RUN and s.extra]:
        if session.date in seen:
            week.sessions.remove(session)
        seen.add(session.date)


__all__ = ["Brief", "BuilderError", "Day", "Event", "FixedSlot", "build", "recovery_session"]
