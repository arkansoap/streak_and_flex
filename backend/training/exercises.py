"""
Catalogue d'exercices de renfo de Garmin, pour qu'un exercice de la banque soit reconnu par la
montre (nom affiché, répétitions comptées).

`data/garmin_exercises.json` : les paires `CATÉGORIE/EXERCICE` qu'accepte Garmin Connect
(1 868, vérifiées une par une par la bibliothèque `python-garminconnect` 0.3.22), avec le nom
français publié par Garmin (`exercise_types_fr.properties`), ou l'anglais à défaut. Copié le
23/12/2026 ; à refaire si Garmin ajoute des exercices.

Un exercice de la banque garde son nom à lui. Sa paire Garmin est choisie à la main, ou déduite
de son nom par `NAMES` ; sans paire, la montre affiche une étape sans exercice, avec le nom en
note.
"""

from __future__ import annotations

import json
import unicodedata
from functools import cache
from pathlib import Path

DATA = Path(__file__).parent / "data" / "garmin_exercises.json"

# Nom d'un exercice de la banque → paire Garmin. Les noms sont comparés sans accents, sans
# majuscules ni « s » final. Ajouter ici un exercice qu'on écrit souvent.
NAMES = {
    "squat": "SQUAT/SQUAT",
    "squat saute": "PLYO/BODY_WEIGHT_JUMP_SQUAT",
    "fente": "LUNGE/LUNGE",
    "fente alternee": "LUNGE/LUNGE",
    "fente bulgare": "LUNGE/LUNGE",
    "fente marchee": "LUNGE/WALKING_LUNGE",
    "montee sur pointe": "CALF_RAISE/",
    "mollet": "CALF_RAISE/",
    "mollets sur une jambe": "CALF_RAISE/SINGLE_LEG_STANDING_CALF_RAISE",
    "planche": "PLANK/PLANK",
    "gainage": "PLANK/PLANK",
    "gainage lateral": "PLANK/SIDE_PLANK",
    "planche laterale": "PLANK/SIDE_PLANK",
    "pompe": "PUSH_UP/PUSH_UP",
    "tirage elastique": "BANDED_EXERCISES/ROW",
    "superman": "HYPEREXTENSION/SUPERMAN_FROM_FLOOR",
    "pont fessier": "HIP_RAISE/HIP_RAISE",
    "pont fessier sur une jambe": "HIP_RAISE/SINGLE_LEG_HIP_RAISE",
    "dead bug": "HIP_STABILITY/DEAD_BUG",
    "rotations d'epaule a l'elastique": "BANDED_EXERCISES/EXTERNAL_ROTATION",
    "corde a sauter": "CARDIO/JUMP_ROPE",
    "foulees bondissante": "PLYO/",
    "souleve de terre jambes tendue": "DEADLIFT/STRAIGHT_LEG_DEADLIFT",
    "mobilite de hanche": "HIP_STABILITY/HIP_CIRCLES",
    "etirement des flechisseur": "WARM_UP/STRETCH_LUNGING_HIP_FLEXOR",
    "burpee": "TOTAL_BODY/BURPEE",
    "crunch": "CRUNCH/CRUNCH",
    "mountain climber": "PLANK/MOUNTAIN_CLIMBER",
    "russian twist": "CORE/RUSSIAN_TWIST",
    "step up": "SQUAT/STEP_UP",
    "chaise": "SQUAT/BODY_WEIGHT_WALL_SQUAT",
    "traction": "PULL_UP/PULL_UP",
    "jumping jack": "CARDIO/JUMPING_JACKS",
}


@cache
def catalog() -> dict:
    """`{"categories": {clé: nom}, "exercises": [[catégorie, exercice, nom], …]}`."""
    return json.loads(DATA.read_text(encoding="utf-8"))


@cache
def _labels() -> dict[str, str]:
    return {f"{cat}/{ex}": label for cat, ex, label in catalog()["exercises"]}


def known(key: str) -> bool:
    return key in _labels()


def label(key: str) -> str:
    """Nom français de l'exercice Garmin, vide s'il n'existe pas."""
    return _labels().get(key, "")


def simple(name: str) -> str:
    """Nom comparable : sans accents, sans majuscules, sans « s » final aux mots."""
    flat = unicodedata.normalize("NFKD", name.strip().lower())
    flat = "".join(c for c in flat if not unicodedata.combining(c)).replace("’", "'")
    return " ".join(word.removesuffix("s") if len(word) > 3 else word for word in flat.split())


@cache
def _by_name() -> dict[str, str]:
    """Les noms de `NAMES`, puis les noms français de Garmin, rendus comparables."""
    found = {}
    for key, text in _labels().items():
        found.setdefault(simple(text), key)
    return found | {simple(name): key for name, key in NAMES.items()}


def guess(name: str) -> str:
    """Paire Garmin d'après le nom de l'exercice, vide si on ne la connaît pas."""
    return _by_name().get(simple(name), "")


def of(exercise: str, name: str) -> str:
    """La paire choisie, sinon celle que donne le nom."""
    return exercise if exercise and known(exercise) else guess(name)
