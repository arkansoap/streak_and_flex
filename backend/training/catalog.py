"""
Séances d'origine de la banque.

Une partie de la course à pied reprend le plan marathon de Thibault (fourchettes et échauffements
ajoutés). La natation suit une trame en cinq parties tirée d'articles d'entraînement (30/11/2026,
voir `docs/TRAINING.md`) ; le détail de ses séries n'a pas de source. Le reste, vélo, renfo,
enchaînements et autres séances de course, suit des formats courants, sans source consultée. Rien
n'a été relu par un entraîneur. Une clé ne se renomme pas et ne se réutilise pas : les réglages de
Thibault (`Template.origin`) y sont accrochés.
"""

from __future__ import annotations

from dataclasses import replace

from .blocks import Block, Entry, Kind, Step
from .models import LONG_TRIATHLONS, TRIATHLONS, Phase, RaceKind, Role
from .steps import garmin_ready

BASE, DEV, SPE, TAP = Phase.BASE, Phase.DEVELOP, Phase.SPECIFIC, Phase.TAPER
TRI = sorted(TRIATHLONS)
LONG_TRI = list(LONG_TRIATHLONS)
ROAD = [RaceKind.RUN10, RaceKind.HALF, RaceKind.MARATHON]
TRAILS = [RaceKind.TRAIL, RaceKind.ULTRA]
# Les 30 km de course d'un swimrun se courent sur sentier : mêmes côtes, même sortie longue.
OFF_ROAD = [*TRAILS, RaceKind.SWIMRUN]
SWIMRUN = [RaceKind.SWIMRUN]
VERY_LONG = [RaceKind.ULTRA, RaceKind.LONG_ROAD]
WARM, CALM = Step.WARMUP, Step.COOLDOWN


def effort(value, zone, unit="min", to=None, note="", sport="", **more) -> Block:
    """`more` : champs Garmin (type d'étape, nage, matériel…)."""
    return Block(Kind.EFFORT, sport, zone, value, to, unit, note=note, **more)


def reps(count, value, unit, zone, rest, rest_unit="s", to=None, **more) -> Block:
    """`count` à `to` répétitions ; `more` : sets, set_rest, note, sport, value_max."""
    return Block(
        Kind.REPEAT,
        zone=zone,
        value=value,
        unit=unit,
        reps=count,
        reps_max=to,
        rest=rest,
        rest_unit=rest_unit,
        **more,
    )


def exercise(name, series, value, unit="reps", rest=30, note="") -> Block:
    """Une à deux séries de plus quand la semaine laisse de la place."""
    return Block(
        Kind.EXERCISE,
        value=value,
        unit=unit,
        reps=series - 1,
        reps_max=series + 1,
        rest=rest,
        name=name,
        note=note,
    )


# Natation : échauffement, éducatifs, pré-série, corps, retour au calme. Chaque partie porte sa
# fourchette, pour que les cinq tiennent dans 30 min comme dans 1 h 15.


def warm_mixed() -> list[Block]:
    """Deux nages pour équilibrer les épaules ; à défaut de dos ou de brasse, crawl souple."""
    return [
        effort(100, "easy", "m", to=200, note="crawl"),
        effort(100, "easy", "m", to=300, note="une longueur crawl, une longueur dos ou brasse"),
    ]


def warm_fifties() -> list[Block]:
    return [reps(4, 50, "m", "easy", 10, to=10, note="un sur deux en dos ou en brasse")]


def warm_legs() -> list[Block]:
    return [
        effort(100, "easy", "m", to=300, note="nages au choix"),
        reps(2, 50, "m", "easy", 10, to=4, note="25 m battements, 25 m crawl"),
    ]


def drill(note, to=6) -> Block:
    """Par 50 m, l'éducatif à l'aller et le crawl au retour : on finit toujours du bon côté."""
    return reps(2, 50, "m", "drill", 10, to=to, note=f"aller : {note} ; retour : crawl")


def pre_kick(note="planche ou bras devant") -> Block:
    return reps(2, 50, "m", "kick", 15, to=6, note=note)


def pre_pull(note="sans plaquettes, en allongeant") -> Block:
    return reps(2, 50, "m", "pull", 10, to=6, note=note)


def pre_build(note="de souple à soutenu dans chaque 50 m") -> Block:
    return reps(2, 50, "m", "steady", 15, to=6, note=note)


def swim_out(meters=100, to=200) -> Block:
    return effort(meters, "easy", "m", to, note="dos ou brasse si possible")


def run(key, title, phases, *body, races=(), warm=20, gear=(), **more) -> Entry:
    """Séance de course encadrée par son échauffement et son retour au calme."""
    blocks = [effort(warm, "easy", step=WARM), *body, effort(10, "easy", step=CALM)]
    role = Role.RUN_QUALITY
    return Entry(f"run-{key}", role, title, blocks, list(phases), list(races), list(gear), **more)


def bike(key, title, phases, *body, role=Role.BIKE_QUALITY, warm=(15, 20), **more) -> Entry:
    blocks = [effort(warm[0], "easy", to=warm[1], step=WARM), *body, effort(10, "easy", step=CALM)]
    return Entry(f"bike-{key}", role, title, blocks, list(phases), **more)


def swim(key, title, *body, warm, drills, pre=None, phases=(), **more) -> Entry:
    """Séance à thème : les éducatifs et la pré-série préparent ce que le corps travaille."""
    warmup = [replace(b, step=WARM) for b in warm()]
    blocks = [*warmup, drills, *([pre] if pre else []), *body, replace(swim_out(), step=CALM)]
    return Entry(f"swim-{key}", Role.SWIM, title, blocks, list(phases), **more)


RUN_QUALITY = [
    run("8x1", "1 min vives", [BASE], reps(6, 1, "min", "10k", 1, "min", to=12)),
    run(
        "hills-1",
        "1 min en côte",
        [BASE],
        reps(8, 1, "min", "hill", 1.5, "min", to=12, note="descente en trottinant"),
        gear=["hill"],
    ),
    run("6x3", "3 min à allure 10 km", [BASE], reps(4, 3, "min", "10k", 1.5, "min", to=7)),
    run("3x8", "8 min à allure semi", [BASE], reps(2, 8, "min", "half", 2, "min", to=3)),
    run(
        "fartlek",
        "Fartlek 2 min / 1 min",
        [BASE],
        reps(5, 2, "min", "threshold", 1, "min", to=10),
    ),
    run(
        "strides",
        "Footing et lignes droites",
        [BASE],
        effort(10, "easy", to=25),
        reps(6, 20, "s", "stride", 60, to=10),
        warm=10,
    ),
    run(
        "hills-30",
        "30 s en côte raide",
        [BASE, DEV],
        reps(8, 30, "s", "hill", 90, to=14, note="descente en marchant"),
        gear=["hill"],
    ),
    run("3x6", "6 min à allure 10 km", [DEV], reps(2, 6, "min", "10k", 2, "min", to=4)),
    run(
        "400",
        "400 m à 95 % de VMA",
        [DEV],
        reps(6, 400, "m", "vma", 75, to=12),
        gear=["track"],
    ),
    run("2x10", "10 min au seuil", [DEV], reps(2, 10, "min", "threshold", 3, "min", to=3)),
    run("4x6", "6 min à allure semi", [DEV], reps(3, 6, "min", "half", 2, "min", to=5)),
    run("500", "500 m à allure 10 km", [DEV], reps(6, 500, "m", "10k", 75, to=12)),
    run(
        "30-30",
        "30/30",
        [DEV],
        reps(8, 30, "s", "vma", 30, to=12, sets=2, set_rest=3, note="récup trottée"),
    ),
    run("20x1", "1 min / 1 min", [DEV], reps(10, 1, "min", "10k", 1, "min", to=20)),
    run(
        "pyramid",
        "Pyramide 1-2-3-2-1",
        [DEV],
        reps(2, 1, "min", "vma", 1, "min"),
        reps(2, 2, "min", "10k", 1.5, "min"),
        reps(1, 3, "min", "10k", 2, "min", to=2),
        reps(2, 1, "min", "vma", 1, "min"),
    ),
    run(
        "1000",
        "1 km à allure 10 km",
        [DEV],
        reps(4, 1, "km", "10k", 2, "min", to=7),
    ),
    run("tempo-20", "20 min au seuil", [DEV], effort(15, "threshold", to=25)),
    run(
        "10k-1",
        "1 km à allure course",
        [SPE],
        reps(5, 1, "km", "race", 2, "min", to=8),
        races=[RaceKind.RUN10],
    ),
    run(
        "10k-2",
        "2 km à allure course",
        [SPE],
        reps(2, 2, "km", "race", 3, "min", to=4),
        races=[RaceKind.RUN10],
    ),
    run(
        "10k-400",
        "400 m rapides",
        [SPE],
        reps(8, 400, "m", "vma", 1, "min", to=15),
        races=[RaceKind.RUN10],
        gear=["track"],
    ),
    run(
        "10k-15",
        "3 min à allure course",
        [SPE],
        reps(5, 3, "min", "race", 1, "min", to=8),
        races=[RaceKind.RUN10],
    ),
    run(
        "half-3",
        "3 km à allure course",
        [SPE],
        reps(2, 3, "km", "race", 2, "min", to=4),
        races=[RaceKind.HALF],
    ),
    run(
        "half-2",
        "2 km à allure course",
        [SPE],
        reps(3, 2, "km", "race", 2, "min", to=6),
        races=[RaceKind.HALF],
    ),
    run(
        "half-1",
        "1 km à allure 10 km",
        [SPE],
        reps(5, 1, "km", "10k", 2, "min", to=8),
        races=[RaceKind.HALF, RaceKind.MARATHON],
    ),
    run(
        "half-12",
        "12 min à allure course",
        [SPE],
        reps(2, 12, "min", "race", 2, "min", to=4),
        races=[RaceKind.HALF],
    ),
    run(
        "mar-3",
        "3 km à allure marathon",
        [SPE],
        reps(2, 3, "km", "race", 3, "min", to=4),
        races=[RaceKind.MARATHON, RaceKind.LONG_ROAD],
    ),
    run(
        "mar-2",
        "2 km à allure semi",
        [SPE],
        reps(3, 2, "km", "half", 2, "min", to=5),
        races=[RaceKind.MARATHON, RaceKind.LONG_ROAD],
    ),
    run(
        "mar-8",
        "8 min à allure semi",
        [SPE],
        reps(3, 8, "min", "half", 2, "min", to=5),
        races=[RaceKind.MARATHON, RaceKind.LONG_ROAD],
    ),
    run(
        "mar-5",
        "5 km à allure marathon",
        [SPE],
        reps(2, 5, "km", "race", 4, "min", to=3),
        races=[RaceKind.MARATHON, RaceKind.LONG_ROAD],
    ),
    run(
        "mar-15",
        "15 min à allure marathon",
        [SPE],
        reps(2, 15, "min", "race", 3, "min", to=3),
        races=[RaceKind.MARATHON, RaceKind.LONG_ROAD],
    ),
    run(
        "mar-20",
        "20 min à allure marathon",
        [SPE],
        reps(2, 20, "min", "race", 4, "min", to=3),
        races=[RaceKind.MARATHON, RaceKind.LONG_ROAD],
    ),
    run(
        "mar-steady",
        "Allure marathon en continu",
        [SPE],
        effort(20, "race", to=50),
        races=[RaceKind.MARATHON, RaceKind.LONG_ROAD],
    ),
    run(
        "half-15",
        "15 min à allure course",
        [SPE],
        reps(2, 15, "min", "race", 3, "min", to=3),
        races=[RaceKind.HALF],
    ),
    run(
        "10k-3",
        "3 km à allure course",
        [SPE],
        reps(2, 3, "km", "race", 3, "min", to=3),
        races=[RaceKind.RUN10],
    ),
    run(
        "trail-5",
        "5 min en côte",
        [SPE],
        reps(4, 5, "min", "hill", 3, "min", to=7, note="descente souple"),
        races=OFF_ROAD,
        gear=["hill"],
    ),
    run(
        "trail-10",
        "10 min en côte",
        [SPE],
        reps(2, 10, "min", "hill", 4, "min", to=4, note="descente souple"),
        races=OFF_ROAD,
        gear=["hill"],
    ),
    run(
        "trail-8",
        "8 min à allure semi, en terrain vallonné",
        [SPE],
        reps(2, 8, "min", "half", 2, "min", to=5),
        races=OFF_ROAD,
    ),
    run(
        "tri-10",
        "10 min à allure semi",
        [SPE],
        reps(2, 10, "min", "half", 2, "min", to=3),
        races=TRI,
    ),
    run("tri-800", "800 m à allure 10 km", [SPE], reps(4, 800, "m", "10k", 90, to=8), races=TRI),
    run(
        "tri-15",
        "1,5 km à allure semi",
        [SPE],
        reps(3, 1.5, "km", "half", 2, "min", to=5),
        races=TRI,
    ),
    run(
        "taper-1",
        "Affûtage : 1 km à allure course",
        [TAP],
        reps(2, 1, "km", "race", 2, "min", to=4),
    ),
    run(
        "taper-6",
        "Affûtage : 6 min à allure course",
        [TAP],
        reps(1, 6, "min", "race", 2, "min", to=2),
    ),
    run("taper-30", "Affûtage : 30 s vives", [TAP], reps(6, 30, "s", "10k", 60, to=10)),
    run(
        "test-5k",
        "Test : 20 min à fond régulier",
        [],
        effort(20, "10k", note="note la distance parcourue"),
        usage="manual",
        gear=["track"],
    ),
]

RUN_OTHER = [
    Entry("easy-run", Role.RUN_EASY, "Footing", [effort(20, "easy", to=120)]),
    Entry(
        "easy-strides",
        Role.RUN_EASY,
        "Footing + lignes droites",
        [effort(20, "easy", to=100), reps(4, 20, "s", "stride", 40, to=8)],
    ),
    Entry(
        "easy-hilly",
        Role.RUN_EASY,
        "Footing vallonné",
        [effort(30, "easy", to=90, note="sur terrain vallonné, sans accélérer dans les côtes")],
        [BASE, DEV],
    ),
    Entry("long-easy", Role.RUN_LONG, "Sortie longue", [effort(40, "easy", to=150)]),
    Entry(
        "long-progressive",
        Role.RUN_LONG,
        "Sortie longue progressive",
        [effort(45, "easy", to=120), effort(15, "marathon", to=45)],
        [DEV, SPE],
    ),
    Entry(
        "long-blocks",
        Role.RUN_LONG,
        "Sortie longue, blocs à allure course",
        [
            effort(30, "easy", to=75),
            reps(2, 10, "min", "race", 5, "min", value_max=25),
            effort(10, "easy", to=15),
        ],
        [SPE],
        ROAD + TRI,
    ),
    Entry(
        "long-race-30",
        Role.RUN_LONG,
        "Sortie longue, longs blocs à allure course",
        [
            effort(30, "easy", to=70),
            reps(2, 15, "min", "race", 5, "min", value_max=30, to=3),
            effort(10, "easy", to=15),
        ],
        [SPE],
        [RaceKind.MARATHON, RaceKind.LONG_ROAD],
    ),
    Entry(
        "long-race-finish",
        Role.RUN_LONG,
        "Sortie longue, fin à allure course",
        [effort(50, "easy", to=100), effort(15, "race", to=45), effort(5, "easy", to=10)],
        [SPE],
        [RaceKind.HALF, RaceKind.MARATHON, RaceKind.LONG_ROAD],
    ),
    Entry(
        "long-fartlek",
        Role.RUN_LONG,
        "Sortie longue variée",
        [
            effort(30, "easy", to=70),
            reps(4, 3, "min", "marathon", 3, "min", to=8),
            effort(10, "easy", to=20),
        ],
        [DEV],
    ),
    Entry(
        "long-trail",
        Role.RUN_LONG,
        "Sortie longue trail",
        [effort(45, "easy", to=240, note="avec du dénivelé, marche dans les pentes raides")],
        [DEV, SPE],
        OFF_ROAD,
        ["hill"],
    ),
    Entry(
        "long-taper",
        Role.RUN_LONG,
        "Sortie longue d'affûtage",
        [effort(30, "easy", to=60), effort(10, "race", to=20), effort(5, "easy", to=10)],
        [TAP],
    ),
]

BIKE_QUALITY = [
    bike(
        "threshold-8", "8 min au seuil", [DEV, SPE], reps(2, 8, "min", "threshold", 4, "min", to=5)
    ),
    bike("threshold-12", "12 min au seuil", [SPE], reps(2, 12, "min", "threshold", 5, "min", to=3)),
    bike(
        "over-under",
        "Seuil et relances",
        [DEV, SPE],
        reps(3, 5, "min", "threshold", 3, "min", to=6, note="30 s plus vite à chaque minute ronde"),
    ),
    bike("vo2-3", "3 min à PMA", [DEV], reps(3, 3, "min", "vo2", 3, "min", to=6)),
    bike("vo2-1", "1 min à PMA", [DEV], reps(6, 1, "min", "vo2", 1, "min", to=14)),
    bike("30-30", "30/30 à PMA", [DEV], reps(8, 30, "s", "vo2", 30, to=12, sets=2, set_rest=4)),
    bike("sprints", "Sprints courts", [BASE, TAP], reps(6, 10, "s", "sprint", 110, to=12)),
    bike(
        "hill-5",
        "5 min en bosse au seuil",
        [DEV, SPE],
        reps(3, 5, "min", "threshold", 4, "min", to=6, note="en montée"),
        gear=["hill"],
    ),
    bike(
        "tri-race",
        "15 min à allure course",
        [SPE, TAP],
        reps(1, 15, "min", "race", 4, "min", to=4),
        races=TRI,
    ),
    bike("tempo-15", "15 min au tempo", [BASE, DEV], reps(1, 15, "min", "tempo", 5, "min", to=4)),
    bike("taper", "Rappel d'intensité", [TAP], reps(3, 2, "min", "threshold", 3, "min", to=5)),
]
BIKE_OTHER = [
    Entry(
        "bike-easy",
        Role.BIKE_EASY,
        "Vélo souple",
        [effort(20, "easy", to=180, note="cadence autour de 90")],
    ),
    bike(
        "spin",
        "Vélocité",
        [BASE, DEV],
        reps(3, 3, "min", "spin", 2, "min", to=10),
        role=Role.BIKE_EASY,
        warm=(10, 20),
    ),
    bike(
        "one-leg",
        "Pédalage sur une jambe",
        [BASE],
        reps(4, 30, "s", "spin", 60, to=10, note="une jambe après l'autre"),
        role=Role.BIKE_EASY,
        warm=(10, 30),
        gear=["trainer"],
    ),
    bike(
        "force",
        "Force, cadence basse",
        [BASE, DEV],
        reps(2, 5, "min", "force", 3, "min", to=6),
        role=Role.BIKE_EASY,
    ),
    bike(
        "tempo-8",
        "Petit tempo",
        [BASE, DEV, SPE],
        reps(1, 8, "min", "tempo", 3, "min", to=5),
        role=Role.BIKE_EASY,
    ),
    bike(
        "endurance",
        "Endurance",
        [],
        effort(15, "endurance", to=120),
        role=Role.BIKE_EASY,
        warm=(10, 15),
    ),
    bike(
        "pickups",
        "Souple et accélérations",
        [SPE, TAP],
        reps(4, 1, "min", "tempo", 3, "min", to=8),
        role=Role.BIKE_EASY,
    ),
    Entry(
        "bike-long",
        Role.BIKE_LONG,
        "Vélo long",
        [effort(45, "endurance", to=300, note="cadence régulière")],
    ),
    Entry(
        "bike-long-hills",
        Role.BIKE_LONG,
        "Vélo long vallonné",
        [effort(60, "endurance", to=300, note="parcours vallonné, sans forcer dans les bosses")],
        [BASE, DEV],
        gear=["hill"],
    ),
    Entry(
        "bike-long-tempo",
        Role.BIKE_LONG,
        "Vélo long avec tempo",
        [
            effort(30, "endurance", to=120),
            reps(2, 10, "min", "tempo", 5, "min", value_max=25),
            effort(15, "endurance", to=60),
        ],
        [DEV, SPE],
    ),
    Entry(
        "bike-long-force",
        Role.BIKE_LONG,
        "Vélo long avec force",
        [
            effort(30, "endurance", to=120),
            reps(3, 5, "min", "force", 5, "min", to=6),
            effort(15, "endurance", to=60),
        ],
        [BASE, DEV],
    ),
    Entry(
        "bike-long-race",
        Role.BIKE_LONG,
        "Vélo long à allure course",
        [
            effort(30, "endurance", to=100),
            reps(2, 15, "min", "race", 5, "min", value_max=40),
            effort(10, "easy", to=20),
        ],
        [SPE],
        TRI,
    ),
    Entry(
        "bike-test-ftp",
        Role.BIKE_QUALITY,
        "Test : 20 min à fond régulier",
        [
            effort(20, "easy"),
            reps(3, 1, "min", "spin", 1, "min"),
            effort(5, "easy"),
            effort(
                20,
                "threshold",
                note="le plus fort possible, régulier ; FTP = 95 % de la puissance moyenne",
            ),
            effort(10, "easy"),
        ],
        usage="manual",
        gear=["power"],
    ),
]

BRICKS = [
    Entry(
        "brick-easy",
        Role.BIKE_LONG,
        "Enchaînement vélo puis course",
        [
            effort(45, "endurance", to=240),
            effort(15, "easy", to=30, sport="run", note="dès la descente du vélo"),
        ],
        [DEV, SPE],
    ),
    Entry(
        "brick-tempo",
        Role.BIKE_LONG,
        "Enchaînement au tempo",
        [
            effort(30, "endurance", to=120),
            reps(2, 10, "min", "tempo", 5, "min", value_max=20),
            effort(10, "marathon", to=14, sport="run", note="dès la descente du vélo"),
        ],
        [SPE],
        TRI,
    ),
    Entry(
        "brick-race",
        Role.BIKE_QUALITY,
        "Enchaînement à allure course",
        [
            effort(15, "easy", to=20),
            effort(20, "race", to=60),
            effort(10, "race", to=20, sport="run", note="transition rapide"),
        ],
        [SPE],
        TRI,
    ),
    Entry(
        "brick-multi",
        Role.BIKE_QUALITY,
        "Double enchaînement",
        [
            effort(15, "easy"),
            effort(12, "tempo", to=20),
            effort(5, "half", to=8, sport="run"),
            effort(12, "tempo", to=20),
            effort(5, "half", to=8, sport="run"),
        ],
        [SPE],
        TRI,
        ["trainer"],
    ),
]

SWIM = [
    swim(
        "tech-catchup",
        "Technique : rattrapé",
        reps(3, 100, "m", "drill", 15, to=8, note="50 m rattrapé, 50 m crawl complet"),
        reps(2, 50, "m", "easy", 15, to=8, note="en pensant à l'allongement"),
        warm=warm_mixed,
        drills=drill("rattrapé devant"),
        pre=pre_kick("sur le côté, un bras devant"),
    ),
    swim(
        "tech-fists",
        "Technique : appuis",
        reps(3, 100, "m", "drill", 15, to=8, note="50 m poings fermés, 50 m mains ouvertes"),
        reps(2, 50, "m", "easy", 15, to=8, note="compter ses coups de bras"),
        warm=warm_fifties,
        drills=drill("godille devant"),
        pre=pre_kick(),
    ),
    swim(
        "tech-breath",
        "Technique : respiration",
        reps(3, 100, "m", "drill", 20, to=8, note="respiration tous les 3, puis 5 temps"),
        reps(2, 50, "m", "easy", 15, to=8, note="respirer du côté le moins naturel"),
        warm=warm_mixed,
        drills=drill("6 battements sur le côté, changement de bras"),
        pre=pre_kick("sur le côté"),
    ),
    swim(
        "tech-kick",
        "Technique : battements et gainage",
        reps(4, 50, "m", "drill", 15, to=12, note="25 m battements sur le côté, 25 m crawl"),
        reps(2, 100, "m", "easy", 15, to=6, note="corps gainé, battements réguliers"),
        warm=warm_legs,
        drills=drill("superman"),
        pre=pre_kick("planche, une longueur souple, une longueur tonique"),
        gear=["board"],
    ),
    swim(
        "tech-mix",
        "Technique et lignes rapides",
        reps(3, 100, "m", "drill", 15, to=8, note="un éducatif différent par longueur"),
        reps(2, 50, "m", "fast", 30, to=6, note="aller vite, retour souple"),
        warm=warm_mixed,
        drills=drill("un éducatif au choix"),
        pre=pre_kick(),
    ),
    swim(
        "end-300",
        "Endurance : 300 m",
        reps(1, 300, "m", "steady", 30, to=5),
        reps(2, 50, "m", "easy", 15, to=4, note="en allongeant"),
        warm=warm_mixed,
        drills=drill("rattrapé devant"),
        pre=pre_kick(),
    ),
    swim(
        "end-400",
        "Endurance : 400 m",
        reps(1, 400, "m", "steady", 30, to=4),
        reps(2, 50, "m", "easy", 15, to=4, note="en allongeant"),
        warm=warm_fifties,
        drills=drill("poings fermés"),
        pre=pre_pull(),
        gear=["pull"],
    ),
    swim(
        "end-200",
        "Endurance : 200 m",
        reps(2, 200, "m", "steady", 20, to=7),
        reps(2, 50, "m", "pull", 15, to=4, note="en allongeant"),
        warm=warm_legs,
        drills=drill("6 battements sur le côté, changement de bras"),
        pre=pre_build(),
        gear=["pull"],
    ),
    swim(
        "end-pyramid",
        "Endurance : pyramide",
        effort(50, "steady", "m", to=200),
        effort(100, "steady", "m", to=300),
        effort(200, "steady", "m", to=500),
        effort(100, "steady", "m", to=300),
        effort(50, "steady", "m", to=200),
        warm=warm_mixed,
        drills=drill("bras tendu devant, l'autre travaille"),
        pre=pre_build(),
    ),
    swim(
        "end-continuous",
        "Endurance : nage continue",
        effort(500, "steady", "m", to=3000, note="sans s'arrêter"),
        warm=warm_fifties,
        drills=drill("rattrapé devant", to=4),
        phases=[BASE, DEV, SPE],
    ),
    swim(
        "force-100",
        "Force : pull et plaquettes",
        reps(4, 100, "m", "pull", 20, to=12, note="pull et plaquettes"),
        reps(2, 50, "m", "easy", 15, to=6, note="sans matériel, retrouver l'appui"),
        warm=warm_mixed,
        drills=drill("godille devant"),
        pre=pre_build(),
        gear=["pull", "paddles"],
    ),
    swim(
        "force-200",
        "Force : 200 m en pull",
        reps(2, 200, "m", "pull", 30, to=6, note="pull et plaquettes"),
        reps(2, 50, "m", "easy", 15, to=6, note="sans matériel, retrouver l'appui"),
        warm=warm_fifties,
        drills=drill("poings fermés"),
        pre=pre_kick(),
        gear=["pull", "paddles"],
    ),
    swim(
        "force-50",
        "Force : 50 m départ arrêté",
        reps(6, 50, "m", "pull", 20, to=16, note="départ sans pousser au mur"),
        reps(2, 100, "m", "easy", 15, to=5, note="sans matériel, retrouver l'appui"),
        warm=warm_legs,
        drills=drill("godille en bas, poussée arrière"),
        pre=pre_build(),
        phases=[BASE, DEV],
        gear=["pull", "paddles"],
    ),
    swim(
        "css-100",
        "Seuil : 100 m",
        reps(5, 100, "m", "threshold", 20, to=14),
        warm=warm_mixed,
        drills=drill("poings fermés"),
        pre=pre_pull(),
        phases=[BASE, DEV, SPE],
        gear=["pull"],
    ),
    swim(
        "css-200",
        "Seuil : 200 m",
        reps(2, 200, "m", "threshold", 20, to=6),
        reps(2, 50, "m", "easy", 15, to=4, note="en allongeant"),
        warm=warm_fifties,
        drills=drill("rattrapé devant"),
        pre=pre_build(),
        phases=[DEV, SPE],
    ),
    swim(
        "css-400",
        "Seuil : 400 m",
        reps(1, 400, "m", "threshold", 40, to=3),
        reps(2, 50, "m", "steady", 15, to=6, note="même allure, une respiration plus ample"),
        warm=warm_mixed,
        drills=drill("6 battements sur le côté, changement de bras"),
        pre=pre_pull(),
        phases=[DEV, SPE],
        gear=["pull"],
    ),
    swim(
        "css-broken",
        "Seuil : 300 m fractionnés",
        reps(4, 50, "m", "threshold", 10, to=8, sets=2, set_rest=1),
        reps(1, 100, "m", "threshold", 20, to=6),
        warm=warm_legs,
        drills=drill("bras tendu devant, l'autre travaille"),
        pre=pre_build(),
        phases=[DEV, SPE],
    ),
    swim(
        "fast-50",
        "Vitesse : 50 m",
        reps(4, 50, "m", "fast", 30, to=16),
        reps(2, 100, "m", "easy", 15, to=5, note="récupération, en allongeant"),
        warm=warm_mixed,
        drills=drill("crawl en fréquence"),
        pre=pre_kick("une longueur souple, une longueur tonique"),
        phases=[DEV, SPE, TAP],
    ),
    swim(
        "fast-25",
        "Vitesse : 25 m",
        reps(4, 50, "m", "sprint", 35, to=10, note="aller à fond, retour souple"),
        reps(2, 100, "m", "easy", 15, to=7, note="récupération, en allongeant"),
        warm=warm_legs,
        drills=drill("crawl tête hors de l'eau"),
        pre=pre_kick("une longueur souple, une longueur tonique"),
        phases=[DEV, TAP],
    ),
    swim(
        "fast-100",
        "Vitesse : 100 m",
        reps(3, 100, "m", "fast", 45, to=9),
        reps(2, 50, "m", "easy", 20, to=8, note="récupération, en allongeant"),
        warm=warm_fifties,
        drills=drill("poings fermés, en fréquence"),
        pre=pre_build(),
        phases=[SPE],
    ),
    swim(
        "race",
        "Allure course et départ rapide",
        reps(4, 50, "m", "fast", 15, to=6, note="comme un départ"),
        effort(300, "threshold", "m", to=1200, note="enchaîner sans pause"),
        warm=warm_mixed,
        drills=drill("crawl tête hors de l'eau"),
        pre=pre_build(),
        phases=[SPE, TAP],
        races=TRI,
    ),
    swim(
        "open",
        "Eau libre : repérage",
        reps(4, 100, "m", "steady", 15, to=16, note="lève la tête toutes les 6 respirations"),
        warm=warm_fifties,
        drills=drill("crawl tête hors de l'eau"),
        phases=[SPE],
        races=TRI,
    ),
    Entry(
        "swim-test-400",
        Role.SWIM,
        "Test : 400 m et 200 m",
        [
            effort(300, "easy", "m", to=400),
            reps(4, 50, "m", "steady", 15),
            effort(400, "fast", "m", note="à fond régulier, chrono à noter"),
            effort(300, "easy", "m", note="récupération"),
            effort(200, "fast", "m", note="à fond régulier, chrono à noter"),
            effort(100, "easy", "m", to=200),
        ],
        usage="manual",
    ),
]

STRENGTH = [
    Entry(
        "str-legs",
        Role.STRENGTH,
        "Renfo jambes et gainage",
        [
            exercise("Squats", 3, 15),
            exercise("Fentes alternées", 3, 12),
            exercise("Montées sur pointes", 3, 20),
            exercise("Planche", 3, 40, "s"),
        ],
    ),
    Entry(
        "str-upper",
        Role.STRENGTH,
        "Renfo haut du corps",
        [
            exercise("Pompes", 3, 12),
            exercise("Tirage élastique", 3, 15),
            exercise("Gainage latéral", 3, 30, "s", note="de chaque côté"),
            exercise("Superman", 3, 12),
        ],
        gear=["band"],
    ),
    Entry(
        "str-full",
        Role.STRENGTH,
        "Renfo général",
        [
            exercise("Squats", 3, 12),
            exercise("Pompes", 3, 10),
            exercise("Pont fessier", 3, 15),
            exercise("Planche", 3, 45, "s"),
        ],
    ),
    Entry(
        "str-core",
        Role.STRENGTH,
        "Gainage complet",
        [
            exercise("Planche", 4, 45, "s"),
            exercise("Gainage latéral", 4, 30, "s", note="de chaque côté"),
            exercise("Dead bug", 3, 12),
            exercise("Pont fessier", 3, 15),
        ],
    ),
    Entry(
        "str-run",
        Role.STRENGTH,
        "Renfo coureur",
        [
            exercise("Fentes bulgares", 3, 10, note="par jambe"),
            exercise("Mollets sur une jambe", 3, 15, note="par jambe"),
            exercise("Pont fessier sur une jambe", 3, 10, note="par jambe"),
            exercise("Planche", 3, 45, "s"),
        ],
    ),
    Entry(
        "str-swim",
        Role.STRENGTH,
        "Renfo nageur",
        [
            exercise("Rotations d'épaule à l'élastique", 3, 15),
            exercise("Tirage élastique", 3, 15),
            exercise("Pompes", 3, 10),
            exercise("Superman", 3, 12),
        ],
        gear=["band"],
    ),
    Entry(
        "str-plyo",
        Role.STRENGTH,
        "Pliométrie douce",
        [
            exercise("Corde à sauter", 4, 30, "s"),
            exercise("Squats sautés", 3, 8, rest=60),
            exercise("Foulées bondissantes", 3, 10, rest=60),
            exercise("Planche", 3, 40, "s"),
        ],
        [BASE, DEV],
    ),
    Entry(
        "str-mobility",
        Role.STRENGTH,
        "Mobilité et chaîne postérieure",
        [
            exercise("Soulevé de terre jambes tendues", 3, 12),
            exercise("Pont fessier", 3, 15),
            exercise("Mobilité de hanche", 2, 60, "s"),
            exercise("Étirement des fléchisseurs", 2, 60, "s"),
        ],
    ),
]

# Longues distances : ultra, triathlons du half au XXL, week-ends chocs. Aucune source pour le
# détail des séries ; les thèmes viennent d'articles d'entraînement (30/11/2026).
LONG_DISTANCE = [
    Entry(
        "ultra-long",
        Role.RUN_LONG,
        "Sortie très longue",
        [effort(90, "easy", to=420, note="allure de course, marche dès que la pente raidit")],
        [DEV, SPE],
        [RaceKind.ULTRA],
        ["hill"],
    ),
    run(
        "ultra-hike",
        "Marche rapide en côte",
        [BASE, DEV, SPE],
        reps(3, 6, "min", "hill", 3, "min", to=8, note="en marchant fort, descente souple"),
        races=[RaceKind.ULTRA],
        gear=["hill"],
    ),
    run(
        "ultra-descent",
        "Descentes",
        [DEV, SPE],
        reps(4, 3, "min", "descent", 3, "min", to=10, note="pas courts et relâchés"),
        races=TRAILS,
        gear=["hill"],
    ),
    run(
        "ultra-climb",
        "Longues côtes",
        [DEV, SPE],
        reps(2, 12, "min", "hill", 5, "min", to=4, note="course ou marche, effort constant"),
        races=[RaceKind.ULTRA],
        gear=["hill"],
    ),
    Entry(
        "ultra-fuel",
        Role.RUN_LONG,
        "Sortie longue avec ravitaillement",
        [effort(75, "easy", to=300, note="mange et bois comme en course, toutes les 30 min")],
        [DEV, SPE],
        VERY_LONG,
    ),
    Entry(
        "ultra-night",
        Role.RUN_LONG,
        "Sortie longue de nuit",
        [effort(60, "easy", to=240, note="à la frontale, avec le matériel de la course")],
        [SPE],
        VERY_LONG,
    ),
    Entry(
        "ultra-technical",
        Role.RUN_LONG,
        "Sortie longue, terrain technique",
        [effort(60, "easy", to=240, note="sentiers techniques, regarde loin devant")],
        [DEV, SPE],
        TRAILS,
        ["hill"],
    ),
    Entry(
        "ultra-tired",
        Role.RUN_EASY,
        "Footing jambes fatiguées",
        [effort(35, "easy", to=120, note="très souple, pour courir sur la fatigue")],
        [DEV, SPE],
        VERY_LONG,
    ),
    Entry(
        "tri-bike-race",
        Role.BIKE_LONG,
        "Vélo très long à allure course",
        [
            effort(45, "endurance", to=120),
            reps(2, 20, "min", "race", 10, "min", value_max=60, to=3),
            effort(15, "easy", to=30),
        ],
        [SPE],
        LONG_TRI,
    ),
    Entry(
        "tri-brick-long",
        Role.BIKE_LONG,
        "Long enchaînement",
        [
            effort(75, "endurance", to=270),
            effort(20, "easy", to=60, sport="run", note="dès la descente du vélo"),
        ],
        [DEV, SPE],
        LONG_TRI,
    ),
    Entry(
        "tri-brick-race",
        Role.BIKE_LONG,
        "Enchaînement à allure course",
        [
            effort(30, "endurance", to=75),
            reps(2, 15, "min", "race", 5, "min", value_max=45),
            effort(10, "marathon", to=15, sport="run", note="à l'allure prévue en course"),
            effort(5, "easy", to=30, sport="run"),
        ],
        [SPE],
        LONG_TRI,
    ),
    Entry(
        "tri-fuel",
        Role.BIKE_LONG,
        "Vélo long avec ravitaillement",
        [effort(75, "endurance", to=360, note="mange et bois comme en course, toutes les 20 min")],
        [DEV, SPE],
        LONG_TRI,
    ),
    swim(
        "long-race",
        "Natation longue distance",
        effort(600, "steady", "m", to=3800, note="à l'allure de la course, sans s'arrêter"),
        warm=warm_fifties,
        drills=drill("crawl tête hors de l'eau", to=4),
        phases=[DEV, SPE],
        races=LONG_TRI,
    ),
    Entry(
        "tri-long-run",
        Role.RUN_LONG,
        "Sortie longue, fin à allure course",
        [effort(50, "easy", to=120), effort(10, "marathon", to=45, note="allure du jour J")],
        [SPE],
        LONG_TRI,
    ),
    # Posées par le constructeur dans les semaines de choc, jamais proposées ailleurs.
    Entry(
        "choc-run-1",
        Role.RUN_LONG,
        "Week-end choc, jour 1",
        [effort(60, "easy", to=480, note="terrain et allure de la course")],
        usage="manual",
    ),
    Entry(
        "choc-run-2",
        Role.RUN_LONG,
        "Week-end choc, jour 2",
        [effort(45, "easy", to=420, note="très souple, marche autant que tu veux")],
        usage="manual",
        hard=False,
    ),
    Entry(
        "choc-tri-1",
        Role.BIKE_LONG,
        "Week-end choc, jour 1",
        [effort(60, "endurance", to=420), effort(10, "easy", to=40, sport="run")],
        usage="manual",
    ),
    Entry(
        "choc-tri-2",
        Role.BIKE_LONG,
        "Week-end choc, jour 2",
        [effort(45, "easy", to=300), effort(10, "easy", to=60, sport="run", note="très souple")],
        usage="manual",
        hard=False,
    ),
]

# Swimrun : la nage se fait avec pull-buoy et plaquettes, souvent en combinaison, et s'enchaîne
# avec la course chaussures mouillées. Formats courants, sans source consultée, à faire relire.
SWIMRUN_SESSIONS = [
    swim(
        "swimrun-pull",
        "Swimrun : nage longue en pull et plaquettes",
        effort(800, "pull", "m", to=2500, note="pull-buoy et plaquettes, comme en course"),
        warm=warm_mixed,
        drills=drill("rattrapé devant", to=4),
        phases=[DEV, SPE],
        races=SWIMRUN,
        gear=["pull", "paddles"],
    ),
    swim(
        "swimrun-400",
        "Swimrun : 400 m soutenus en pull",
        reps(3, 400, "m", "threshold", 30, to=6, note="pull-buoy et plaquettes"),
        warm=warm_fifties,
        drills=drill("godille devant", to=4),
        pre=pre_pull(),
        phases=[SPE],
        races=SWIMRUN,
        gear=["pull", "paddles"],
    ),
    Entry(
        "swimrun-open",
        Role.SWIM,
        "Swimrun : eau libre en combinaison",
        [
            effort(10, "easy", to=15, note="mise à l'eau, le temps de s'habituer à la combinaison"),
            effort(
                1000,
                "steady",
                "m",
                to=3000,
                note="entre deux repères, la tête levée tous les 6 à 8 mouvements",
            ),
            effort(5, "easy", to=10),
        ],
        [SPE],
        SWIMRUN,
        ["open_water", "wetsuit"],
    ),
    Entry(
        "swimrun-swim-run",
        Role.SWIM,
        "Swimrun : nage puis course",
        [
            effort(10, "easy", to=15),
            effort(600, "steady", "m", to=1500, note="pull-buoy et plaquettes"),
            effort(
                15, "easy", to=40, sport="run", note="dès la sortie de l'eau, chaussures aux pieds"
            ),
        ],
        [DEV, SPE],
        SWIMRUN,
        ["pull", "paddles"],
    ),
    Entry(
        "swimrun-alternate",
        Role.SWIM,
        "Swimrun : alternances nage et course",
        [
            effort(10, "easy", sport="run"),
            effort(400, "steady", "m", to=800, sport="swim", note="en combinaison si possible"),
            effort(15, "easy", to=25, sport="run", note="chaussures mouillées, allure régulière"),
            effort(400, "steady", "m", to=800, sport="swim"),
            effort(15, "easy", to=25, sport="run", note="allure régulière"),
            effort(5, "easy", sport="run"),
        ],
        [SPE],
        SWIMRUN,
        ["open_water"],
    ),
]


def ready(entry: Entry) -> Entry:
    """Échauffement, retour au calme, nage et matériel posés comme sur la montre."""
    return replace(entry, blocks=garmin_ready(entry.blocks, entry.role))


ENTRIES: list[Entry] = [
    ready(entry)
    for entry in [
        *RUN_QUALITY,
        *RUN_OTHER,
        *BIKE_QUALITY,
        *BIKE_OTHER,
        *BRICKS,
        *SWIM,
        *STRENGTH,
        *LONG_DISTANCE,
        *SWIMRUN_SESSIONS,
    ]
]
BY_KEY = {entry.key: entry for entry in ENTRIES}

# Séances de dernier recours, hors banque : elles tiennent dans le plus petit créneau de leur
# rôle, donc le constructeur a toujours quelque chose à poser, même banque vidée.
FALLBACKS: dict[str, Entry] = {
    role: ready(entry)
    for role, entry in {
        Role.RUN_LONG: Entry("", Role.RUN_LONG, "Sortie longue", [effort(40, "easy", to=300)]),
        Role.RUN_QUALITY: Entry(
            "",
            Role.RUN_QUALITY,
            "Fartlek court",
            [
                effort(10, "easy", to=15),
                reps(6, 1, "min", "10k", 1, "min", to=8),
                effort(10, "easy"),
            ],
        ),
        Role.RUN_EASY: Entry("", Role.RUN_EASY, "Footing", [effort(15, "easy", to=180)]),
        Role.BIKE_LONG: Entry("", Role.BIKE_LONG, "Vélo long", [effort(40, "endurance", to=400)]),
        Role.BIKE_QUALITY: Entry(
            "",
            Role.BIKE_QUALITY,
            "Vélo, variations d'allure",
            [
                effort(10, "easy", to=20),
                reps(4, 2, "min", "threshold", 2, "min", to=8),
                effort(10, "easy"),
            ],
        ),
        Role.BIKE_EASY: Entry("", Role.BIKE_EASY, "Vélo souple", [effort(15, "easy", to=240)]),
        Role.SWIM: Entry("", Role.SWIM, "Natation", [effort(20, "easy", to=120)]),
        Role.STRENGTH: Entry(
            "",
            Role.STRENGTH,
            "Renfo",
            [Block(Kind.TEXT, value=15, value_max=60, note="Gainage, squats, fentes, pompes")],
        ),
    }.items()
}

# Semaine de la course principale : (jours avant la course, séance). Rappels courts, rien d'autre.
RACE_WEEK_RUN: list[tuple[int, Entry]] = [
    (5, Entry("", Role.RUN_EASY, "Footing", [effort(40, "easy")])),
    (
        3,
        Entry(
            "",
            Role.RUN_EASY,
            "Rappel d'allure",
            [effort(15, "easy"), reps(3, 1, "min", "race", 2, "min"), effort(8, "easy")],
        ),
    ),
    (
        1,
        Entry(
            "",
            Role.RUN_EASY,
            "Déblocage",
            [effort(15, "easy"), reps(4, 20, "s", "stride", 40)],
        ),
    ),
]
RACE_WEEK_TRI: list[tuple[int, Entry]] = [
    (
        5,
        Entry(
            "",
            Role.SWIM,
            "Natation souple",
            [effort(20, "easy"), reps(4, 50, "m", "fast", 30), effort(3, "easy")],
        ),
    ),
    (
        4,
        Entry(
            "",
            Role.BIKE_EASY,
            "Vélo souple",
            [effort(25, "easy"), reps(3, 1, "min", "tempo", 3, "min"), effort(10, "easy")],
        ),
    ),
    *RACE_WEEK_RUN[1:],
]
RACE_WEEK_RUN = [(days, ready(entry)) for days, entry in RACE_WEEK_RUN]
RACE_WEEK_TRI = [(days, ready(entry)) for days, entry in RACE_WEEK_TRI]
