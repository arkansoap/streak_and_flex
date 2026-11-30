"""
Banque de séances et allures.

Les séances de qualité sont décrites par leurs répétitions plutôt que par un texte : leur
durée se calcule à partir des allures, donc le constructeur ne propose jamais une séance qui
ne tient pas dans le créneau. Celles d'origine viennent du plan marathon de Thibault.
"""

from __future__ import annotations

from dataclasses import dataclass

from .models import Phase, RaceKind, Role, Sport

WARMUP, COOLDOWN = 20, 10
DISTANCES = {RaceKind.RUN10: 10.0, RaceKind.HALF: 21.0975, RaceKind.MARATHON: 42.195}
DEFAULT_10K_PACE = 300.0

PACE_LABELS = {
    "vma": "à 95 % de VMA",
    "10k": "à allure 10 km",
    "threshold": "au seuil",
    "half": "à allure semi",
    "marathon": "à allure marathon",
    "race": "à allure course",
}


class TimeError(ValueError):
    """Chrono illisible."""


def parse_time(text: str, distance_km: float) -> float | None:
    """
    Chrono → secondes. Accepte `38:00`, `1:20:00`, `2h59`.

    `2:59` est ambigu : lu en minutes et secondes, sauf si l'allure obtenue est
    impossible (moins de 2'20/km), auquel cas ce sont des heures et des minutes.
    """
    text = text.strip().lower().replace(" ", "")
    if not text:
        return None
    parts = [p for p in text.replace("h", ":").replace("'", ":").rstrip(':s"').split(":")]
    try:
        numbers = [int(p) for p in parts]
    except ValueError:
        raise TimeError(f"Chrono illisible : « {text} ». Exemples : 38:00, 1:20:00.") from None
    if len(numbers) == 3:
        seconds = numbers[0] * 3600 + numbers[1] * 60 + numbers[2]
    elif len(numbers) == 2:
        seconds = numbers[0] * 60 + numbers[1]
        if "h" in text or seconds / distance_km < 140:
            seconds *= 60
    else:
        raise TimeError(f"Chrono illisible : « {text} ». Exemples : 38:00, 1:20:00.")
    pace = seconds / distance_km
    if not 140 <= pace <= 900:
        raise TimeError(f"Chrono improbable pour {distance_km:g} km : « {text} ».")
    return float(seconds)


def predict(seconds: float, from_km: float, to_km: float) -> float:
    """Formule de Riegel : chrono sur une autre distance, à forme égale."""
    return seconds * (to_km / from_km) ** 1.06


@dataclass(frozen=True)
class Paces:
    """Allures en secondes par kilomètre. Sans chrono (`known` faux), on parle en effort."""

    known: bool
    table: dict[str, float]

    def text(self, key: str) -> str:
        label = PACE_LABELS[key]
        if not self.known:
            return label
        return f"{label} ({format_pace(self.table[key])}/km)"

    @property
    def easy(self) -> str:
        if not self.known:
            return "en aisance respiratoire"
        low, high = self.table["10k"] * 1.25, self.table["10k"] * 1.35
        return f"entre {format_pace(low)} et {format_pace(high)}/km"


def format_pace(seconds: float) -> str:
    total = round(seconds)
    return f"{total // 60}'{total % 60:02d}"


def build_paces(ref_10k: float | None, race_kind: str, goal: float | None) -> Paces:
    """Allures tirées du chrono sur 10 km ; celle de course vient de l'objectif s'il est donné."""
    pace = ref_10k / 10 if ref_10k else DEFAULT_10K_PACE
    table = {
        "vma": pace * 0.94,
        "10k": pace,
        "threshold": pace * 1.02,
        "half": predict(pace * 10, 10, 21.0975) / 21.0975,
        "marathon": predict(pace * 10, 10, 42.195) / 42.195,
    }
    distance = DISTANCES.get(race_kind)
    if distance and goal:
        table["race"] = goal / distance
    elif distance:
        table["race"] = predict(pace * 10, 10, distance) / distance
    else:
        table["race"] = table["half"]
    return Paces(known=ref_10k is not None, table=table)


@dataclass(frozen=True)
class Intervals:
    """Séance de répétitions : en distance (`km`) ou en temps (`minutes`)."""

    reps: int
    pace: str
    rest: float
    km: float | None = None
    minutes: float | None = None
    hill: bool = False

    def work_minutes(self, paces: Paces) -> float:
        effort = self.minutes or (self.km or 0) * paces.table[self.pace] / 60
        return self.reps * (effort + self.rest)

    def total(self, paces: Paces) -> int:
        return ceil5(WARMUP + self.work_minutes(paces) + COOLDOWN)

    def _unit(self) -> str:
        if self.minutes:
            return f"{self.minutes:g}'"
        km = self.km or 0
        return f"{km * 1000:g} m" if km < 1 else f"{km:g} km"

    def title(self) -> str:
        where = "en côte" if self.hill else PACE_LABELS[self.pace]
        return f"{self.reps} × {self._unit()} {where}"

    def content(self, paces: Paces) -> str:
        where = "en côte, effort soutenu" if self.hill else paces.text(self.pace)
        rest = "descente en trottinant" if self.hill else f"{minutes_text(self.rest)} trottées"
        return (
            f"{WARMUP}' d'échauffement, {self.reps} × {self._unit()} {where}, "
            f"récupération {rest}, {COOLDOWN}' de retour au calme."
        )


def minutes_text(value: float) -> str:
    """1.5 → 1'30."""
    whole, seconds = int(value), round((value % 1) * 60)
    return f"{whole}'{seconds:02d}" if seconds else f"{whole}'"


def ceil5(value: float) -> int:
    return int(-(-value // 5) * 5)


def floor5(value: float) -> int:
    return int(value // 5 * 5)


BASE = [
    Intervals(8, "10k", 1, minutes=1),
    Intervals(10, "vma", 1.5, minutes=1, hill=True),
    Intervals(6, "10k", 1.5, minutes=3),
    Intervals(3, "half", 2, minutes=8),
]
DEVELOP = [
    Intervals(3, "10k", 2, minutes=6),
    Intervals(8, "vma", 1.25, km=0.4),
    Intervals(2, "threshold", 3, minutes=10),
    Intervals(4, "half", 2, minutes=6),
    Intervals(10, "10k", 1.25, km=0.5),
]
SPECIFIC = {
    RaceKind.RUN10: [
        Intervals(5, "race", 2, km=1),
        Intervals(3, "race", 3, km=2),
        Intervals(10, "vma", 1, km=0.4),
        Intervals(6, "race", 1.5, km=1),
    ],
    RaceKind.HALF: [
        Intervals(3, "race", 2, km=3),
        Intervals(5, "race", 2, km=2),
        Intervals(6, "10k", 2, km=1),
        Intervals(3, "race", 2, minutes=12),
    ],
    RaceKind.MARATHON: [
        Intervals(3, "race", 3, km=3),
        Intervals(5, "half", 2, km=2),
        Intervals(4, "half", 2, minutes=8),
        Intervals(8, "10k", 1.5, km=1),
        Intervals(3, "race", 4, km=5),
        Intervals(2, "race", 3, km=3),
    ],
    RaceKind.TRAIL: [
        Intervals(6, "threshold", 3, minutes=5, hill=True),
        Intervals(3, "threshold", 4, minutes=10, hill=True),
        Intervals(4, "half", 2, minutes=8),
    ],
}
SPECIFIC_TRI = [
    Intervals(3, "half", 2, minutes=10),
    Intervals(6, "10k", 1.5, km=0.8),
    Intervals(4, "half", 2, km=1.5),
]
TAPER = [
    Intervals(4, "race", 2, km=1),
    Intervals(3, "race", 2, km=1),
    Intervals(2, "race", 2, minutes=6),
]
SHORTEST = Intervals(6, "10k", 1, minutes=1)


def quality_options(phase: str, race_kind: str) -> list[Intervals]:
    if phase == Phase.BASE:
        return BASE
    if phase == Phase.DEVELOP:
        return DEVELOP
    if phase == Phase.TAPER:
        return TAPER
    return SPECIFIC.get(race_kind, SPECIFIC_TRI if race_kind else DEVELOP)


SWIM_SETS = [
    ("Natation technique", "Éducatifs (rattrapé, poings fermés, respiration), puis nage souple."),
    ("Natation endurance", "Échauffement 300 m, puis 4 à 6 × 300 m réguliers, R = 30 s."),
    ("Natation rythme", "Échauffement 300 m, puis 8 à 12 × 100 m soutenus, R = 20 s."),
    ("Natation force", "Échauffement 300 m, puis 8 × 100 m avec pull et plaquettes, R = 20 s."),
]
STRENGTH_SETS = [
    ("Renfo bas du corps et gainage", "Squats, fentes, mollets, gainage. 3 tours, sans s'épuiser."),
    ("Renfo général et gainage", "Pompes, tirage, pont fessier, planche. 3 tours."),
]
RECOVERY_TITLE = "Récupération"
RECOVERY_CONTENT = (
    "Au choix, 15 à 30 min : étirements, renfo doux, mini footing très souple, "
    "ou 30 min de natation souple."
)
RECOVERY_MINUTES = 20


def long_run(
    phase: str, light: bool, number: int, minutes: int, paces: Paces, trail: bool
) -> tuple[str, str]:
    """(titre, contenu). Une sortie sur deux reste facile en développement, une sur trois en
    spécifique ; toujours facile en base et en semaine allégée."""
    ground = " en trail, avec du dénivelé" if trail else ""
    easy = ("Sortie longue" + (" trail" if trail else ""), f"{minutes}' {paces.easy}{ground}.")
    if light or phase == Phase.BASE:
        return easy
    if phase == Phase.DEVELOP:
        if number % 2 == 0:
            return easy
        block = floor5(minutes * 0.25)
        text = f"{minutes}'{ground}, dont les {block}' de fin {paces.text('marathon')}."
        return "Sortie longue progressive", text
    if phase == Phase.TAPER:
        block = max(10, floor5(minutes * 0.25))
        text = f"{minutes}'{ground}, dont {block}' {paces.text('race')}."
        return "Sortie longue d'affûtage", text
    if number % 3 == 0:
        return easy
    block = max(10, floor5(minutes * 0.2))
    text = f"{minutes}'{ground}, dont 2 × {block}' {paces.text('race')}, R = 5' souple."
    return "Sortie longue spécifique", text


def bike_long(phase: str, light: bool, number: int, minutes: int):
    """(titre, contenu). Une fois sur deux hors base, un enchaînement vélo puis course."""
    if phase in (Phase.DEVELOP, Phase.SPECIFIC) and not light and number % 2 and minutes >= 75:
        run = 15 if minutes < 120 else 20 if minutes < 180 else 30
        return (
            "Vélo long + enchaînement",
            f"{minutes - run}' de vélo en endurance, puis {run}' de course à pied souple.",
        )
    return "Vélo long", f"{minutes}' en endurance, cadence régulière."


def builtin_summary() -> list[dict]:
    """La banque d'origine, pour l'affichage (allures sans chrono)."""
    paces = build_paces(None, "", None)
    groups = [(BASE, [Phase.BASE], ""), (DEVELOP, [Phase.DEVELOP], "")]
    groups += [(items, [Phase.SPECIFIC], kind.label) for kind, items in SPECIFIC.items()]
    groups += [(SPECIFIC_TRI, [Phase.SPECIFIC], "Triathlon"), (TAPER, [Phase.TAPER], "")]
    rows = [
        {
            "role": Role.RUN_QUALITY,
            "phases": phases,
            "title": item.title() + (f" — {suffix}" if suffix else ""),
            "content": item.content(paces),
            "duration": item.total(paces),
        }
        for items, phases, suffix in groups
        for item in items
    ]
    for role, sets in ((Role.SWIM, SWIM_SETS), (Role.STRENGTH, STRENGTH_SETS)):
        rows += [
            {"role": role, "phases": [], "title": t, "content": c, "duration": None}
            for t, c in sets
        ]
    return rows


SPORT_MINIMUMS = {Sport.SWIM: 2, Sport.BIKE: 2, Sport.RUN: 3}
