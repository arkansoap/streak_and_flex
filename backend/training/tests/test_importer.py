"""Import par collage : ce qui se lit, et surtout ce qui n'est pas deviné."""

import re

import pytest

from training import blocks, importer
from training.models import ROLE_SPORT, Role, Sport


def read(text, sport=""):
    draft = importer.read_session(text, sport)
    sport = ROLE_SPORT[draft.role]
    return draft, [blocks.block_text(b, sport) for b in draft.blocks]


@pytest.mark.parametrize(
    ("text", "role", "expected"),
    [
        (
            "20' EF + 3x3 km AS42 (R=3') + 10' RC",
            Role.RUN_QUALITY,
            ["Échauffement : 20' souple", "3 × 3 km à allure marathon", "Retour au calme : 10'"],
        ),
        ("3x10' à seuil R=2'", Role.RUN_QUALITY, ["3 × 10' au seuil"]),
        ("6 x 1000m allure 10 R=1’30", Role.RUN_QUALITY, ["6 × 1 000 m à allure 10 km"]),
        ("10x400m VMA (r=200m)", Role.RUN_QUALITY, ["10 × 400 m à 95 % de VMA"]),
        ("10 x 1' en côte récup 1'30", Role.RUN_QUALITY, ["10 × 1' en côte"]),
        ("5 x 3' seuil R=1' trot", Role.RUN_QUALITY, ["5 × 3' au seuil"]),
        ("Footing 45'", Role.RUN_EASY, ["45' souple"]),
        ("45 à 60' souple", Role.RUN_EASY, ["45 à 60' souple"]),
        ("SL 1h30 EF", Role.RUN_LONG, ["90' souple"]),
        ("10 km souple", Role.RUN_EASY, ["10 km souple"]),
        (
            "Sortie longue 1h45 dont 2x20' AS42",
            Role.RUN_LONG,
            ["65' souple", "2 × 20' à allure marathon"],
        ),
        (
            "Natation : 400 souple, 8 à 12 x 100 pull R=20s, 200 souple",
            Role.SWIM,
            ["Échauffement : 400 m souple", "8 à 12 × 100 m en pull", "Retour au calme : 200 m"],
        ),
        ("12x100 au seuil départ 2'00", Role.SWIM, ["12 × 100 m au seuil"]),
        (
            "Vélo\n15' souple\n3 à 5 x 8' au seuil R 4'\n10' souple",
            Role.BIKE_QUALITY,
            ["Échauffement : 15' souple", "3 à 5 × 8' au seuil", "Retour au calme : 10'"],
        ),
        (
            "Vélo long : 2h de vélo en endurance puis 20' de CAP souple",
            Role.BIKE_LONG,
            ["120' en endurance", "Course à pied : 20' souple"],
        ),
        (
            "Renfo : Squats 3x15, Planche : 3 x 45s R=30s, 3 x 12 pompes",
            Role.STRENGTH,
            ["Squats : 3 × 15", "Planche : 3 × 45 s, R = 30 s", "Pompes : 3 × 12"],
        ),
    ],
)
def test_common_notations(text, role, expected):
    draft, lines = read(text)
    assert draft.role == role
    assert draft.unread == []
    assert len(lines) == len(expected)
    for line, start in zip(lines, expected, strict=True):
        assert line.startswith(start), line


@pytest.mark.parametrize(
    ("text", "rest", "unit", "sets", "set_rest"),
    [
        ("10x400m VMA R=1'15", 1.25, "min", 1, 0),
        ("10x400m VMA (r=200m)", 200, "m", 1, 0),
        ("8x1' R=45\"", 45, "s", 1, 0),
        ("8x1' r 45s", 45, "s", 1, 0),
        ('10 x 30"/30" VMA', 30, "s", 1, 0),
        ('2x(10x30"/30") VMA R=3\'', 30, "s", 2, 3),
        ("2 x 5 x 200 m VMA r=1' R=3'", 1, "min", 2, 3),
        ("2 séries de 8 x 30''/30'' VMA", 30, "s", 2, 0),
        ("5x1km, récup 2 min sur piste", 2, "min", 1, 0),
    ],
)
def test_rests(text, rest, unit, sets, set_rest):
    draft, _ = read(text, Sport.RUN)
    (block,) = draft.blocks
    assert (block.rest, block.rest_unit, block.sets, block.set_rest) == (rest, unit, sets, set_rest)


@pytest.mark.parametrize(
    "text",
    [
        "étirements",
        "5 x 3' + ???",
        "1h45 dont 2h au seuil",
        "20' puis on verra 3x2x",
        "6 x 400 m en 1'30 puis 200 m en 45\"",
    ],
)
def test_what_is_not_understood_stays_as_text(text):
    draft, _ = read(text, Sport.RUN)
    assert draft.unread


def test_nothing_is_lost():
    """Chaque nombre du texte collé se retrouve dans un bloc, une fois les unités ramenées."""
    texts = [
        "20' EF + 3x3 km AS42 (R=3') + 10' RC",
        "6 x 400 m en 1'30 R=45\"",
        "12 x 200 m à 85 % VMA R=1'",
        "Vélo : 20' souple, 4x6' à 240 W R=3', 10' souple",
        "Natation : 300 éch, 6x50 éduc, 10x100 départ 1'50, 200 calme",
        "2 x 20' à 4'10/km R=5'",
        "Test 20 min cadence 95",
    ]
    for text in texts:
        draft, lines = read(text)
        output = " ".join(lines).replace(" 000", "000") + draft.title
        for number in re.findall(r"\d+", re.sub(r"(?i)as ?\d+", "", text)):
            assert re.search(rf"(?<!\d){int(number)}(?!\d)|{number}", output), (text, number, lines)


def test_swim_kick_is_read():
    draft, lines = read("300 souple, 4x50 battements planche R=15s, 4x50 éduc rattrapé", Sport.SWIM)
    assert [b.zone for b in draft.blocks] == ["easy", "kick", "drill"]
    assert "planche" in lines[1] and "rattrapé" in lines[2]


def test_guessed_intensity_is_reported():
    draft, _ = read("4x5' R=2'", Sport.RUN)
    assert draft.guessed == ["4x5' R=2'"]
    assert read("4x5' seuil R=2'", Sport.RUN)[0].guessed == []


def test_titles():
    assert read("Côtes : 20' échauffement, 10 x 1' en côte")[0].title == "Côtes"
    assert read("Séance piste\n20' souple\n5x1 km seuil")[0].title == "Séance piste"
    assert read('2x(10x30"/30") VMA')[0].title == "2 × 10 × 30 s à 95 % de VMA"
    assert read("Footing 45'")[0].title == "Footing 45'"


def test_split_by_line_or_by_paragraph():
    text = "Footing 45'\n10x400m VMA\n\nSL 1h30"
    assert len(importer.read(text, per_line=True)) == 3
    assert len(importer.read(text)) == 2


def test_random_text_never_breaks_the_reader():
    import random

    rng = random.Random(7)
    pieces = (
        "3x 10' 400m ( ) R= /30\" + , ; : à puis dont souple VMA 1h 12 km \n - 0 x 2 pull".split(
            " "
        )
    )
    for _ in range(3000):
        text = " ".join(rng.choices(pieces, k=rng.randint(1, 14))).strip()
        for sport in ("", "run", "bike", "swim", "strength"):
            if not text.strip():
                continue
            draft = importer.read_session(text, sport)
            for block in draft.blocks:
                blocks.block_text(block, ROLE_SPORT[draft.role])
            assert len(draft.title) <= 120


def test_send_off_is_read():
    """« départ 1'50 » : un départ fixe pour la montre, pas une note."""
    draft, lines = read("10x100 au seuil départ 1'50", Sport.SWIM)
    (block,) = draft.blocks
    assert (block.rest_mode, block.rest, block.rest_unit) == ("sendoff", 1 + 50 / 60, "min")
    assert "départ toutes les 1'50" in lines[0]
    # Une récupération écrite à côté reste la récupération ; le départ va en note.
    draft, _ = read("10x100 au seuil R=15s départ 1'50", Sport.SWIM)
    assert draft.blocks[0].rest_mode == "" and "départ" in draft.blocks[0].note
