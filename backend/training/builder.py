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
from dataclasses import asdict, dataclass, field
from datetime import date, time, timedelta
from math import ceil, inf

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
    add_bonus_runs,
    arrange,
    floor_of,
    session_count,
    slot_hard,
    slot_role,
    week_items,
)
from .library import floor5
from .models import LONG_TRIATHLONS, ROLE_SPORT, TRIATHLONS, Phase, Race, RaceKind, Role, Sport
from .season import Event, Season, monday_of

MIN_WEEKS, MAX_WEEKS = 4, 52
# Une charge faite il y a plus longtemps ne sert plus de référence.
MEMORY_WEEKS = 12
MAINTENANCE_WEEKS = 4
RECOVER_WEEKS = {
    Race.Weight.LIGHT: 0,
    Race.Weight.MEDIUM: 1,
    Race.Weight.BIG: 3,
    Race.Weight.HUGE: 5,
}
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
    RaceKind.SWIMRUN: 2,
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
    RaceKind.SWIMRUN: 180,
}
# Courses pour lesquelles la sortie longue s'allonge d'elle-même, sans attendre le volume.
LONG_KINDS = {
    RaceKind.SWIMRUN,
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
# Footing qui remplace un sport absent : durée habituelle, et maximum.
BONUS_IDEAL, BONUS_MAX = 45, 60
BONUS_SHARE = 0.75
FIRST_WEEK_FLOOR = 150
RUN_SHARE = 0.6
# Préparation de swimrun : la course à pied garde la moitié du temps, le vélo une sortie souple,
# et le reste du vélo passe à la natation.
SWIMRUN_RUN_SHARE = 0.5
SWIMRUN_BIKE = 45
# Temps qu'il faut au moins à 2 vélos et 2 natations.
OTHER_FLOORS = {Sport.BIKE: 90, Sport.SWIM: 60}
FOCUS = {
    Phase.BASE: "Endurance et technique : monter le volume doucement",
    Phase.DEVELOP: "Développer la capacité aérobie : VMA et seuil",
    Phase.SPECIFIC: "Travailler à l'allure de la course",
    Phase.TAPER: "Affûtage : moins de volume, garder du rythme",
    Phase.RACE: "Arriver frais le jour J",
    Phase.RECOVER: "Récupérer, sans objectif",
}
BUILDING = (Phase.BASE, Phase.DEVELOP, Phase.SPECIFIC)
NOT_TRAINING = (Role.RECOVERY, Role.RACE)
NOT_LOAD = (*NOT_TRAINING, Role.STRENGTH)
# En dernier recours, une séance raccourcit jusqu'aux trois quarts de son minimum, jamais moins.
FLOOR_MINUTES = {
    role: max(20, ceil(minutes * 0.75 / 5) * 5) for role, minutes in MIN_MINUTES.items()
}
# Allure course en phase spécifique : minutes visées à la première et à la dernière semaine, et
# les intensités qui y comptent. Pour un marathon, l'allure prédite compte avec l'allure visée.
PACE_DOSE: dict[str, tuple[int, int, tuple[str, ...]]] = {
    RaceKind.RUN10: (10, 25, ("race", "10k")),
    RaceKind.HALF: (15, 40, ("race", "half")),
    RaceKind.MARATHON: (20, 60, ("race", "marathon")),
    RaceKind.LONG_ROAD: (20, 60, ("race", "marathon")),
}
DAY_NAMES = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]


@dataclass(frozen=True)
class Pace:
    """L'allure course que la semaine demande : quelle séance la porte, combien de minutes."""

    role: str
    minutes: float
    zones: tuple[str, ...]


class BuilderError(Exception):
    """Plan impossible avec ces réponses ; le message dit quoi changer."""


@dataclass
class Special:
    """
    Une semaine à part. `out` : par sport, les jours (0 = lundi) où il est impossible. `minutes` :
    le temps de chaque jour, s'il change. `kept` : les séances qui ne bougent pas (faites,
    retouchées). `first_day` : les jours d'avant sont déjà vécus. `caps` : durée de la sortie longue
    et de la qualité prévues, que la semaine à part n'allonge pas.
    """

    out: dict[str, frozenset[int]] = field(default_factory=dict)
    minutes: tuple[int, ...] | None = None
    kept: list[DraftSession] = field(default_factory=list)
    first_day: int = 0
    caps: dict[str, int] = field(default_factory=dict)


@dataclass
class Brief:
    """
    Les réponses. `main` : la course principale ; `later` : les suivantes, dans un plan continu.
    `sides` : les autres dossards, y compris ceux d'avant le plan, dont la récupération peut
    déborder sur ses premières semaines. `horizon` : nombre de semaines d'un plan continu ; vide,
    le plan s'arrête après sa course principale (ou au bout de `weeks`).
    """

    start: date
    days: list[Day]
    rest_day: int
    minutes: dict[str, int]
    weeks: int = 8
    horizon: int | None = None
    main: Event | None = None
    later: list[Event] = field(default_factory=list)
    sides: list[Event] = field(default_factory=list)
    ref_10k: float | None = None
    emphasis: str = ""
    strength: int = 0
    runs: int = 5
    trail: bool = False
    swim_400: float | None = None
    ftp: int | None = None
    specials: dict[date, Special] = field(default_factory=dict)
    library: list[Entry] = field(default_factory=lambda: list(catalog.ENTRIES))

    @property
    def mains(self) -> list[Event]:
        first = [self.main] if self.main else []
        return sorted([*first, *self.later], key=lambda e: e.date)

    @property
    def events(self) -> list[Event]:
        taken = {e.date for e in self.mains}
        sides = [e for e in self.sides if e.date not in taken]
        return sorted([*self.mains, *sides], key=lambda e: e.date)

    @property
    def race_kind(self) -> str:
        return self.main.kind if self.main else ""

    @property
    def race_date(self) -> date | None:
        return self.main.date if self.main else None

    def refs_for(self, goal: Event | None) -> References:
        kind, time_goal, km = (goal.kind, goal.goal, goal.km) if goal else ("", None, None)
        return References(self.ref_10k, self.swim_400, self.ftp, kind, time_goal, km)

    @property
    def refs(self) -> References:
        return self.refs_for(self.main)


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
    bonus: bool = False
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
    goal: Event | None = None
    taper: float = 1.0
    special: Special | None = None
    # Ce que le constructeur lègue à la semaine suivante, pour reprendre le plan plus tard.
    state: dict = field(default_factory=dict)

    @property
    def exempt(self) -> bool:
        """L'objectif de séances par sport ne s'applique pas cette semaine."""
        return self.phase in (Phase.RACE, Phase.RECOVER) or self.suspended

    @property
    def training(self) -> list[DraftSession]:
        return [s for s in self.sessions if s.role not in (Role.RECOVERY, Role.RACE)]

    @property
    def minutes(self) -> int:
        return sum(s.duration for s in self.training)

    @property
    def load(self) -> int:
        """La charge : natation, vélo et course à pied. Le renfo n'y compte pas."""
        rows = [*self.training, *self.kept]
        return sum(s.duration for s in rows if s.role not in NOT_LOAD)

    @property
    def kept(self) -> list[DraftSession]:
        """Séances d'une semaine à part qui étaient là avant et ne bougent pas."""
        return self.special.kept if self.special else []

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


@dataclass
class PastWeek:
    """
    Une semaine déjà posée, telle que le plan la connaît. `minutes` : la charge (sans le renfo)
    faite si elle est jugée (`judged`), sinon prévue.
    """

    number: int
    monday: date
    phase: str
    light: bool
    sessions: list[DraftSession]
    minutes: int
    planned: int
    judged: bool = False
    state: dict = field(default_factory=dict)


@dataclass
class _State:
    """L'état du constructeur entre deux semaines."""

    level: float = 1.0
    catch: float = 1.0
    started: bool = False
    most: int | None = None
    long: float = 0.0
    shock_long: float = 0.0
    shock: bool = False


def build(brief: Brief) -> list[DraftWeek]:
    """Le plan complet. Lève `BuilderError` si les réponses ne permettent aucun plan."""
    check_answers(brief)
    return _Planner(brief).run()


def extend(
    brief: Brief, past: list[PastWeek], first: date, today: date, follow: bool = True
) -> list[DraftWeek]:
    """
    La suite d'un plan continu, du lundi `first` jusqu'à son horizon. Construire en une fois ou en
    plusieurs donne le même plan, tant que tout est fait comme prévu. `follow` faux : ce qui a été
    fait ces dernières semaines n'abaisse pas la charge.
    """
    check_answers(brief)
    planner = _Planner(brief)
    planner.restore([w for w in past if w.monday < first], first, today, follow)
    return planner.run(first)


class _Planner:
    """
    Construit les semaines dans l'ordre. Garde ce qu'une semaine lègue à la suivante : niveau de
    charge, sortie longue atteinte, plus grosse semaine faite, nombre de séances, dernier effort.
    """

    def __init__(self, brief: Brief):
        self.brief = brief
        self.season = Season(brief.events)
        self.shocks = self.season.shocks()
        self.history = History()
        self.state = _State(long=self._first_long())
        self.loads: list[tuple[date, int]] = []
        # Une semaine à part depuis la dernière référence : la progression a sauté une marche.
        self.skipped = False
        self.hard_sunday = False
        self.after_light = False
        self.cache: dict[tuple, list[Placed]] = {}
        # Séances choisies cette semaine : l'historique ne les connaît qu'à la fin de la semaine.
        self.week_keys: set[str] = set()
        self.days = brief.days
        self.missing: set[str] = set()
        self.past: list[DraftSession] = []
        self.taper_factor = 1.0
        self.goal: Event | None = None
        self.refs = brief.refs
        self.pace: Pace | None = None
        self.specific = _specific_ranks(brief)

    def _first_long(self) -> float:
        return max(MIN_MINUTES[Role.RUN_LONG], self.brief.minutes.get(Sport.RUN, 0) * 0.42)

    @property
    def kind(self) -> str:
        return self.goal.kind if self.goal else ""

    def peak(self, week: DraftWeek) -> int:
        """La plus grosse semaine ordinaire des douze dernières."""
        since = week.monday - timedelta(weeks=MEMORY_WEEKS)
        return max((m for monday, m in self.loads if monday >= since), default=0)

    def _is_reference(self, monday: date) -> bool:
        """Une semaine qui reflète la charge ordinaire : ni dossard autour, ni semaine à part."""
        return monday not in self.brief.specials and not self.season.disturbed(monday)

    def restore(self, past: list[PastWeek], first: date, today: date, follow: bool = True) -> None:
        """
        Reprend après les semaines déjà posées. Si elles viennent d'être vécues, la charge repart de
        ce qui a été fait : moins que prévu, elle redescend ; jamais plus haut que prévu.
        """
        for week in sorted(past, key=lambda w: w.monday):
            special = week.phase in (Phase.RACE, Phase.RECOVER)
            raced = any(s.role == Role.RACE for s in week.sessions)
            if not special and not raced and self._is_reference(week.monday):
                self.loads.append((week.monday, week.minutes))
                self.skipped = False
            if not special:
                self.skipped = self.skipped or week.monday in self.brief.specials
            for s in week.sessions:
                self.history.note(s.template_key, week.number)
            self.past += [s for s in week.sessions if s.role not in (Role.RECOVERY, Role.RACE)]
            self.hard_sunday = any(s.hard and s.date.weekday() == SUN for s in week.sessions)
            self.after_light = week.light
        last = max(past, key=lambda w: w.monday, default=None)
        if last is None:
            return
        self.state = _State(**last.state) if last.state else self._guess(past)
        if follow and first <= monday_of(today) + timedelta(weeks=1):
            self._follow_what_was_done(past, today)

    def _guess(self, past: list[PastWeek]) -> _State:
        """L'état d'un plan construit avant que les semaines ne le gardent."""
        recent = sorted(past, key=lambda w: w.monday)[-4:]
        base = sum(self.brief.minutes.values())
        planned = max(sum(s.duration for s in w.sessions if s.role not in NOT_LOAD) for w in recent)
        long = [s.duration for w in recent for s in w.sessions if s.role == Role.RUN_LONG]
        return _State(
            level=min(MAX_GROWTH, max(0.6, planned / base)) if base else 1.0,
            started=True,
            most=max(len([s for s in w.sessions if s.role not in NOT_TRAINING]) for w in recent),
            long=max([self._first_long(), *long]),
        )

    def _follow_what_was_done(self, past: list[PastWeek], today: date) -> None:
        """
        Redescend le niveau si les quatre dernières semaines n'ont pas porté la charge qu'il
        suppose. La meilleure compte : une semaine ratée parmi des semaines faites ne change rien,
        et un niveau déjà redescendu ne redescend pas une seconde fois.
        """
        this_monday = monday_of(today)
        recent = [
            w
            for w in past
            if this_monday - timedelta(weeks=4) <= w.monday < this_monday
            and w.phase in BUILDING
            and not w.light
            and self._is_reference(w.monday)
        ]
        base = sum(self.brief.minutes.values())
        if not base or not any(w.judged for w in recent):
            return
        done = max(w.minutes for w in recent)
        level = max(0.5, done / base * GROWTH)
        if level < self.state.level * 0.87:
            self.state.long = max(
                self._first_long() * 0.8, self.state.long * level / self.state.level
            )
            self.state.level = level

    def run(self, first: date | None = None) -> list[DraftWeek]:
        weeks = [w for w in skeleton(self.brief) if first is None or w.monday >= first]
        for week in weeks:
            self.goal, self.refs = week.goal, self.brief.refs_for(week.goal)
            self.taper_factor = week.taper
            self.week_keys = set()
            self.days = self.brief.days
            self.pace = None
            week.special = self.brief.specials.get(week.monday)
            week.suspended = self.season.suspended(week.monday)
            self._set_light(week, self.state.shock, self.after_light)
            self._set_focus(week)
            factor = self._factor(week)
            if week.special:
                self._special_days(week.special)
                self._special_focus(week)
            if week.phase == Phase.RACE:
                week.sessions = self._race_week(week)
            elif week.special and (week.phase != Phase.RECOVER or self.brief.horizon):
                week.sessions = self._special_week(week, factor)
                self._limit(week)
            elif week.phase != Phase.RECOVER or self.brief.horizon:
                week.sessions = self._shock_week(week) or self._ordinary_week(week, factor)
                self._limit(week)
            week.sessions += self._races(week)
            self._finish(week)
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
            return self.state.level * self.taper_factor
        if week.phase not in BUILDING:
            return self.state.level
        if self.season.resuming(week.monday):
            self.state.catch = RESUME_FACTOR
        elif self.state.catch < 1 and not week.suspended and not week.light:
            self.state.catch = min(1.0, self.state.catch * RESUME_GROWTH)
        elif self.state.started and not week.light and not self.season.disturbed(week.monday):
            self.state.level = min(self.state.level * GROWTH, MAX_GROWTH)
        self.state.started = True
        return self.state.level * self.state.catch * (LIGHT_FACTOR if week.light else 1)

    def _minutes(self, factor: float) -> dict[str, float]:
        return {
            sport: self.brief.minutes.get(sport, 0)
            * factor
            * (1.1 if self.brief.emphasis == sport else 1)
            for sport in (Sport.RUN, Sport.BIKE, Sport.SWIM)
        }

    def _runs(self, week: DraftWeek) -> int:
        """Courses à pied voulues : le nombre choisi les semaines de base, moins quand on allège."""
        if week.phase == Phase.TAPER:
            return max(3, self.brief.runs - (1 if self.taper_factor >= 0.7 else 2))
        return max(3, self.brief.runs - 1) if week.light else self.brief.runs

    def _balance(self, minutes: dict[str, float], runs: int) -> dict[str, float]:
        """
        La course à pied est le sport le plus simple à caser : elle prend au moins 60 % du
        temps (hors triathlon) et de quoi remplir ses séances, sur ce que le vélo et la natation
        ont au-delà de leur minimum. Le total de la semaine ne change pas.
        """
        least = 85 + MIN_MINUTES[Role.RUN_EASY] * max(0, runs - 2)
        share = 0 if self.kind in TRIATHLONS else RUN_SHARE
        if self.kind == RaceKind.SWIMRUN:
            share = SWIMRUN_RUN_SHARE
        wanted = max(least, sum(minutes.values()) * share) - minutes[Sport.RUN]
        spare = {s: max(0.0, minutes[s] - low) for s, low in OTHER_FLOORS.items()}
        taken = min(max(0.0, wanted), sum(spare.values()))
        if not taken:
            return minutes
        part = taken / sum(spare.values())
        return {
            Sport.RUN: minutes[Sport.RUN] + taken,
            **{s: minutes[s] - spare[s] * part for s in OTHER_FLOORS},
        }

    def _swimrun_minutes(self, minutes: dict[str, float]) -> dict[str, float]:
        """Vers un swimrun, le vélo garde une sortie souple ; son reste va à la natation."""
        bike = min(minutes[Sport.BIKE], SWIMRUN_BIKE)
        swim = minutes[Sport.SWIM] + minutes[Sport.BIKE] - bike
        return {**minutes, Sport.BIKE: bike, Sport.SWIM: swim}

    def _toward_swimrun(self, week: DraftWeek) -> bool:
        target = self._target(week)
        heavy_side = target is not None and target.heavy and target.kind == RaceKind.SWIMRUN
        building = week.phase in BUILDING or week.phase == Phase.TAPER
        return building and (self.kind == RaceKind.SWIMRUN or heavy_side)

    # --- Semaine ordinaire ---

    def _frame(self, week: DraftWeek) -> Frame:
        days = [week.day(i) for i in range(7)]
        calm = {i for i, d in enumerate(days) if self.season.calm(d)}
        if self.hard_sunday:
            calm.add(MON)
        if any(e.date == week.day(7) for e in self.season.events):
            calm.add(SUN)
        return Frame(
            days=self.days,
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
        runs = self._runs(week)
        frame, minutes = self._frame(week), self._balance(self._minutes(factor), runs)
        if self._toward_swimrun(week):
            minutes = self._swimrun_minutes(minutes)
        share = self._share(week, frame)
        volume = sum(minutes.values()) * share
        if volume < 60 and share < 0.5:
            return self._fill(week, frame, arrange([], 0, frame), minutes, None)
        count = session_count(volume)
        if self.state.most is not None:
            count = min(count, self.state.most + 2)
        self.state.most = max(self.state.most or 0, count)
        frame.double_run = volume >= DOUBLE_RUN_MINUTES
        easy_only = len(frame.calm | frame.closed) >= 5 or len(frame.closed) >= 3
        # Une semaine allégée ou d'affûtage raccourcit les séances sans renoncer à l'équilibre.
        ordinary = sum(self._minutes(self.state.level * self.state.catch).values())
        full = sum(OTHER_FLOORS.values()) + 85 + MIN_MINUTES[Role.RUN_EASY] * (runs - 2)
        if not (easy_only or week.suspended) and ordinary >= full:
            count = max(count, 4 + runs)
        target = self._target(week)
        kind = self.kind or (target.kind if target else "")
        emphasis = "" if week.suspended or easy_only else self.brief.emphasis
        scaled = {sport: value * share for sport, value in minutes.items()}
        long_run = 0 if easy_only else self._long_run(week, minutes[Sport.RUN], target)
        easy = self._easy_minutes(scaled, long_run * share, easy_only)
        eased = week.light or week.phase == Phase.TAPER
        if eased and emphasis == Sport.RUN:
            emphasis = ""
        items = week_items(
            count, scaled, easy, kind, easy_only, emphasis, frame.double_run, runs, eased
        )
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
        self.pace = self._pace(week, target, {p.item.role for p in placed if not p.fixed})
        return self._fill(week, frame, placed, minutes, target, long_run)

    def _pace(self, week: DraftWeek, target: Event | None, roles: set[str]) -> Pace | None:
        """
        En phase spécifique d'une course sur route, une séance au moins travaille l'allure course,
        de plus en plus longtemps. Pour un marathon, la sortie longue la porte, sauf quand elle part
        en trail (dossard secondaire, case trail) : la qualité la prend alors. Pour un 10 km ou un
        semi, c'est la qualité. Pas en semaine allégée.
        """
        dose = PACE_DOSE.get(self.kind)
        rank = self.specific.get(week.monday)
        if dose is None or rank is None or week.light:
            return None
        low, high, zones = dose
        index, count = rank
        minutes = low + (high - low) * index / max(1, count - 1)
        trail_long = (target is not None and _is_oriented(Role.RUN_LONG, target)) or (
            self.brief.trail and week.number % 2 == 1
        )
        order = [Role.RUN_QUALITY]
        if self.kind in (RaceKind.MARATHON, RaceKind.LONG_ROAD) and not trail_long:
            order.insert(0, Role.RUN_LONG)
        role = next((r for r in order if r in roles), None)
        return Pace(role, minutes, zones) if role else None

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
        """
        Une course remplace la sortie longue ; un triathlon, le vélo long et une natation ; un
        swimrun, une natation.
        """
        left = list(items)
        for event in self._sides_of(week):
            roles = [Role.RUN_LONG]
            if event.tri:
                roles += [Role.BIKE_LONG, Role.SWIM]
            elif event.kind == RaceKind.SWIMRUN:
                roles += [Role.SWIM]
            for role in roles:
                match = next((i for i in left if i.role == role), None)
                if match:
                    left.remove(match)
        return left

    def _wants_bike_quality(self, week: DraftWeek, target: Event | None) -> bool:
        if week.phase not in (Phase.DEVELOP, Phase.SPECIFIC) or week.suspended:
            return False
        tri = self.kind in TRIATHLONS or (target and target.heavy and target.tri)
        return bool(tri) or self.brief.emphasis == Sport.BIKE

    # --- Durées ---

    def _long_run(self, week: DraftWeek, run: float, target: Event | None) -> float:
        """
        Durée visée de la sortie longue. Pour un marathon et plus, elle gagne dix minutes par
        semaine de charge jusqu'à son plafond, sans dépasser 58 % de la course à pied.
        """
        kinds = [self.kind]
        if target and target.heavy and not target.tri:
            kinds.append(target.kind)
        cap = max(LONG_RUN_CAP.get(k, 120) for k in kinds)
        plain = run * 0.42
        if not any(k in LONG_KINDS for k in kinds):
            return min(plain, cap)
        if week.phase == Phase.TAPER:
            return min(self.state.long * self.taper_factor**2, run * LONG_SHARE)
        loading = not week.light
        if loading and not self.season.disturbed(week.monday):
            reached = min(max(self.state.long + LONG_STEP, plain), cap, run * LONG_SHARE)
            self.state.long = max(self.state.long, reached)
            return min(self.state.long, cap, run * LONG_SHARE)
        return min(max(plain, self.state.long * 0.7), cap, run * LONG_SHARE)

    def _targets(
        self, week: DraftWeek, placed: list[Placed], minutes: dict, long_run: float
    ) -> dict[int, int]:
        """
        Durée visée de chaque séance, d'après le volume de son sport et la part du jour. Un créneau
        fixe prend son temps sur celui de son sport : les autres séances se partagent le reste,
        sans descendre sous leur minimum.
        """
        held = Counter()
        for p in placed:
            if p.fixed and not p.kept:
                held[p.fixed.sport] += p.fixed.minutes
        run, bike, swim = (
            max(0.0, minutes[s] - held[s]) for s in (Sport.RUN, Sport.BIKE, Sport.SWIM)
        )
        counts = Counter(p.item.role for p in placed if not p.fixed)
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
                minutes_ = min(wanted[p.item.role] * rate, self._cap(week, p.item.role))
                result[index] = max(MIN_MINUTES[p.item.role], floor5(minutes_))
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
            left = self.days[offset].minutes
            for rank, i in enumerate(here):
                p = placed[i]
                if p.kept:
                    left -= p.fixed.minutes if p.fixed else 0
                    continue
                if p.fixed:
                    session = self._fixed_session(week, p, targets[i])
                else:
                    after = sum(floor_of(placed[j]) for j in here[rank + 1 :])
                    room = min(left - after, self.season.eve(week.day(offset)) or left - after)
                    room = min(room, self._cap(week, p.item.role))
                    ok = p.item.hard or _can_be_hard(offset, hard_days, frame.calm, week)
                    session = self._session(week, p, targets[i], room, ok, themes, target)
                    if session.hard:
                        hard_days.add(offset)
                left -= session.duration
                sessions.append(session)
        return sessions

    def _session(self, week, placed, minutes, cap, hard_ok, themes, target) -> DraftSession:
        role = placed.item.role
        # Un enchaînement demande ses deux sports.
        out = week.special.out if week.special else {}
        self.missing = {sport for sport, days in out.items() if placed.day in days}
        entry = self._choose(week, role, floor5(min(minutes, cap)), cap, hard_ok, themes, target)
        session = DraftSession(
            week.day(placed.day),
            role,
            entry.title,
            extra=placed.item.extra,
            bonus=placed.item.bonus,
        )
        session.apply(entry, floor5(min(minutes, cap)), self.refs)
        session.hard = placed.item.hard or entry.is_hard
        themes.add((role, blocks_lib.focus(entry.blocks, role)))
        self.week_keys.add(entry.key)
        return session

    def _fixed_session(self, week: DraftWeek, placed: Placed, minutes: int) -> DraftSession:
        slot = placed.fixed
        assert slot is not None
        if slot.content == "bank" and slot.sport != Sport.STRENGTH:
            return self._fixed_from_bank(week, placed, minutes)
        content = "Créneau fixe. Le club décide du contenu."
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

    def _fixed_from_bank(self, week: DraftWeek, placed: Placed, minutes: int) -> DraftSession:
        """Le créneau rempli par une séance de la banque de son type, à sa durée."""
        slot = placed.fixed
        role = placed.item.role
        entry = self._choose(week, role, minutes, minutes, placed.item.hard, set(), None)
        title = f"{slot.label} : {entry.title}" if slot.label else entry.title
        session = DraftSession(week.day(placed.day), role, title[:120], time=slot.time, fixed=True)
        session.apply(entry, minutes, self.refs)
        session.title = title[:120]
        session.hard = placed.item.hard
        if slot_hard(slot) and not placed.item.hard:
            session.content = "À prendre souple : une course est toute proche.\n" + session.content
        self.week_keys.add(entry.key)
        return session

    # --- Choix dans la banque ---

    def _choose(self, week, role, minutes, cap, hard_ok, themes, target) -> Entry:
        """
        La séance de banque du jour : parmi celles qui tiennent dans le créneau, d'abord une qu'on
        n'a pas faite récemment, propre au dossard préparé, sur un autre thème que le reste de la
        semaine, assez longue, et la moins utilisée (un favori compte à moitié).
        """
        refs, kind = self.refs, self.kind
        limit = min(cap, max(minutes * 1.25, MIN_MINUTES[role] + 10))
        if role in (Role.RUN_QUALITY, Role.BIKE_QUALITY):
            limit = min(cap, max(minutes * 1.25, 55))
            if week.light:
                limit = min(limit, 55)
        pace = self.pace if self.pace and self.pace.role == role else None
        # La séance qui porte l'allure course reste tournée vers la course principale.
        oriented = pace is None and target is not None and _is_oriented(role, target)
        tries = [(week.phase, kind), (Phase.BASE, kind), (Phase.DEVELOP, kind)]
        if oriented:
            tries = [(Phase.SPECIFIC, target.kind), *tries]
        # Une semaine sur deux seulement : l'autre garde les sorties propres à la course visée.
        trail = self.brief.trail and role == Role.RUN_LONG and week.number % 2 == 1
        trail = trail and not oriented and not week.light and week.phase in BUILDING and not pace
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
                if self.missing & {b.sport for b in entry.blocks}:
                    continue
                options.append((entry, high, rank))
            if options:
                break
        if week.light and role in (Role.RUN_LONG, Role.BIKE_LONG):
            calm = [o for o in options if blocks_lib.intensity(o[0].blocks, role) == "easy"]
            options = calm or options
        if not options:
            return catalog.FALLBACKS[role]
        at_pace = {}
        if pace:
            for entry, _, _ in options:
                fitted = blocks_lib.fit(entry.blocks, role, minutes, refs)
                at_pace[entry.key] = blocks_lib.zone_minutes(fitted, role, pace.zones, refs)

        def order(option):
            entry, high, rank = option
            dose = at_pace.get(entry.key, 0)
            return (
                bool(pace) and dose < pace.minutes * 0.75,
                entry.key in self.week_keys or self.history.recent(entry.key, week.number),
                bool(pace) and dose > pace.minutes * 1.5,
                oriented and target.kind not in entry.races,
                trail and RaceKind.TRAIL not in entry.races,
                (role, blocks_lib.focus(entry.blocks, role)) in themes,
                high < minutes * 0.6,
                self.history.uses[entry.key] / (2 if entry.favorite else 1),
                not entry.favorite,
                rank,
            )

        return min(options, key=order)[0]

    # --- Semaine à part ---

    def _cap(self, week: DraftWeek, role: str) -> float:
        """Ce qui s'ajoute à la course à pied est facile : ni la longue ni la qualité ne grandit."""
        return week.special.caps.get(role, inf) if week.special else inf

    def _special_days(self, special: Special) -> None:
        if special.minutes is None:
            return
        self.days = [
            Day(minutes, day.limit if minutes else 0, day.fixed)
            for day, minutes in zip(self.brief.days, special.minutes, strict=True)
        ]

    def _special_focus(self, week: DraftWeek) -> None:
        names = {Sport.BIKE: "vélo", Sport.SWIM: "natation", Sport.RUN: "course à pied"}
        names[Sport.STRENGTH] = "renfo"
        out = [
            name + (" certains jours" if len(week.special.out[sport]) < 7 else "")
            for sport, name in names.items()
            if week.special.out.get(sport)
        ]
        text = "Semaine à part" + (f", sans {' ni '.join(out)}" if out else "")
        week.focus = f"{text}. {week.focus}"[:200]

    def _is_out(self, special: Special, role: str, day: int) -> bool:
        late = day < special.first_day or not self.days[day].minutes
        return late or day in special.out.get(ROLE_SPORT[role], frozenset())

    def _special_frame(self, week: DraftWeek, special: Special) -> Frame:
        frame = self._frame(week)
        frame.out = frozenset((s, d) for s, days in special.out.items() for d in days)
        frame.lived = frozenset(range(special.first_day))
        frame.hard_first = special.minutes is not None
        frame.kept = tuple(
            Placed(
                Item(s.role, s.hard),
                s.date.weekday(),
                FixedSlot(s.sport, s.title, s.duration),
                kept=True,
            )
            for s in special.kept
        )
        return frame

    def _special_week(self, week: DraftWeek, factor: float) -> list[DraftSession]:
        """
        La semaine sans ce qui est impossible. À la place du vélo ou de la natation, la course à
        pied gagne des footings (les trois quarts du temps libéré), un par jour, une heure au plus,
        hors de la règle des +10 % mais jamais durs ; l'autre sport prend le quart restant. À la
        place de la course à pied, qualité et sortie longue passent à vélo. Rien ne se rattrape.
        """
        special, runs = week.special, self._runs(week)
        frame = self._special_frame(week, special)
        minutes = self._balance(self._minutes(factor), runs)
        share = self._share(week, frame)
        target = self._target(week)
        calm = frozenset(i for i in range(7) if self.season.calm(week.day(i)))
        easy_only = len(calm | frame.closed) >= 5 or len(frame.closed) >= 3
        long_run = 0 if easy_only else self._long_run(week, minutes[Sport.RUN], target)
        open_days = [
            d
            for d in range(special.first_day, 7)
            if d != frame.rest_day and self.days[d].minutes and d not in frame.closed | frame.races
        ]
        gone = {s for s, days in special.out.items() if all(d in days for d in open_days)}
        scaled = {sport: value * share for sport, value in minutes.items()}
        easy = self._easy_minutes(scaled, long_run * share, easy_only)
        count = max(session_count(sum(scaled.values())), 4 + runs)
        kind = self.kind or (target.kind if target else "")
        eased = week.light or week.phase == Phase.TAPER
        items = week_items(count, scaled, easy, kind, easy_only, "", False, runs, eased)
        items = self._without_races(items, week)
        items, minutes, pool = self._substitute(items, dict(minutes), long_run, gone, share, week)
        frame.needs = (
            (Role.RUN_LONG, _half_hour(long_run)),
            (Role.BIKE_LONG, _half_hour(minutes[Sport.BIKE] * 0.6)),
            (Role.RUN_QUALITY, int(_quality_minutes(minutes[Sport.RUN], long_run) // 5 * 5)),
        )
        strength = 0 if easy_only or week.suspended else self.brief.strength
        if Sport.SWIM in gone or len(gone) > 1:
            strength += 0 if easy_only or week.suspended else 1
        placed = self._arrange(items, strength, frame)
        if pool:
            placed = add_bonus_runs(frame, placed, ceil(pool / BONUS_IDEAL))
        sessions = self._fill(week, frame, placed, minutes, target, long_run)
        return self._spread(week, sessions, pool, frame)

    def _substitute(self, items, minutes, long_run, gone, share, week):
        """
        Les séances possibles, le temps de chaque sport et le temps à rendre en footings.
        """
        left = [i for i in items if i.sport not in gone]
        held = Counter()
        for s in week.special.kept:
            held[s.sport] += s.duration
        pool = 0.0
        if Sport.RUN in gone:
            hard_minutes = long_run + _quality_minutes(minutes[Sport.RUN], long_run)
            if Sport.BIKE not in gone:
                roles = [i.role for i in items]
                if Role.RUN_LONG in roles and Role.BIKE_LONG not in roles:
                    left.insert(0, Item(Role.BIKE_LONG))
                if Role.RUN_QUALITY in roles and Role.BIKE_QUALITY not in roles:
                    left = _sharpened(left) if _sharpened(left) != left else left
                minutes[Sport.BIKE] += max(0, hard_minutes - held[Sport.RUN]) * 1.5
                minutes[Sport.SWIM] += max(0, minutes[Sport.RUN] - hard_minutes) * 0.5
            else:
                minutes[Sport.SWIM] += minutes[Sport.RUN] * 0.5
        for sport, other in ((Sport.BIKE, Sport.SWIM), (Sport.SWIM, Sport.BIKE)):
            if sport not in gone:
                continue
            freed = max(0.0, minutes[sport] * share - held[sport])
            if Sport.RUN not in gone:
                pool += freed * BONUS_SHARE
            if other not in gone:
                minutes[other] += freed * (0.25 if Sport.RUN not in gone else 0.5)
        for sport in gone & set(minutes):
            minutes[sport] = 0.0
        if len(gone & {Sport.RUN, Sport.BIKE, Sport.SWIM}) >= 2 and Sport.RUN in gone:
            # Il ne reste qu'un sport sans course à pied : une ou deux séances de plus.
            role = Role.SWIM if Sport.BIKE in gone else Role.BIKE_EASY
            if role == Role.SWIM and Sport.SWIM in gone:
                return left, minutes, 0.0
            left += [Item(role, extra=True)] * 2
        # Autour d'un gros dossard ou à l'affûtage, rien ne remplace : on allège pour de bon.
        calmer = week.suspended or week.phase in (Phase.TAPER, Phase.RECOVER)
        return left, minutes, 0.0 if calmer else pool

    def _spread(self, week, sessions, pool, frame) -> list[DraftSession]:
        """Répartit le temps à rendre : sur les footings ajoutés, puis sur ceux déjà prévus."""
        bonus = [s for s in sessions if s.bonus]
        plain = [s for s in sessions if s.role == Role.RUN_EASY and not s.bonus and not s.fixed]
        for group in (bonus, plain):
            for index, session in enumerate(group):
                if pool <= 0:
                    return sessions
                each = pool / (len(group) - index)
                base = 0 if session.bonus else session.duration
                wanted = floor5(min(BONUS_MAX, max(MIN_MINUTES[Role.RUN_EASY], base + each)))
                room = self._room_left(session, sessions, frame)
                wanted = min(wanted, session.duration + room)
                if session.bonus or wanted > session.duration:
                    assert session.entry is not None
                    session.apply(session.entry, wanted, self.refs)
                pool -= session.duration - base
        return sessions

    def _room_left(self, session, sessions, frame) -> int:
        """Temps libre du jour d'une séance, la veille d'une course comprise."""
        day = session.date.weekday()
        kept = sum(p.fixed.minutes for p in frame.kept if p.fixed and p.day == day)
        used = sum(s.duration for s in sessions if s.date == session.date)
        room = self.days[day].minutes - kept - used
        eve = self.season.eve(session.date)
        return max(0, min(room, eve - session.duration) if eve else room)

    # --- Semaines particulières ---

    def _shock_week(self, week: DraftWeek) -> list[DraftSession] | None:
        """
        Deux jours longs de suite, le second facile, dans la limite d'heures du dossard, du temps
        libre, et d'une charge qui ne dépasse toujours pas +10 %. Le reste de la semaine est souple.
        """
        event = self.shocks.get(week.monday)
        days = self.brief.days
        if event is None or week.phase not in BUILDING or not self.peak(week) or week.light:
            return None
        frame = self._frame(week)
        pair = {SAT, SUN}
        if pair & ({frame.rest_day} | frame.races | frame.closed | frame.calm | frame.no_run):
            return None
        if any(days[d].fixed or days[d].limit == 0 for d in pair):
            return None
        limit = self.peak(week) * MAX_RAMP
        total = min(event.weekend or 0, days[SAT].minutes + days[SUN].minutes, limit * SHOCK_SHARE)
        # Ni plus de 1,5 fois la plus longue sortie faite, ni plus de 1,25 fois le choc d'avant.
        role = Role.BIKE_LONG if event.tri else Role.RUN_LONG
        # Une sortie longue en créneau fixe dans la semaine : pas de place pour deux de plus.
        longs = (Role.RUN_LONG, Role.BIKE_LONG)
        if any(slot_role(slot) in longs for day in days for slot in day.fixed):
            return None
        plain = [
            s.duration
            for s in self.past
            if s.role == role and not s.template_key.startswith("choc-")
        ]
        reach = max(max(plain, default=0) * 1.5, self.state.shock_long * 1.25)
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
        week.shock, week.light, self.state.shock_long = event, False, first
        week.focus = f"Week-end choc pour {event.label} : deux jours longs, le reste souple"[:200]
        frame.closed = frame.closed | pair
        frame.calm = frozenset(range(7))
        room = max(0.0, limit - first - second)
        ordinary = self._minutes(1.0)
        if self._toward_swimrun(week):
            ordinary = self._swimrun_minutes(ordinary)
        rest = {s: room * ordinary[s] / max(1.0, sum(ordinary.values())) for s in ordinary}
        kind = self.kind if self.kind == RaceKind.SWIMRUN else event.kind
        items = week_items(min(session_count(room), 7), rest, rest, kind, True, "", False)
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
        assert self.goal is not None
        triathlon = self.kind in TRIATHLONS
        sessions = []
        for before, entry in catalog.RACE_WEEK_TRI if triathlon else catalog.RACE_WEEK_RUN:
            day = self.goal.date - timedelta(days=before)
            blocked = self.season.rest(day) or self.season.races_on(day)
            if week.special and self._is_out(week.special, entry.role, day.weekday()):
                continue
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
        peak = self.peak(week)
        ever = max((m for _, m in self.loads), default=0)
        most = MAX_RAMP**2 if self.skipped else MAX_RAMP
        if self.season.resuming(week.monday):
            most = RESUME_LIMIT
        if peak:
            limit = peak * most
        else:
            # Première semaine, ou retour de longue coupure : le volume actuel sert de référence, et
            # ce qui a été fait avant reste un plafond.
            limit = max(sum(self.brief.minutes.values()) * MAX_RAMP, FIRST_WEEK_FLOOR)
            limit = min(limit, ever * most) if ever else limit
        # Les footings qui remplacent un sport absent ne comptent pas : ils sont faciles et courts.
        held = sum(s.duration for s in week.kept if s.role not in NOT_LOAD)
        self._reduce(week, lambda s: s.role != Role.STRENGTH and not s.bonus, limit - held)
        for event in self.season.sides:
            if event.heavy and (peak or ever):

                def close(session, race=event):
                    near = 0 < (race.date - session.date).days <= 7
                    return near and session.role != Role.STRENGTH

                done = sum(s.duration for s in [*self.past, *week.kept] if close(s))
                self._reduce(week, close, (peak or ever) * TAPER_LIMIT - done)
        if week.load < DOUBLE_RUN_MINUTES:
            _drop_double_runs(week)

    def _reduce(self, week: DraftWeek, counted, limit: float) -> None:
        def total():
            return sum(s.duration for s in week.training if counted(s))

        while total() > limit:
            chosen = [s for s in week.training if counted(s)]
            if not chosen:
                return
            # D'abord les séances faciles, jusqu'à leur minimum.
            if _shorten_one([s for s in chosen if s.role in SOFT_ROLES], self.refs):
                continue
            # Une séance facile de moins plutôt qu'une longue ou une qualité raccourcie.
            per_sport = Counter(s.sport for s in chosen)
            # Les courses à pied voulues restent : seul un footing en plus de celles-ci peut partir.
            runs = sum(1 for s in week.training if s.sport == Sport.RUN)
            spare = [
                s
                for s in chosen
                if not s.fixed
                and not s.hard
                and s.role in SOFT_ROLES
                and per_sport[s.sport] > 1
                and (s.sport != Sport.RUN or runs > self._runs(week))
            ]
            if spare:
                key = lambda s: (not s.extra, s.sport == Sport.RUN, s.duration)  # noqa: E731
                week.sessions.remove(min(spare, key=key))
                continue
            if _shorten_one(chosen, self.refs):
                continue
            if _shorten_one(chosen, self.refs, floor=True):
                continue
            # Les séances en plus, puis le vélo et la natation (hors triathlon), en gardant la
            # seule séance d'un sport, puis les plus courtes ; un créneau fixe en dernier.
            run_first = self.kind not in TRIATHLONS
            per_sport = Counter(s.sport for s in chosen)
            droppable = sorted(
                chosen,
                key=lambda s: (
                    s.fixed,
                    s.hard,
                    not s.extra,
                    run_first and s.sport == Sport.RUN,
                    per_sport[s.sport] == 1,
                    s.duration,
                ),
            )
            week.sessions.remove(droppable[0])

    def _finish(self, week: DraftWeek) -> None:
        raced = any(s.role == Role.RACE for s in week.sessions)
        if week.special:
            lived = week.day(week.special.first_day)
            week.sessions = [s for s in week.sessions if s.date >= lived]
        ordinary = week.phase not in (Phase.RACE, Phase.RECOVER)
        if ordinary and not raced and self._is_reference(week.monday):
            self.loads.append((week.monday, week.load))
            self.skipped = False
        if ordinary:
            self.skipped = self.skipped or week.special is not None
        self.past += [*week.training, *week.kept]
        for session in [*week.sessions, *week.kept]:
            self.history.note(session.template_key, week.number)
        taken = {s.date for s in [*week.sessions, *week.kept]}
        for offset in range(week.special.first_day if week.special else 0, 7):
            if week.day(offset) not in taken:
                week.sessions.append(recovery_session(week.day(offset)))
        week.sessions.sort(key=lambda s: (s.date, s.time or time(23, 59)))
        self.hard_sunday = any(
            s.hard and s.date.weekday() == SUN for s in [*week.sessions, *week.kept]
        )
        self.after_light = week.light
        self.state.shock = week.shock is not None
        week.state = asdict(self.state)


# --- Réponses -------------------------------------------------------------------------


def check_answers(brief: Brief) -> None:
    """Lève `BuilderError` si ces réponses ne permettent aucun plan."""
    if brief.start.weekday() != MON:
        raise BuilderError("Un plan commence un lundi.")
    if brief.horizon is not None:
        pass
    elif brief.main:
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
        if sum(slot_hard(f) for f in day.fixed) > 1:
            raise BuilderError(f"Le {DAY_NAMES[index]} porte deux créneaux fixes durs.")
    for index in range(7):
        following = (index + 1) % 7
        if any(slot_hard(f) for f in brief.days[index].fixed) and any(
            slot_hard(f) for f in brief.days[following].fixed
        ):
            raise BuilderError(
                f"Créneaux fixes durs {DAY_NAMES[index]} et {DAY_NAMES[following]} : "
                "jamais deux jours durs de suite."
            )


def skeleton(brief: Brief) -> list[DraftWeek]:
    """
    Les semaines et leur phase. Chaque course principale ouvre un bloc, découpé en remontant depuis
    elle ; un plan continu enchaîne les blocs, puis des cycles d'entretien sans objectif.
    """
    weeks: list[DraftWeek] = []

    def add(phases: list[str], goal: Event | None) -> None:
        tapers = sum(p == Phase.TAPER for p in phases)
        steps = list(TAPER_FACTORS[min(tapers + 1, 3)])
        for index, phase in enumerate(phases):
            following = phases[index + 1] if index + 1 < len(phases) else None
            # Pas d'allégée juste avant l'affûtage ou la course : la charge y baisse déjà.
            light = phase in BUILDING and index % 4 == 3
            light = light and following not in (Phase.TAPER, Phase.RACE)
            monday = brief.start + timedelta(weeks=len(weeks))
            week = DraftWeek(len(weeks) + 1, monday, phase, light, FOCUS[phase], goal=goal)
            if phase == Phase.TAPER:
                week.taper = steps.pop(0) if steps else 0.6
            weeks.append(week)

    if brief.horizon is None:
        if brief.main:
            add([*_block(brief.main, brief.start), Phase.RECOVER], brief.main)
        else:
            half = (brief.weeks + 1) // 2
            add([Phase.BASE] * half + [Phase.DEVELOP] * (brief.weeks - half), None)
        return weeks

    for goal in brief.mains:
        cursor = brief.start + timedelta(weeks=len(weeks))
        if monday_of(goal.date) >= cursor and len(weeks) < brief.horizon:
            add(_block(goal, cursor) + [Phase.RECOVER] * RECOVER_WEEKS[goal.weight], goal)
    while len(weeks) < brief.horizon:
        add([Phase.BASE] * MAINTENANCE_WEEKS + [Phase.DEVELOP] * MAINTENANCE_WEEKS, None)
    return weeks[: brief.horizon]


def _specific_ranks(brief: Brief) -> dict[date, tuple[int, int]]:
    """Pour chaque semaine spécifique : son rang dans le bloc de sa course, et leur nombre."""
    blocks: dict[date, list[date]] = {}
    for week in skeleton(brief):
        if week.phase == Phase.SPECIFIC and week.goal is not None:
            blocks.setdefault(week.goal.date, []).append(week.monday)
    return {
        monday: (index, len(mondays))
        for mondays in blocks.values()
        for index, monday in enumerate(mondays)
    }


def _block(goal: Event, start: date) -> list[str]:
    """Les phases, du lundi `start` à la semaine de la course comprise."""
    total = (monday_of(goal.date) - start).days // 7 + 1
    taper = min(TAPER_WEEKS[goal.kind] - 1, max(0, total - 3))
    build_weeks = total - 1 - taper
    specific = min(8, round(build_weeks * 0.4))
    develop = min(8, round((build_weeks - specific) * 0.55))
    phases = [Phase.BASE] * (build_weeks - specific - develop)
    phases += [Phase.DEVELOP] * develop + [Phase.SPECIFIC] * specific
    return [*phases, *[Phase.TAPER] * taper, Phase.RACE]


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
    if target.kind == RaceKind.SWIMRUN:
        return role in (Role.RUN_QUALITY, Role.RUN_EASY, Role.SWIM)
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


def _shorten_one(sessions: list[DraftSession], refs: References, floor: bool = False) -> bool:
    """
    Raccourcit une séance : les plus longues des faciles, puis les longues, puis les autres, sans
    passer sous la durée minimale de son type. `floor` : en dernier recours, jusqu'aux trois
    quarts de ce minimum. Les créneaux fixes ne bougent pas.
    """
    movable = [s for s in sorted(sessions, key=lambda s: -s.duration) if s.entry and not s.fixed]
    soft = [s for s in movable if s.role in SOFT_ROLES]
    long = [s for s in movable if s.role in LONG_ROLES]
    firm = [s for s in movable if s.role not in SOFT_ROLES | LONG_ROLES]
    ordered = [*soft, *long, *firm]
    long_enough = [s for s in ordered if s.duration - 5 >= MIN_MINUTES[s.role]]
    tries = [(s, s.entry) for s in long_enough]
    tries += [(s, catalog.FALLBACKS[s.role]) for s in long_enough]
    if floor:
        tries += [
            (s, catalog.FALLBACKS[s.role])
            for s in ordered
            if s.duration - 5 >= FLOOR_MINUTES[s.role]
        ]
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


__all__ = ["Brief", "BuilderError", "Day", "Event", "FixedSlot", "build", "extend"]
