"""
Chronos, prédictions et constantes communes : le socle sans dépendance de l'entraînement.

Les séances sont décrites dans `blocks.py`, celles d'origine dans `catalog.py`.
"""

from __future__ import annotations

from .models import RaceKind, Sport

DISTANCES = {RaceKind.RUN10: 10.0, RaceKind.HALF: 21.0975, RaceKind.MARATHON: 42.195}
DEFAULT_10K_PACE = 300.0
SPORT_MINIMUMS = {Sport.SWIM: 2, Sport.BIKE: 2, Sport.RUN: 3}
RECOVERY_TITLE = "Récupération"
RECOVERY_CONTENT = (
    "Au choix, 15 à 30 min : étirements, renfo doux, mini footing très souple, "
    "ou 30 min de natation souple."
)
RECOVERY_MINUTES = 20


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


def parse_swim_400(text: str) -> float | None:
    """Chrono sur 400 m nage libre, en minutes et secondes : `7:30`, `7'30`."""
    text = text.strip().lower().replace(" ", "")
    if not text:
        return None
    parts = text.replace("'", ":").replace("mn", ":").replace("min", ":").rstrip(':s"').split(":")
    try:
        numbers = [int(p) for p in parts]
    except ValueError:
        numbers = []
    seconds = numbers[0] * 60 + (numbers[1] if len(numbers) == 2 else 0) if numbers else 0
    if len(numbers) > 2 or not 220 <= seconds <= 1200:
        raise TimeError(f"Chrono sur 400 m illisible : « {text} ». Exemple : 7:30.")
    return float(seconds)


def clock(seconds: float | None) -> str:
    """Secondes → texte relisible par `parse_time` : `38:00`, `1:20:00`."""
    if not seconds:
        return ""
    hours, rest = divmod(round(seconds), 3600)
    minutes, left = divmod(rest, 60)
    return f"{hours}:{minutes:02d}:{left:02d}" if hours else f"{minutes}:{left:02d}"


def format_pace(seconds: float) -> str:
    total = round(seconds)
    return f"{total // 60}'{total % 60:02d}"


def floor5(value: float) -> int:
    return int(value // 5 * 5)
