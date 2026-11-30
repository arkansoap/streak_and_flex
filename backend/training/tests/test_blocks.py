"""Blocs : durée, fourchettes, difficulté, texte ; et le catalogue d'origine, relu en entier."""

from dataclasses import replace

import pytest

from training import blocks, catalog
from training.blocks import NO_REFERENCES, Block, BlockError, Kind, References
from training.catalog import effort, exercise, reps
from training.models import ROLE_SPORT, Phase, RaceKind, Role, Sport


def test_duration_counts_rests_between_repetitions_only():
    items = [effort(20, "easy"), reps(3, 10, "min", "threshold", 2, "min"), effort(10, "easy")]
    # 20 + 3 × 10 + 2 × 2 + 10 = 64, arrondi aux cinq minutes du dessus.
    assert blocks.total_minutes(items, Role.RUN_QUALITY) == 65


def test_sets_and_their_rest():
    one = reps(10, 30, "s", "vma", 30, sets=2, set_rest=3)
    # 2 × 10 × 30 s d'effort, 2 × 9 × 30 s de récupération, 3 min entre les séries.
    assert blocks.block_minutes(one, Sport.RUN) == pytest.approx(10 + 9 + 3)


def test_distance_uses_the_pace():
    four = [effort(4, "10k", "km")]
    fast, slow = References(run_10k=2280), References(run_10k=3600)
    assert blocks.total_minutes(four, Role.RUN_QUALITY, 0, fast) == 20
    assert blocks.total_minutes(four, Role.RUN_QUALITY, 0, slow) == 25


def test_fit_takes_the_largest_version_that_fits():
    items = [effort(300, "easy", "m", to=400), reps(8, 100, "m", "steady", 20, to=12)]
    durations = []
    for minutes in (10, 30, 35, 40, 60):
        fitted = blocks.fit(items, Role.SWIM, minutes)
        durations.append(blocks.total_minutes(fitted, Role.SWIM))
        assert all(b.value_max is None and b.reps_max is None for b in fitted)
    assert durations == sorted(durations)
    low, high = (blocks.total_minutes(items, Role.SWIM, t) for t in (0, 1))
    # Trop court : la plus petite version. Très long : la plus grande.
    assert durations[0] == low and durations[-1] == high
    assert low <= 35 and durations[2] <= 35


def test_ranges_give_round_values():
    long = effort(40, "easy", to=150)
    assert {blocks.resolve(long, t / 100).value % 5 for t in range(101)} == {0}
    swim = effort(300, "easy", "m", to=800)
    assert {blocks.resolve(swim, t / 100).value % 100 for t in range(101)} == {0}
    odd = effort(12, "easy", to=20)
    assert blocks.resolve(odd, 1).value == 20
    assert all(blocks.resolve(odd, t / 100).value % 1 == 0 for t in range(101))


@pytest.mark.parametrize(
    ("role", "items", "level"),
    [
        (Role.RUN_EASY, [effort(60, "easy")], "easy"),
        (Role.RUN_QUALITY, [reps(3, 10, "min", "threshold", 2, "min")], "hard"),
        (Role.BIKE_EASY, [effort(60, "easy")], "easy"),
        (Role.BIKE_EASY, [reps(3, 8, "min", "tempo", 3, "min")], "moderate"),
        (Role.BIKE_EASY, [reps(5, 3, "min", "vo2", 2, "min")], "hard"),
        # Une natation rapide ne charge pas les jambes : elle n'empêche rien le lendemain.
        (Role.SWIM, [reps(20, 100, "m", "fast", 30)], "moderate"),
        (Role.STRENGTH, [exercise("Squats", 3, 15)], "easy"),
        # Enchaînement : c'est la course à pied qui le rend dur.
        (Role.BIKE_LONG, [effort(60, "endurance"), effort(20, "10k", sport="run")], "hard"),
        (Role.RUN_EASY, [Block(Kind.TEXT, value=45, note="Libre")], "easy"),
    ],
)
def test_intensity(role, items, level):
    assert blocks.intensity(items, role) == level


def test_text_speaks_in_feeling_without_references():
    item = reps(8, 100, "m", "threshold", 20, to=12)
    assert blocks.block_text(item, Sport.SWIM) == "8 à 12 × 100 m au seuil (soutenu), R = 20 s"
    known = References(swim_400=450)
    assert "1'59/100 m" in blocks.block_text(item, Sport.SWIM, known)
    bike = effort(20, "threshold")
    assert blocks.block_text(bike, Sport.BIKE) == "20' au seuil (dur, quelques mots)"
    assert "230 à 260 W" in blocks.block_text(bike, Sport.BIKE, References(ftp=250))
    run = effort(3, "10k", "km")
    assert "3'48/km" in blocks.block_text(run, Sport.RUN, References(run_10k=2280))


def test_brick_names_its_second_sport():
    item = effort(20, "easy", sport="run")
    assert blocks.block_text(item, Sport.BIKE).startswith("Course à pied : 20'")


@pytest.mark.parametrize(
    ("items", "words"),
    [
        ([], "au moins un bloc"),
        ([effort(0, "easy")], "Bloc 1"),
        ([effort(20, "")], "choisis une intensité"),
        ([effort(20, "vo2")], "choisis une intensité"),
        ([effort(20, "easy", to=10)], "plus petit que le minimum"),
        ([reps(8, 1, "min", "10k", 1, to=4)], "maximum de répétitions"),
        ([Block(Kind.TEXT, note="Sans durée")], "pas de durée"),
        ([Block(Kind.TEXT, value=30)], "écris le texte"),
        ([effort(20, "easy"), exercise("", 3, 10)], "Bloc 2 : nomme"),
        ([effort(700, "easy")], "dépasse"),
        ([replace(effort(20, "easy"), unit="reps")], "une durée ou une distance"),
    ],
)
def test_incoherent_sessions_are_explained(items, words):
    with pytest.raises(BlockError, match=words):
        blocks.check(items, Role.RUN_QUALITY)


def test_blocks_survive_a_trip_through_json():
    for entry in catalog.ENTRIES:
        assert [Block.of(b.to_dict()) for b in entry.blocks] == entry.blocks


def test_catalog_is_sound():
    assert len(catalog.BY_KEY) == len(catalog.ENTRIES)
    for entry in catalog.ENTRIES:
        blocks.check(entry.blocks, entry.role)
        assert len(entry.key) <= 40 and len(entry.title) <= 120
        if entry.role in (Role.BIKE_EASY, Role.BIKE_LONG, Role.SWIM, Role.STRENGTH, Role.RUN_EASY):
            assert not entry.is_hard, entry.title


def test_catalog_covers_every_sport():
    count = {sport: 0 for sport in (Sport.RUN, Sport.BIKE, Sport.SWIM, Sport.STRENGTH)}
    for entry in catalog.ENTRIES:
        count[ROLE_SPORT[entry.role]] += 1
    assert count[Sport.RUN] >= 30 and count[Sport.BIKE] >= 20
    assert count[Sport.SWIM] >= 20 and count[Sport.STRENGTH] >= 8


@pytest.mark.parametrize("race", RaceKind.values)
def test_every_race_has_its_specific_sessions(race):
    found = [
        e
        for e in catalog.ENTRIES
        if e.role == Role.RUN_QUALITY and e.races and e.usable(Phase.SPECIFIC, race)
    ]
    assert len(found) >= 3


def test_fallbacks_fit_the_smallest_slot():
    from training.builder import MIN_MINUTES

    for role, smallest in MIN_MINUTES.items():
        assert catalog.FALLBACKS[role].bounds(NO_REFERENCES)[0] <= smallest
        slow = References(run_10k=4200, swim_400=720)
        assert catalog.FALLBACKS[role].bounds(slow)[0] <= smallest
