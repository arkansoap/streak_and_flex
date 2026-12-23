"""Séances en étapes Garmin : champs des blocs, groupes, vue montre, conversion, API."""

from dataclasses import replace
from datetime import date, timedelta

import pytest

from config.api import api
from config.testing import LoggedInClient
from training import blocks, catalog, exercises, steps
from training.blocks import Block, BlockError, Kind, References, Step
from training.catalog import effort, exercise, reps
from training.models import Phase, Plan, Role, Sport, Week

REFS = References(run_10k=2400, swim_400=360, ftp=250)
client = LoggedInClient(api)


def group(rounds, *inner, **more) -> Block:
    return Block(Kind.GROUP, reps=rounds, steps=tuple(inner), **more)


def move(name, value, unit="reps") -> Block:
    """Un exercice d'une seule série, comme dans un circuit."""
    return Block(Kind.EXERCISE, name=name, value=value, unit=unit)


def flat(items):
    """Les étapes de la vue montre, groupes dépliés, avec leur profondeur."""
    for item in items:
        yield item
        yield from flat(item.get("steps", []))


# --- Modèle -------------------------------------------------------------------------


def test_round_trip_keeps_groups_and_garmin_fields():
    one = group(3, effort(400, "fast", "m", stroke="back"), rest=30, rest_mode="lap")
    back = Block.of(one.to_dict())
    assert back == one and isinstance(back.steps, tuple)
    # Un bloc écrit avant les étapes se relit avec des champs Garmin vides.
    old = {"kind": "effort", "zone": "easy", "value": 20, "unit": "min"}
    assert Block.of(old).step == "" and Block.of(old).steps == ()


def test_group_duration_intensity_and_text():
    body = group(5, effort(1, "vma", "km"), effort(200, "easy", "m"), rest=2, rest_unit="min")
    items = [effort(20, "easy", step=Step.WARMUP), body, effort(10, "easy", step=Step.COOLDOWN)]
    one_round = blocks.block_minutes(effort(1, "vma", "km"), Sport.RUN) + blocks.block_minutes(
        effort(200, "easy", "m"), Sport.RUN
    )
    expected = 20 + 5 * one_round + 4 * 2 + 10
    assert blocks.total_minutes(items, Role.RUN_QUALITY) == blocks.ceil5(expected)
    assert blocks.intensity(items, Role.RUN_QUALITY) == "hard"
    assert blocks.focus(items, Role.RUN_QUALITY) == "vma"
    text = blocks.lines(items, Role.RUN_QUALITY)
    assert text[0].startswith("Échauffement : 20'")
    assert text[1].startswith("5 fois : [1 km") and "entre les tours : 2'" in text[1]
    assert text[2].startswith("Retour au calme : 10'")


def test_group_ranges_and_swim_meters():
    body = group(2, effort(100, "fast", "m", to=200), reps_max=4)
    assert blocks.swim_meters([body], 0) == 200
    assert blocks.swim_meters([body], 1) == 800


@pytest.mark.parametrize(
    ("item", "words"),
    [
        (group(2), "au moins une étape"),
        (group(2, group(2, effort(10, "easy"))), "pas d'autre groupe"),
        (replace(effort(10, "easy"), steps=(effort(5, "easy"),)), "seul un groupe"),
        (reps(4, 100, "m", "fast", 100, rest_unit="m", rest_mode="sendoff"), "départ fixe"),
        (replace(effort(10, "easy"), target="feel"), "cette cible"),
        (replace(effort(10, "easy"), stroke="back"), "qu'en natation"),
        (replace(effort(10, "easy"), cadence=90), "qu'à vélo"),
    ],
)
def test_bad_garmin_fields_are_refused(item, words):
    with pytest.raises(BlockError, match=words):
        blocks.check([item], Role.RUN_QUALITY)


def test_cadence_target_needs_a_cadence():
    with pytest.raises(BlockError, match="cadence visée"):
        blocks.check([replace(effort(10, "tempo"), target="cadence")], Role.BIKE_QUALITY)
    blocks.check([replace(effort(10, "force"), target="cadence")], Role.BIKE_QUALITY)
    blocks.check([replace(effort(10, "tempo"), cadence=85, cadence_max=95)], Role.BIKE_QUALITY)


def test_sendoff_counts_the_cycle():
    # 5 × 100 m, départ toutes les 3 min : 4 cycles complets puis la dernière nage.
    one = reps(5, 100, "m", "steady", 3, "min", rest_mode="sendoff")
    swim_100 = blocks.work_minutes(effort(100, "steady", "m"), Sport.SWIM)
    assert blocks.block_minutes(one, Sport.SWIM) == pytest.approx(4 * 3 + swim_100)
    # Un départ plus court que la nage : la répétition dure ce qu'elle dure.
    tight = replace(one, rest=1)
    assert blocks.block_minutes(tight, Sport.SWIM) == pytest.approx(5 * swim_100)


# --- Vue montre ---------------------------------------------------------------------


def test_run_session_on_the_watch():
    items = [
        effort(20, "easy", step=Step.WARMUP),
        reps(3, 10, "min", "threshold", 2, "min"),
        replace(effort(10, "easy", step=Step.COOLDOWN), lap=True),
    ]
    shown = steps.watch(items, Role.RUN_QUALITY, REFS)
    warm, series, calm = shown["steps"]
    assert warm["type"] == "warmup" and warm["end"] == {
        "kind": "time",
        "value": 1200,
        "max": None,
        "text": "20'",
    }
    # Souple : 1,25 à 1,35 fois l'allure 10 km (4'00) ; seuil : 4'05 ± 2 %, arrondi à 5 s.
    assert (warm["target"]["low"], warm["target"]["high"]) == (300, 325)
    assert series["kind"] == "repeat" and series["times"] == 3
    work, rest = series["steps"]
    assert work["type"] == "active" and work["target"]["kind"] == "pace"
    assert (work["target"]["low"], work["target"]["high"]) == (240, 250)
    assert rest["type"] == "recovery" and rest["end"]["value"] == 120
    assert rest["target"]["kind"] == "none"
    assert calm["type"] == "cooldown" and calm["end"]["kind"] == "lap"
    assert shown["warnings"] == []


def test_without_benchmarks_the_watch_says_so():
    shown = steps.watch([effort(30, "threshold")], Role.RUN_QUALITY)
    assert shown["steps"][0]["target"]["kind"] == "none"
    assert "10 km" in shown["warnings"][0]
    hill = steps.watch([effort(5, "hill")], Role.RUN_QUALITY, REFS)["steps"][0]
    assert hill["target"]["kind"] == "none"


def test_heart_rate_target():
    item = replace(effort(30, "threshold"), target="hr")
    target = steps.watch([item], Role.RUN_QUALITY, REFS)["steps"][0]["target"]
    assert target == {"kind": "hr", "low": 4, "high": 4, "text": "zone cardio 4"}


def test_bike_power_and_cadence():
    force = steps.watch([effort(5, "force")], Role.BIKE_QUALITY, REFS)["steps"][0]
    # 75 à 88 % de 250 W, arrondis à 5 W ; la cadence de la force en cible secondaire.
    assert (force["target"]["kind"], force["target"]["low"], force["target"]["high"]) == (
        "power",
        190,
        220,
    )
    assert (force["target2"]["low"], force["target2"]["high"]) == (50, 60)
    tempo = steps.watch([effort(5, "tempo")], Role.BIKE_QUALITY, REFS)["steps"][0]
    assert tempo["target2"] is None
    chosen = replace(effort(5, "tempo"), target="cadence", cadence=85, cadence_max=95)
    only = steps.watch([chosen], Role.BIKE_QUALITY, REFS)["steps"][0]
    assert only["target"]["kind"] == "cadence" and only["target2"] is None
    no_ftp = steps.watch([effort(5, "tempo")], Role.BIKE_QUALITY)
    assert no_ftp["steps"][0]["target"]["text"] == "76 à 90 % de FTP"
    assert "FTP" in no_ftp["warnings"][0]


def test_swim_strokes_gear_and_rests():
    items = [
        reps(4, 50, "m", "drill", 15),
        reps(4, 100, "m", "pull", 1.83, "min", rest_mode="sendoff"),
        replace(effort(200, "kick", "m"), equipment="fins"),
        replace(effort(100, "easy", "m"), stroke="mixed"),
        reps(3, 100, "m", "fast", 20, rest_mode="lap"),
    ]
    shown = steps.watch(items, Role.SWIM, REFS)["steps"]
    drill = shown[0]["steps"]
    assert drill[0]["stroke"] == "drill" and drill[1]["type"] == "rest"
    assert drill[1]["end"] == {"kind": "time", "value": 15, "max": None, "text": "15 s"}
    pull, cycle = shown[1]["steps"]
    assert pull["stroke"] == "free" and pull["equipment"] == "pull_buoy"
    assert pull["target"] == {
        "kind": "feel",
        "low": "moderate",
        "high": "moderate",
        "text": "consigne : modéré",
    }
    assert cycle["end"]["kind"] == "sendoff" and cycle["end"]["text"] == "départ toutes les 1'50"
    assert (shown[2]["stroke"], shown[2]["equipment"]) == ("kick", "fins")
    assert shown[3]["stroke"] == "mixed"
    assert shown[4]["steps"][1]["end"]["kind"] == "lap"


def test_sets_become_nested_repeats():
    item = reps(8, 30, "s", "vma", 30, sets=2, set_rest=3)
    outer = steps.watch([item], Role.RUN_QUALITY, REFS)["steps"][0]
    assert outer["times"] == 2
    inner, pause = outer["steps"]
    assert inner["times"] == 8 and pause["end"]["value"] == 180


def test_strength_uses_the_garmin_catalog():
    items = [
        replace(exercise("Squats", 3, 12), weight=8),
        exercise("Planche", 3, 45, "s"),
        exercise("Saut de grenouille", 2, 10),
    ]
    shown = steps.watch(items, Role.STRENGTH, REFS)
    squat = shown["steps"][0]["steps"][0]
    assert squat["exercise"] == "SQUAT/SQUAT" and squat["weight"] == 8
    assert squat["end"]["kind"] == "reps" and squat["label"] == "Squats"
    assert shown["steps"][1]["steps"][0]["end"]["kind"] == "time"
    unknown = shown["steps"][2]["steps"][0]
    assert unknown["exercise"] == "" and "Saut de grenouille" in unknown["note"]
    assert "catalogue Garmin" in shown["warnings"][0]


def test_group_and_text_on_the_watch():
    circuit = group(3, move("Pompes", 10), move("Squats", 15))
    circuit = replace(circuit, rest=60)
    items = [circuit, Block(Kind.TEXT, value=10, note="Étirements")]
    shown = steps.watch(items, Role.STRENGTH, REFS)["steps"]
    assert shown[0]["times"] == 3 and len(shown[0]["steps"]) == 3
    assert shown[0]["steps"][-1]["type"] == "rest"
    text = shown[1]
    assert text["type"] == "other" and text["end"]["kind"] == "lap" and text["note"] == "Étirements"


def test_brick_keeps_each_sport():
    entry = catalog.BY_KEY["brick-easy"]
    shown = steps.watch(entry.blocks, entry.role, REFS)["steps"]
    assert [s["sport"] for s in shown] == ["bike", "run"]
    assert shown[1]["target"]["kind"] == "pace"


def test_every_bank_session_reads_on_the_watch():
    for entry in catalog.ENTRIES:
        for refs in (REFS, References()):
            shown = steps.watch(entry.blocks, entry.role, refs)
            assert shown["steps"], entry.key
            for item in flat(shown["steps"]):
                if item["kind"] == "step":
                    assert item["end"]["kind"] in ("time", "distance", "reps", "lap", "sendoff")


# --- Conversion ---------------------------------------------------------------------


def test_bank_quality_sessions_have_warmup_and_cooldown():
    for entry in catalog.ENTRIES:
        if entry.key.startswith("run-") and entry.role == Role.RUN_QUALITY:
            assert entry.blocks[0].step == Step.WARMUP, entry.key
            assert entry.blocks[-1].step == Step.COOLDOWN, entry.key


def test_long_or_easy_runs_have_no_warmup():
    for key in ("easy-run", "long-progressive", "brick-easy", "long-trail"):
        entry = catalog.BY_KEY[key]
        assert all(b.step == Step.ACTIVE for b in entry.blocks), key
    blocks_ = catalog.BY_KEY["long-blocks"].blocks
    assert blocks_[0].step == Step.ACTIVE and blocks_[-1].step == Step.COOLDOWN


def test_swim_notes_give_strokes_and_gear():
    items = steps.garmin_ready(
        [
            effort(100, "easy", "m", note="une longueur crawl, une longueur dos ou brasse"),
            effort(100, "easy", "m", note="nages au choix"),
            reps(4, 50, "m", "pull", 10, note="sans plaquettes, en allongeant"),
            reps(4, 100, "m", "threshold", 20, note="pull-buoy et plaquettes"),
            effort(200, "steady", "m", note="avec palmes"),
            effort(100, "easy", "m"),
        ],
        Role.SWIM,
    )
    assert [b.stroke for b in items] == ["mixed", "any", "", "", "", ""]
    assert [b.equipment for b in items] == ["", "", "", "pull_buoy", "fins", ""]
    assert [b.step for b in items] == ["warmup", "warmup", "", "", "", "cooldown"]


def test_conversion_is_idempotent_and_keeps_choices():
    items = [replace(effort(15, "easy"), step=Step.OTHER), reps(3, 5, "min", "vma", 2, "min")]
    once = steps.garmin_ready(items, Role.RUN_QUALITY)
    assert once[0].step == Step.OTHER
    for entry in catalog.ENTRIES:
        assert steps.garmin_ready(entry.blocks, entry.role) == entry.blocks


def test_exercise_names():
    assert exercises.guess("Fentes alternées") == "LUNGE/LUNGE"
    assert exercises.guess("  GAINAGE latéral ") == "PLANK/SIDE_PLANK"
    assert exercises.guess("Squat") == "SQUAT/SQUAT"
    assert exercises.of("PUSH_UP/PUSH_UP", "Squats") == "PUSH_UP/PUSH_UP"
    assert exercises.of("INVENTÉ/RIEN", "Squats") == "SQUAT/SQUAT"
    for entry in catalog.ENTRIES:
        for block, _ in blocks.expand(entry.blocks):
            if block.kind == Kind.EXERCISE:
                assert exercises.guess(block.name), block.name


# --- API ----------------------------------------------------------------------------

MONDAY = date(2026, 11, 30)
TODAY = date(2026, 12, 9)


@pytest.fixture
def plan(db, monkeypatch):
    monkeypatch.setattr("training.services.today", lambda: TODAY)
    plan = Plan.objects.create(title="Test", start_date=MONDAY)
    for number in (1, 2):
        Week.objects.create(
            plan=plan, number=number, monday=MONDAY + timedelta(weeks=number - 1), phase=Phase.BASE
        )
    return plan


def as_json(items):
    return [b.to_dict() for b in items]


def test_a_plan_session_is_edited_in_steps(plan):
    body = as_json(
        [
            effort(15, "easy", step=Step.WARMUP),
            reps(4, 1, "km", "10k", 2, "min"),
            effort(10, "easy"),
        ]
    )
    r = client.post(
        f"/training/plans/{plan.id}/sessions",
        json={"date": TODAY.isoformat(), "role": "run_quality", "title": "1 km", "blocks": body},
    )
    assert r.status_code == 201, r.json()
    created = r.json()
    assert created["blocks"][0]["step"] == "warmup"
    assert created["content"].startswith("Échauffement : 15'") and created["duration"] > 25
    sid = created["id"]

    watch = client.get(f"/training/sessions/{sid}/watch").json()
    assert [s["kind"] for s in watch["steps"]] == ["step", "repeat", "step"]

    shorter = as_json([effort(30, "easy")])
    preview = client.post(
        f"/training/sessions/{sid}/preview", json={"role": "run_easy", "blocks": shorter}
    ).json()
    assert preview["duration"] == 30 and preview["intensity"] == "easy"

    r = client.patch(f"/training/sessions/{sid}", json={"role": "run_easy", "blocks": shorter})
    assert r.json()["duration"] == 30 and r.json()["content"].startswith("30'")
    # Le texte repris à la main efface les étapes, comme avant.
    r = client.patch(f"/training/sessions/{sid}", json={"content": "Footing libre", "duration": 40})
    assert r.json()["blocks"] == []
    assert client.get(f"/training/sessions/{sid}/watch").json()["steps"] == []


def test_plan_steps_are_fixed_and_checked(plan):
    sid = client.post(
        f"/training/plans/{plan.id}/sessions",
        json={"date": TODAY.isoformat(), "role": "run_easy", "title": "Footing", "duration": 40},
    ).json()["id"]
    ranged = as_json([effort(30, "easy", to=60)])
    r = client.patch(f"/training/sessions/{sid}", json={"blocks": ranged})
    assert r.status_code == 400 and "fourchette" in r.json()["detail"]
    bad = as_json([group(2)])
    r = client.patch(f"/training/sessions/{sid}", json={"blocks": bad})
    assert r.status_code == 400 and "étape" in r.json()["detail"]


def test_bank_preview_and_garmin_catalog(db):
    template = {
        "role": "strength",
        "title": "Circuit",
        "blocks": as_json([group(3, move("Pompes", 10))]),
    }
    r = client.post("/training/templates/preview", json=template)
    assert r.status_code == 200, r.json()
    assert r.json()["watch"]["steps"][0]["times"] == 3
    catalog_ = client.get("/training/garmin-exercises").json()
    assert ["SQUAT", "SQUAT", "Squat"] in catalog_["exercises"]
    assert catalog_["categories"]["PLANK"]


def test_strides_are_not_a_session_body():
    """Fourchette ou séance figée : un footing + lignes droites reste un footing."""
    items = [effort(20, "easy"), reps(6, 20, "s", "stride", 40)]
    assert [b.step for b in steps.garmin_ready(items, Role.RUN_EASY)] == ["", ""]
    assert all(b.step == "" for b in catalog.BY_KEY["easy-strides"].blocks)
