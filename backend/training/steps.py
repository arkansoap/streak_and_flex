"""
La séance telle que la montre la verra : une suite d'étapes Garmin, avec des répétitions.

Les blocs disent l'intention (intensité, fourchettes, précision) ; ce module en tire ce que
Garmin sait afficher : type d'étape, fin (temps, distance, répétitions, bouton tour, départ
fixe), cible chiffrée depuis les repères (allure, puissance, cadence, zone cardio, consigne de
nage), nage, matériel, exercice du catalogue Garmin. Il sert à l'aperçu « Sur la montre » et
servira à l'envoi vers Garmin.

Fonctions pures, sans base de données. Les valeurs sont en unités simples : secondes, mètres,
secondes par km (à pied) ou par 100 m (natation), watts, tours par minute, zone de 1 à 5.
"""

from __future__ import annotations

from dataclasses import replace

from . import exercises
from .blocks import (
    CADENCES,
    EQUIPMENT_LABELS,
    NO_REFERENCES,
    STROKE_LABELS,
    ZONES,
    Block,
    Kind,
    References,
    Step,
    amount_text,
    block_minutes,
    minutes_text,
    number_text,
    resolve,
)
from .library import format_pace
from .models import ROLE_SPORT, RaceKind, Sport

STEP_TYPES = {
    Step.WARMUP: "warmup",
    Step.ACTIVE: "active",
    Step.RECOVERY: "recovery",
    Step.REST: "rest",
    Step.COOLDOWN: "cooldown",
    Step.OTHER: "other",
}
TYPE_LABELS = {
    "warmup": "Échauffement",
    "recovery": "Récupération",
    "rest": "Repos",
    "cooldown": "Retour au calme",
    "other": "Autre",
}
ACTIVE_LABELS = {
    Sport.RUN: "Course",
    Sport.BIKE: "Vélo",
    Sport.SWIM: "Nage",
    Sport.STRENGTH: "Exercice",
}
# Zone cardio (1 à 5, celles réglées dans Garmin) qui va avec chaque intensité.
HR_ZONES = {
    Sport.RUN: {
        "easy": 2,
        "marathon": 3,
        "half": 4,
        "threshold": 4,
        "10k": 4,
        "vma": 5,
        "race": 4,
        "hill": 4,
        "descent": 2,
    },
    Sport.BIKE: {
        "easy": 1,
        "endurance": 2,
        "spin": 2,
        "force": 3,
        "tempo": 3,
        "threshold": 4,
        "vo2": 5,
        "race": 3,
        "sprint": 5,
    },
}
# Consigne de nage Garmin pour chaque intensité de natation.
SWIM_FEEL = {
    "easy": "easy",
    "drill": "easy",
    "kick": "easy",
    "steady": "moderate",
    "pull": "moderate",
    "threshold": "hard",
    "fast": "very_hard",
    "sprint": "all_out",
}
FEEL_LABELS = {
    "easy": "facile",
    "moderate": "modéré",
    "hard": "difficile",
    "very_hard": "très difficile",
    "all_out": "à fond",
}
# Sans allure chiffrée sur la montre : la pente ou la foulée dictent l'effort.
NO_PACE = ("hill", "stride", "descent")
PACE_BAND = 0.02


def watch(blocks: list[Block], role: str, refs: References = NO_REFERENCES) -> dict:
    """`{"steps": [...], "warnings": [...]}` : les étapes, et ce que la montre ne saura pas."""
    sport = ROLE_SPORT[role]
    warnings: list[str] = []
    steps = [item for block in blocks for item in _items(block, sport, refs, warnings)]
    return {"steps": steps, "warnings": list(dict.fromkeys(warnings))}


# --- Blocs → étapes -------------------------------------------------------------------


def _items(block: Block, sport: str, refs: References, warnings: list[str]) -> list[dict]:
    if block.kind == Kind.TEXT:
        return [_text_step(block)]
    if block.kind == Kind.GROUP:
        inner = [i for b in block.steps for i in _items(b, sport, refs, warnings)]
        rest = _rest_step(block, sport, Step.REST)
        return [_repeat(block.reps, block.reps_max, inner + ([rest] if rest else []))]
    if block.kind == Kind.EXERCISE:
        work = _exercise_step(block, warnings)
        rest = _rest_step(block, sport, Step.REST)
        if block.reps == 1 and block.reps_max is None:
            return [work, rest] if rest else [work]
        return [_repeat(block.reps, block.reps_max, [work, rest] if rest else [work])]
    own = block.sport or sport
    work = _effort_step(block, own, refs, warnings)
    if block.kind == Kind.EFFORT:
        return [work]
    kind = Step.REST if own == Sport.SWIM and block.rest_unit != "m" else Step.RECOVERY
    rest = _rest_step(block, own, kind)
    series = _repeat(block.reps, block.reps_max, [work, rest] if rest else [work])
    if block.sets == 1:
        return [series]
    # Sans récupération propre entre les séries, c'est celle des répétitions qui vaut.
    pause = (
        _rest_step(replace(block, rest=block.set_rest, rest_unit="min", rest_mode=""), own, kind)
        if block.set_rest
        else rest
    )
    return [_repeat(block.sets, None, [series, pause] if pause else [series])]


def _repeat(times: int, times_max: int | None, steps: list[dict]) -> dict:
    """Un groupe de répétitions ; la dernière récupération saute, comme sur la montre."""
    return {
        "kind": "repeat",
        "times": times,
        "times_max": times_max,
        "steps": steps,
        "text": f"{amount_text(times, 'reps', times_max)} fois",
    }


def _step(kind: str, sport: str, end: dict, note: str = "", **more) -> dict:
    label = TYPE_LABELS.get(kind) or ACTIVE_LABELS.get(sport, "Étape")
    return {
        "kind": "step",
        "type": kind,
        "sport": sport,
        "label": label,
        "end": end,
        "target": more.pop("target", _none()),
        "target2": more.pop("target2", None),
        "stroke": more.pop("stroke", ""),
        "equipment": more.pop("equipment", ""),
        "exercise": more.pop("exercise", ""),
        "weight": more.pop("weight", None),
        "details": more.pop("details", []),
        "note": note.strip(),
    }


def _effort_step(block: Block, sport: str, refs: References, warnings: list[str]) -> dict:
    kind = STEP_TYPES[block.step]
    target, target2 = _targets(block, sport, refs, warnings)
    more: dict = {"target": target, "target2": target2}
    if sport == Sport.SWIM:
        stroke, equipment = swim_gear(block)
        more |= {
            "stroke": stroke,
            "equipment": equipment,
            "details": [d for d in (STROKE_LABELS[stroke], EQUIPMENT_LABELS.get(equipment)) if d],
        }
    return _step(kind, sport, _end(block), block.note, **more)


def _exercise_step(block: Block, warnings: list[str]) -> dict:
    key = exercises.of(block.exercise, block.name)
    found = exercises.label(key)
    if not key:
        warnings.append(
            f"« {block.name.strip()} » n'est pas dans le catalogue Garmin : nom en note."
        )
    # Sans exercice Garmin, la montre n'a que la note pour dire quoi faire.
    note = (
        block.note.strip()
        if key
        else "; ".join(t for t in (block.name.strip(), block.note.strip()) if t)
    )
    details = [f"Garmin : {found}"] if found else []
    if block.weight:
        details.append(f"{number_text(block.weight)} kg")
    step = _step(
        STEP_TYPES[block.step],
        Sport.STRENGTH,
        _end(block),
        note,
        exercise=key,
        weight=block.weight,
        details=details,
    )
    step["label"] = block.name.strip() or step["label"]
    return step


def _text_step(block: Block) -> dict:
    """Un texte libre devient une étape « autre » qui finit au bouton, le texte en note."""
    end = {"kind": "lap", "value": block.value * 60, "max": None, "text": _lap_text(block.value)}
    kind = STEP_TYPES[block.step] if block.step else "other"
    return _step(kind, "", end, block.note)


def _rest_step(block: Block, sport: str, kind: str) -> dict | None:
    if block.rest_mode == "lap":
        estimate = block.rest * (60 if block.rest_unit == "min" else 1) if block.rest else 0
        end = {
            "kind": "lap",
            "value": estimate if block.rest_unit != "m" else 0,
            "max": None,
            "text": "au bouton"
            + (f" (≈ {amount_text(block.rest, block.rest_unit)})" if block.rest else ""),
        }
        return _step(STEP_TYPES[kind], sport, end)
    if not block.rest:
        return None
    if block.rest_mode == "sendoff":
        seconds = block.rest * (60 if block.rest_unit == "min" else 1)
        text = f"départ toutes les {minutes_text(seconds / 60)}"
        return _step(
            "rest", sport, {"kind": "sendoff", "value": seconds, "max": None, "text": text}
        )
    return _step(STEP_TYPES[kind], sport, _amount_end(block.rest, None, block.rest_unit))


# --- Fin de l'étape -------------------------------------------------------------------


def _end(block: Block) -> dict:
    if block.lap:
        minutes = block.value / 60 if block.unit == "s" else block.value
        estimate = amount_text(block.value, block.unit, block.value_max)
        value = minutes * 60 if block.unit in ("min", "s") else 0
        return {"kind": "lap", "value": value, "max": None, "text": f"au bouton (≈ {estimate})"}
    return _amount_end(block.value, block.value_max, block.unit)


def _amount_end(value: float, high: float | None, unit: str) -> dict:
    text = amount_text(value, unit, high)
    if unit == "reps":
        return {"kind": "reps", "value": value, "max": high, "text": f"{text} répétitions"}
    if unit in ("min", "s"):
        factor = 60 if unit == "min" else 1
        return {
            "kind": "time",
            "value": value * factor,
            "max": high * factor if high is not None else None,
            "text": text,
        }
    factor = 1000 if unit == "km" else 1
    return {
        "kind": "distance",
        "value": value * factor,
        "max": high * factor if high is not None else None,
        "text": text,
    }


def _lap_text(value: float, unit: str = "min") -> str:
    return f"au bouton (≈ {amount_text(value, unit)})" if value else "au bouton"


# --- Cibles ---------------------------------------------------------------------------


def _none(text: str = "") -> dict:
    return {"kind": "none", "low": None, "high": None, "text": text}


def _targets(
    block: Block, sport: str, refs: References, warnings: list[str]
) -> tuple[dict, dict | None]:
    """La cible principale, et la cadence en cible secondaire à vélo."""
    choice = block.target or {Sport.RUN: "pace", Sport.BIKE: "power", Sport.SWIM: "feel"}[sport]
    zone = ZONES[sport][block.zone]
    if choice == "none":
        return _none(), None
    if choice == "hr":
        number = _hr_zone(sport, block.zone, refs)
        main = (
            {"kind": "hr", "low": number, "high": number, "text": f"zone cardio {number}"}
            if number
            else _none(zone.feel)
        )
    elif choice == "pace":
        main = _pace(sport, block.zone, refs, warnings)
    elif choice == "power":
        main = _power(block.zone, refs, warnings)
    elif choice == "cadence":
        return _cadence(block) or _none(zone.feel), None
    else:
        feel = SWIM_FEEL[block.zone]
        main = {
            "kind": "feel",
            "low": feel,
            "high": feel,
            "text": f"consigne : {FEEL_LABELS[feel]}",
        }
    second = _cadence(block) if sport == Sport.BIKE else None
    return main, second


def _hr_zone(sport: str, zone: str, refs: References) -> int | None:
    if (
        sport == Sport.RUN
        and zone == "race"
        and refs.race_kind
        in (
            RaceKind.MARATHON,
            RaceKind.LONG_ROAD,
        )
    ):
        return 3
    return HR_ZONES.get(sport, {}).get(zone)


def _pace(sport: str, zone: str, refs: References, warnings: list[str]) -> dict:
    feel = ZONES[sport][zone].feel
    if sport == Sport.SWIM:
        if not refs.swim_400 or zone in ("drill", "kick"):
            if not refs.swim_400:
                warnings.append("Allure de nage : ton 400 m n'est pas renseigné dans les repères.")
            return _none(feel)
        middle = refs.swim_pace(zone)
        low, high = _band(middle)
        return {"kind": "pace", "low": low, "high": high, "text": _pace_text(low, high, "/100 m")}
    if zone in NO_PACE:
        return _none(feel)
    known = refs.run_10k or (zone == "race" and refs.goal and refs.race_distance)
    if not known:
        warnings.append("Allures : ton chrono sur 10 km n'est pas renseigné dans les repères.")
        return _none(feel)
    if zone == "easy":
        pace = refs.run_10k / 10
        low, high = _round5(pace * 1.25), _round5(pace * 1.35)
    else:
        low, high = _band(refs.run_pace(zone))
    return {"kind": "pace", "low": low, "high": high, "text": _pace_text(low, high, "/km")}


def _band(middle: float) -> tuple[int, int]:
    """Plage d'allure autour de la cible : 2 % de part et d'autre, arrondie à 5 s."""
    return _round5(middle * (1 - PACE_BAND)), _round5(middle * (1 + PACE_BAND))


def _round5(seconds: float) -> int:
    return int(round(seconds / 5) * 5)


def _pace_text(low: float, high: float, unit: str) -> str:
    return f"allure {format_pace(low)} à {format_pace(high)}{unit}"


def _power(zone: str, refs: References, warnings: list[str]) -> dict:
    item = ZONES[Sport.BIKE][zone]
    if not item.watts:
        return _none(item.feel)
    if not refs.ftp:
        warnings.append("Puissance : ta FTP n'est pas renseignée dans les repères.")
        low, high = item.watts
        return _none(f"{low} à {high} % de FTP")
    low, high = (round(refs.ftp * p / 500) * 5 for p in item.watts)
    return {"kind": "power", "low": low, "high": high, "text": f"puissance {low} à {high} W"}


def _cadence(block: Block) -> dict | None:
    if block.cadence is not None:
        low, high = block.cadence, block.cadence_max or block.cadence
    elif block.zone in CADENCES:
        low, high = CADENCES[block.zone]
    else:
        return None
    text = f"cadence {low} à {high} tr/min" if low != high else f"cadence {low} tr/min"
    return {"kind": "cadence", "low": low, "high": high, "text": text}


# --- Natation -------------------------------------------------------------------------


def swim_gear(block: Block) -> tuple[str, str]:
    """La nage et le matériel d'une étape de natation, choisis ou déduits de l'intensité."""
    stroke = block.stroke or {"drill": "drill", "kick": "kick"}.get(block.zone, "free")
    equipment = block.equipment or {"pull": "pull_buoy", "kick": "kickboard"}.get(block.zone, "")
    return stroke, "" if equipment == "none" else equipment


# --- Conversion des séances écrites avant les étapes ----------------------------------

WARMUP_MAX, COOLDOWN_MAX = 30, 20


def garmin_ready(blocks: list[Block], role: str) -> list[Block]:
    """
    Les champs Garmin d'une séance écrite avant eux, déduits de ce qu'elle dit déjà :

    - les blocs faciles et courts du début sont l'échauffement, le dernier le retour au calme,
      s'il y a un corps de séance entre les deux (des lignes droites n'en sont pas un) ;
    - en natation, une précision qui parle de dos, de brasse ou de nage au choix donne la nage
      « mélangée » ou « au choix », et le matériel nommé (palmes, plaquettes, pull-buoy, tuba).

    Ne touche jamais un champ déjà rempli : appliquer deux fois ne change rien.
    """
    sport = ROLE_SPORT[role]
    items = [_swim_ready(b, sport) for b in blocks]

    def easy(block: Block, limit: int) -> bool:
        return (
            block.kind in (Kind.EFFORT, Kind.REPEAT)
            and not block.sport
            and block.zone in ("easy", "endurance")
            and block_minutes(resolve(block, 1), sport) <= limit
        )

    # Un footing qui finit par des lignes droites n'a pas d'échauffement : il est le corps.
    if len(items) < 2 or all(b.zone in ("easy", "endurance", "stride") for b in items):
        return items
    first = 0
    while first < len(items) - 1 and easy(items[first], WARMUP_MAX):
        if items[first].step == Step.ACTIVE:
            items[first] = replace(items[first], step=Step.WARMUP)
        first += 1
    last = items[-1]
    if first < len(items) - 1 and last.kind == Kind.EFFORT and easy(last, COOLDOWN_MAX):
        if last.step == Step.ACTIVE:
            items[-1] = replace(last, step=Step.COOLDOWN)
    return items


def _swim_ready(block: Block, sport: str) -> Block:
    if block.kind == Kind.GROUP:
        return replace(block, steps=tuple(_swim_ready(b, sport) for b in block.steps))
    if (block.sport or sport) != Sport.SWIM or block.kind not in (Kind.EFFORT, Kind.REPEAT):
        return block
    note = block.note.lower()
    changes: dict = {}
    if not block.stroke and block.zone not in ("drill", "kick"):
        if "au choix" in note:
            changes["stroke"] = "any"
        elif any(w in note for w in ("dos", "brasse", "battements", "4 nages")):
            changes["stroke"] = "mixed"
    if not block.equipment:
        for word, gear in (
            ("palmes", "fins"),
            ("pull-buoy", "pull_buoy"),
            ("plaquettes", "paddles"),
            ("tuba", "snorkel"),
        ):
            if word in note and f"sans {word}" not in note:
                changes["equipment"] = gear
                break
    return replace(block, **changes) if changes else block
