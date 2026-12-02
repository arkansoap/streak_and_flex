"""
Blocs : de quoi une séance est faite, quel que soit le sport.

Une séance est une suite de blocs (échauffement, répétitions, retour au calme, exercices,
texte libre). Un bloc peut porter une fourchette (8 à 12 répétitions, 40 à 90 min) : c'est ce
qui permet de loger la même séance dans un petit ou un grand créneau, et de progresser d'une
semaine à l'autre. De ces blocs se déduisent la durée, la distance, la difficulté et le texte.

Fonctions pures, sans base de données.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field, fields, replace
from functools import lru_cache

from .library import DEFAULT_10K_PACE, DISTANCES, format_pace, predict
from .models import ROLE_SPORT, Sport


class BlockError(ValueError):
    """Bloc incohérent ; le message dit lequel et pourquoi."""


class Kind:
    EFFORT = "effort"
    REPEAT = "repeat"
    EXERCISE = "exercise"
    TEXT = "text"


KINDS = (Kind.EFFORT, Kind.REPEAT, Kind.EXERCISE, Kind.TEXT)
UNITS = ("s", "min", "m", "km", "reps")
REST_UNITS = ("s", "min", "m")
MAX_BLOCKS = 30
MAX_MINUTES = 600
STRENGTH_SECONDS_PER_REP = 3


@dataclass(frozen=True)
class Zone:
    """
    Une intensité. `load` : 0 facile, 1 modéré, 2 dur. `factor` : vitesse, rapportée à
    l'allure de référence du sport (10 km à pied, 400 m en natation). `watts` : % de FTP.
    """

    label: str
    feel: str
    load: int
    factor: float = 1.0
    watts: tuple[int, int] | None = None


ZONES: dict[str, dict[str, Zone]] = {
    Sport.RUN: {
        "easy": Zone("souple", "facile, tu peux parler", 0, 1.30),
        "marathon": Zone("à allure marathon", "modéré, régulier", 1),
        "half": Zone("à allure semi", "soutenu", 2),
        "threshold": Zone("au seuil", "soutenu, quelques mots", 2, 1.02),
        "10k": Zone("à allure 10 km", "dur", 2, 1.0),
        "vma": Zone("à 95 % de VMA", "très dur", 2, 0.94),
        "race": Zone("à allure course", "l'allure du jour J", 2),
        "hill": Zone("en côte", "effort soutenu", 2, 1.15),
        "descent": Zone("en descente", "relâché, pas courts", 1, 0.95),
        "stride": Zone("vite et relâché", "sans forcer", 0, 0.9),
    },
    Sport.BIKE: {
        "easy": Zone("souple", "facile, jambes légères", 0, 25, (40, 55)),
        "endurance": Zone("en endurance", "facile, tu peux parler", 0, 28, (56, 75)),
        "spin": Zone("en vélocité", "facile, cadence 100 et plus", 0, 27, (50, 70)),
        "force": Zone("en force", "modéré, cadence 50 à 60", 1, 26, (75, 88)),
        "tempo": Zone("au tempo", "modéré, régulier", 1, 31, (76, 90)),
        "threshold": Zone("au seuil", "dur, quelques mots", 2, 33, (91, 105)),
        "vo2": Zone("à PMA", "très dur", 2, 35, (106, 120)),
        "race": Zone("à allure course", "l'allure du jour J", 1, 32, (75, 90)),
        "sprint": Zone("en sprint", "à fond", 2, 38),
    },
    Sport.SWIM: {
        "easy": Zone("souple", "facile", 0, 1.22),
        "drill": Zone("en éducatifs", "facile, attention au geste", 0, 1.40),
        "kick": Zone("en battements", "facile, jambes", 0, 1.75),
        "steady": Zone("régulier", "modéré, tenable longtemps", 1, 1.12),
        "pull": Zone("en pull", "modéré, bras", 1, 1.14),
        "threshold": Zone("au seuil", "soutenu", 1, 1.06),
        "fast": Zone("rapide", "dur", 2, 1.0),
        "sprint": Zone("en sprint", "à fond", 2, 0.92),
    },
    Sport.STRENGTH: {},
}
DEFAULT_SWIM_400 = 520.0


@dataclass(frozen=True)
class References:
    """
    Repères d'allure : chrono sur 10 km, chrono visé, 400 m nage libre, FTP. Tous facultatifs :
    sans repère, le texte d'une séance parle en ressenti ; les durées s'estiment quand même.
    """

    run_10k: float | None = None
    swim_400: float | None = None
    ftp: int | None = None
    race_kind: str = ""
    goal: float | None = None
    race_km: float | None = None

    @property
    def race_distance(self) -> float | None:
        """Distance de la course à pied visée ; inconnue en trail et en triathlon."""
        return self.race_km or DISTANCES.get(self.race_kind)

    def run_pace(self, zone: str) -> float:
        """Secondes par kilomètre."""
        pace = self.run_10k / 10 if self.run_10k else DEFAULT_10K_PACE
        if zone == "race":
            distance = self.race_distance
            if distance and self.goal:
                return self.goal / distance
            return predict(pace * 10, 10, distance or 21.0975) / (distance or 21.0975)
        if zone == "marathon":
            return predict(pace * 10, 10, 42.195) / 42.195
        if zone == "half":
            return predict(pace * 10, 10, 21.0975) / 21.0975
        return pace * ZONES[Sport.RUN][zone].factor

    def swim_pace(self, zone: str) -> float:
        """Secondes par 100 m."""
        return (self.swim_400 or DEFAULT_SWIM_400) / 4 * ZONES[Sport.SWIM][zone].factor

    def pace_text(self, sport: str, zone: str) -> str:
        """L'allure si on la connaît, sinon le ressenti."""
        item = ZONES[sport][zone]
        if sport == Sport.RUN and zone not in ("hill", "stride", "descent"):
            if zone == "race" and self.goal and self.race_distance:
                return f"{format_pace(self.run_pace(zone))}/km"
            if self.run_10k:
                if zone == "easy":
                    low, high = self.run_10k / 10 * 1.25, self.run_10k / 10 * 1.35
                    return f"{format_pace(low)} à {format_pace(high)}/km"
                return f"{format_pace(self.run_pace(zone))}/km"
        if sport == Sport.SWIM and self.swim_400 and zone not in ("drill", "kick", "sprint"):
            return f"{format_pace(self.swim_pace(zone))}/100 m"
        if sport == Sport.BIKE and self.ftp and item.watts:
            low, high = (round(self.ftp * p / 500) * 5 for p in item.watts)
            return f"{low} à {high} W, {item.feel}"
        return item.feel


NO_REFERENCES = References()


@dataclass(frozen=True)
class Block:
    """
    Un bloc, à plat pour voyager tel quel en JSON. `value` et `unit` mesurent l'effort,
    `value_max` et `reps_max` ouvrent une fourchette. Pour un exercice, `reps` compte les séries.
    `sport` ne sert qu'aux enchaînements.
    """

    kind: str = Kind.EFFORT
    sport: str = ""
    zone: str = ""
    value: float = 0
    value_max: float | None = None
    unit: str = "min"
    reps: int = 1
    reps_max: int | None = None
    sets: int = 1
    rest: float = 0
    rest_unit: str = "s"
    set_rest: float = 0
    name: str = ""
    note: str = ""

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def of(cls, data: dict) -> Block:
        known = {f.name for f in fields(cls)}
        return cls(**{k: v for k, v in data.items() if k in known})


# --- Vérification ---------------------------------------------------------------------


def check(blocks: list[Block], role: str) -> None:
    """Refuse une séance incohérente, avec le numéro du bloc en cause."""
    if not blocks:
        raise BlockError("Ajoute au moins un bloc.")
    if len(blocks) > MAX_BLOCKS:
        raise BlockError(f"{MAX_BLOCKS} blocs au plus.")
    for number, block in enumerate(blocks, 1):
        problem = _problem(block, ROLE_SPORT[role])
        if problem:
            raise BlockError(f"Bloc {number} : {problem}")
    if total_minutes(blocks, role, 0) <= 0:
        raise BlockError("La séance n'a pas de durée : donne-en une à l'un de ses blocs.")
    if total_minutes(blocks, role, 1) > MAX_MINUTES:
        raise BlockError(f"La séance dépasse {MAX_MINUTES // 60} heures.")


def _problem(block: Block, sport: str) -> str:
    if block.kind not in KINDS:
        return "type inconnu."
    if block.kind == Kind.TEXT:
        if not block.note.strip():
            return "écris le texte."
        return "une durée en minutes." if block.unit != "min" else ""
    if block.unit not in UNITS or block.rest_unit not in REST_UNITS:
        return "unité inconnue."
    if block.value <= 0:
        return "donne une durée, une distance ou un nombre de répétitions."
    if block.value_max is not None and block.value_max < block.value:
        return "le maximum est plus petit que le minimum."
    if block.reps_max is not None and block.reps_max < block.reps:
        return "le maximum de répétitions est plus petit que le minimum."
    if not (1 <= block.reps <= 60 and (block.reps_max or 1) <= 60 and 1 <= block.sets <= 20):
        return "trop de répétitions ou de séries."
    if min(block.rest, block.set_rest) < 0:
        return "une récupération ne peut pas être négative."
    if block.kind == Kind.EXERCISE:
        if not block.name.strip():
            return "nomme l'exercice."
        if block.unit not in ("reps", "s", "min"):
            return "un exercice se compte en répétitions, en secondes ou en minutes."
        return "récupération en temps." if block.rest_unit == "m" else ""
    if block.unit == "reps":
        return "une durée ou une distance."
    if (block.sport or sport) not in (Sport.RUN, Sport.BIKE, Sport.SWIM):
        return "choisis le sport du bloc, ou fais-en un exercice ou un texte."
    if block.zone not in ZONES[block.sport or sport]:
        return "choisis une intensité."
    return ""


# --- Fourchettes ----------------------------------------------------------------------


def _step(block: Block) -> float:
    """Pas de la fourchette : on ne propose pas 37 min ni 1 340 m."""
    spread = (block.value_max or block.value) - block.value
    if block.unit == "min":
        return 5 if spread >= 5 and block.value % 5 == 0 else 1
    if block.unit == "m":
        return 100 if spread >= 100 and block.value % 100 == 0 else 50
    if block.unit == "km":
        return 0.5
    return 5 if block.unit == "s" else 1


def resolve(block: Block, t: float) -> Block:
    """Le bloc figé à la position `t` de ses fourchettes : 0 au plus court, 1 au plus long."""
    if block.value_max is None and block.reps_max is None:
        return block
    return _resolved(block, t)


@lru_cache(maxsize=20_000)
def _resolved(block: Block, t: float) -> Block:
    """Mémorisé : le constructeur essaie des centaines de positions des mêmes blocs."""
    changes: dict = {"value_max": None, "reps_max": None}
    if block.value_max is not None:
        step = _step(block)
        steps = int((block.value_max - block.value) / step * t + 1e-9)
        changes["value"] = block.value_max if t >= 1 else block.value + steps * step
    if block.reps_max is not None:
        changes["reps"] = block.reps + int((block.reps_max - block.reps) * t + 1e-9)
    return replace(block, **changes)


def fit(
    blocks: list[Block], role: str, minutes: int, refs: References = NO_REFERENCES
) -> list[Block]:
    """
    La plus grande version de la séance qui tient dans `minutes`, ou la plus courte si aucune
    ne tient. Toutes les fourchettes avancent ensemble, donc un échauffement ne grandit pas
    sans que le corps de séance grandisse aussi.
    """
    chosen = [resolve(b, 0) for b in blocks]
    for percent in range(100, 0, -1):
        option = [resolve(b, percent / 100) for b in blocks]
        if total_minutes(option, role, 0, refs) <= minutes:
            return option
    return chosen


# --- Durée, distance, difficulté ------------------------------------------------------


def _effort_minutes(value: float, unit: str, sport: str, zone: str, refs: References) -> float:
    if unit == "min":
        return value
    if unit == "s":
        return value / 60
    km = value if unit == "km" else value / 1000
    if sport == Sport.RUN:
        return km * refs.run_pace(zone) / 60
    if sport == Sport.SWIM:
        return km * 10 * refs.swim_pace(zone) / 60
    return km / ZONES[Sport.BIKE][zone].factor * 60


def _rest_minutes(block: Block, sport: str, refs: References) -> float:
    return _effort_minutes(block.rest, block.rest_unit, sport, "easy", refs)


def work_minutes(block: Block, sport: str, refs: References = NO_REFERENCES) -> float:
    """Temps d'effort seul, sans les récupérations. Le bloc est déjà figé."""
    sport = block.sport or sport
    if block.kind == Kind.TEXT:
        return block.value
    if block.kind == Kind.EXERCISE:
        seconds = block.value * {"reps": STRENGTH_SECONDS_PER_REP, "s": 1, "min": 60}[block.unit]
        return block.reps * seconds / 60
    once = _effort_minutes(block.value, block.unit, sport, block.zone, refs)
    if block.kind == Kind.EFFORT:
        return once
    return block.sets * block.reps * once


def zone_minutes(
    blocks: list[Block], role: str, zones: tuple[str, ...], refs: References = NO_REFERENCES
) -> float:
    """Minutes d'effort de course à pied dans ces intensités. Les blocs sont déjà figés."""
    sport = ROLE_SPORT[role]
    return sum(
        work_minutes(b, sport, refs)
        for b in blocks
        if b.zone in zones and (b.sport or sport) == Sport.RUN and b.kind != Kind.TEXT
    )


def block_minutes(block: Block, sport: str, refs: References = NO_REFERENCES) -> float:
    minutes = work_minutes(block, sport, refs)
    if block.kind == Kind.EXERCISE:
        rest = block.rest / (1 if block.rest_unit == "min" else 60)
        return minutes + block.reps * rest
    if block.kind == Kind.REPEAT:
        pauses = block.sets * (block.reps - 1)
        rest = _rest_minutes(block, block.sport or sport, refs)
        # Sans récupération propre entre les séries, c'est celle des répétitions qui vaut.
        between = block.set_rest or rest
        return minutes + pauses * rest + (block.sets - 1) * between
    return minutes


def ceil5(value: float) -> int:
    return int(-(-round(value, 2) // 5) * 5)


def total_minutes(
    blocks: list[Block], role: str, t: float = 0, refs: References = NO_REFERENCES
) -> int:
    """Durée de la séance, arrondie aux 5 min supérieures, à la position `t` des fourchettes."""
    sport = ROLE_SPORT[role]
    return ceil5(sum(block_minutes(resolve(b, t), sport, refs) for b in blocks))


def swim_meters(blocks: list[Block], t: float) -> int | None:
    """Distance nagée, si tous les blocs de natation sont en distance."""
    meters = 0.0
    for block in (resolve(b, t) for b in blocks):
        if block.kind in (Kind.TEXT, Kind.EXERCISE) or block.sport not in ("", Sport.SWIM):
            return None
        if block.unit not in ("m", "km"):
            return None
        one = block.value * (1000 if block.unit == "km" else 1)
        times = block.sets * block.reps if block.kind == Kind.REPEAT else 1
        meters += one * times
        if block.kind == Kind.REPEAT and block.rest_unit == "m":
            meters += block.rest * block.sets * (block.reps - 1)
    return round(meters)


def intensity(blocks: list[Block], role: str) -> str:
    """
    `easy`, `moderate` ou `hard`, d'après le temps passé dans chaque intensité. Seule une
    séance dure compte dans l'espacement : c'est la fatigue des jambes qu'on espace, donc une
    séance de natation, même rapide, reste au plus modérée.
    """
    sport = ROLE_SPORT[role]
    loads = {0: 0.0, 1: 0.0, 2: 0.0}
    legs = {1: 0.0, 2: 0.0}
    run_moderate = 0.0
    for block in (resolve(b, 1) for b in blocks):
        zone = ZONES.get(block.sport or sport, {}).get(block.zone)
        if zone is None or block.kind in (Kind.TEXT, Kind.EXERCISE):
            continue
        minutes = work_minutes(block, sport)
        loads[zone.load] += minutes
        if zone.load and (block.sport or sport) != Sport.SWIM:
            legs[zone.load] += minutes
            if zone.load == 1 and (block.sport or sport) == Sport.RUN:
                run_moderate += minutes
    if legs[2] + run_moderate / 2 >= 8:
        return "hard"
    if loads[1] + loads[2] >= 5:
        return "moderate"
    return "easy"


def focus(blocks: list[Block], role: str) -> str:
    """Le thème d'une séance : l'intensité la plus travaillée, les plus faciles à défaut."""
    sport = ROLE_SPORT[role]
    weights: dict[str, float] = {}
    for block in (resolve(b, 0) for b in blocks):
        zone = ZONES.get(block.sport or sport, {}).get(block.zone)
        if zone is not None and block.kind != Kind.TEXT:
            weight = work_minutes(block, sport) * (1 + 10 * zone.load)
            if block.zone == "drill":
                weight *= 5
            weights[block.zone] = weights.get(block.zone, 0) + weight
    return max(weights, key=lambda z: weights[z]) if weights else ""


# --- Texte ----------------------------------------------------------------------------


def number_text(value: float) -> str:
    return f"{value:,.3f}".rstrip("0").rstrip(".").replace(",", " ").replace(".", ",")


def amount_text(value: float, unit: str, high: float | None = None) -> str:
    """`400 m`, `20'`, `1'30`, `45 s`, et avec une fourchette `40 à 90'`."""
    if high is not None and high != value:
        if unit == "min":
            return f"{minutes_text(value).rstrip(chr(39))} à {minutes_text(high)}"
        return f"{number_text(value)} à {amount_text(high, unit)}"
    if unit == "min":
        return minutes_text(value)
    if unit == "s" and value >= 60 and value % 15 == 0:
        return minutes_text(value / 60)
    if unit == "reps":
        return number_text(value)
    return f"{number_text(value)} {unit}"


def minutes_text(value: float) -> str:
    """1.5 → 1'30."""
    whole, seconds = int(value), round((value % 1) * 60)
    return f"{whole}'{seconds:02d}" if seconds else f"{whole}'"


def block_text(block: Block, sport: str, refs: References = NO_REFERENCES) -> str:
    """Une ligne lisible. Une récupération à pied se trotte, sauf mention contraire."""
    note = block.note.strip()
    if block.kind == Kind.TEXT:
        return f"{note} ({minutes_text(block.value)})" if block.value else note
    tail = f", {note}" if note else ""
    rest = f", R = {amount_text(block.rest, block.rest_unit)}" if block.rest else ""
    amount = amount_text(block.value, block.unit, block.value_max)
    if block.kind == Kind.EXERCISE:
        count = amount_text(block.reps, "reps", block.reps_max)
        return f"{block.name.strip()} : {count} × {amount}{rest}{tail}"
    own = block.sport or sport
    prefix = f"{Sport(own).label} : " if own != sport else ""
    zone = ZONES[own][block.zone]
    where = f"{zone.label} ({refs.pace_text(own, block.zone)})"
    if block.kind == Kind.EFFORT:
        return f"{prefix}{amount} {where}{tail}"
    reps = amount_text(block.reps, "reps", block.reps_max)
    sets = f"{block.sets} séries de " if block.sets > 1 else ""
    between = f", {minutes_text(block.set_rest)} entre les séries" if block.set_rest else ""
    return f"{prefix}{sets}{reps} × {amount} {where}{rest}{between}{tail}"


def lines(blocks: list[Block], role: str, refs: References = NO_REFERENCES) -> list[str]:
    return [block_text(b, ROLE_SPORT[role], refs) for b in blocks]


# --- Séance de banque -----------------------------------------------------------------


@dataclass(frozen=True)
class Entry:
    """
    Une séance de la banque, d'origine ou personnelle, telle que le constructeur la voit.

    `usage` : `auto` (proposée dans les plans), `manual` (choisie à la main), `off`.
    `hard` : difficulté imposée à la main ; vide, elle se déduit des blocs.
    """

    key: str
    role: str
    title: str
    blocks: list[Block]
    phases: list[str] = field(default_factory=list)
    races: list[str] = field(default_factory=list)
    gear: list[str] = field(default_factory=list)
    usage: str = "auto"
    favorite: bool = False
    hard: bool | None = None

    @property
    def is_hard(self) -> bool:
        if self.hard is not None:
            return self.hard
        return intensity(self.blocks, self.role) == "hard"

    def usable(self, phase: str, race_kind: str) -> bool:
        """Le constructeur peut-il la proposer dans cette phase, pour cette course ?"""
        return (
            self.usage == "auto"
            and (not self.phases or phase in self.phases)
            and (not self.races or race_kind in self.races)
        )

    def bounds(self, refs: References = NO_REFERENCES) -> tuple[int, int]:
        return (
            total_minutes(self.blocks, self.role, 0, refs),
            total_minutes(self.blocks, self.role, 1, refs),
        )
