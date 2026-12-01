"""
Ce que les dossards imposent au plan, jour par jour.

Avant une course on allège, après on récupère, et plus elle est grosse plus c'est long. La
récupération passe avant tout : quand deux périodes se recouvrent, la plus légère gagne. Une
course principale a son propre affûtage (phases du constructeur) ; ici on gère sa veille, ses
week-ends chocs et sa récupération.

Fonctions pures. `checks.py` a sa propre copie de ces chiffres et ne lit pas ce fichier.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

from .models import TRIATHLONS, Race, RaceKind

Weight = Race.Weight
HEAVY = (Weight.BIG, Weight.HUGE)
TRAILS = (RaceKind.TRAIL, RaceKind.ULTRA)

# Charge, rapportée à l'ordinaire : (jusqu'à tant de jours de la course, part).
BEFORE: dict[str, list[tuple[int, float]]] = {
    Weight.LIGHT: [],
    Weight.MEDIUM: [(4, 0.5)],
    Weight.BIG: [(7, 0.5), (14, 0.75)],
    Weight.HUGE: [(7, 0.45), (14, 0.7)],
}
AFTER: dict[str, list[tuple[int, float]]] = {
    Weight.LIGHT: [],
    Weight.MEDIUM: [(2, 0), (7, 0.7)],
    Weight.BIG: [(3, 0), (10, 0.4), (17, 0.7), (21, 0.85)],
    Weight.HUGE: [(3, 0), (14, 0.3), (21, 0.5), (28, 0.7), (35, 0.85)],
}
# Jours sans séance dure, avant et après.
CALM_BEFORE = {Weight.LIGHT: 1, Weight.MEDIUM: 2, Weight.BIG: 3, Weight.HUGE: 4}
CALM_AFTER = {Weight.LIGHT: 1, Weight.MEDIUM: 7, Weight.BIG: 21, Weight.HUGE: 35}
NO_RUN_AFTER = {Weight.HUGE: 7}
PREP_WEEKS = {Weight.LIGHT: 0, Weight.MEDIUM: 3, Weight.BIG: 6, Weight.HUGE: 12}
SHOCKS = {Weight.BIG: 1, Weight.HUGE: 3}
SHOCK_GAP_DAYS = 21
LONGEST_AFTER = max(CALM_AFTER.values())


@dataclass(frozen=True)
class Event:
    """Une course vue par le constructeur. `weekend` : minutes au plus d'un week-end choc."""

    date: date
    kind: str
    name: str = ""
    weight: str = Weight.LIGHT
    weekend: int | None = None
    main: bool = False
    # Pour l'allure des séances : temps visé (s) et distance, quand la course est sur route.
    goal: float | None = None
    km: float | None = None

    @property
    def heavy(self) -> bool:
        return self.weight in HEAVY

    @property
    def tri(self) -> bool:
        return self.kind in TRIATHLONS

    @property
    def label(self) -> str:
        return f"« {self.name or RaceKind(self.kind).label} »"


def monday_of(day: date) -> date:
    return day - timedelta(days=day.weekday())


def _rate(steps: list[tuple[int, float]], distance: int) -> float:
    return next((rate for until, rate in steps if distance <= until), 1.0)


class Season:
    """Les contraintes d'un jour ou d'une semaine, toutes courses réunies."""

    def __init__(self, events: list[Event]):
        self.events = sorted(events, key=lambda e: e.date)
        self.sides = [e for e in self.events if not e.main]

    # --- Un jour ---

    def races_on(self, day: date) -> list[Event]:
        return [e for e in self.events if e.date == day]

    def rate(self, day: date) -> float:
        """Part de la charge ordinaire permise ce jour-là."""
        rates = [1.0]
        for event in self.events:
            gap = (day - event.date).days
            if gap < 0 and not event.main:
                rates.append(_rate(BEFORE[event.weight], -gap))
            elif gap > 0:
                rates.append(_rate(AFTER[event.weight], gap))
        return min(rates)

    def rest(self, day: date) -> bool:
        return self.rate(day) == 0

    def calm(self, day: date) -> bool:
        """Séance dure interdite."""
        for event in self.events:
            gap = (day - event.date).days
            if -CALM_BEFORE[event.weight] <= gap <= CALM_AFTER[event.weight]:
                return True
        return False

    def eve(self, day: date) -> int | None:
        """Durée maximale d'une séance juste avant une course. Rien : pas de limite."""
        limits = []
        for event in self.events:
            gap = (event.date - day).days
            if gap == 1:
                limits.append(60 if event.weight == Weight.LIGHT else 40)
            elif gap == 2 and event.weight != Weight.LIGHT:
                limits.append(60)
        return min(limits, default=None)

    def no_run(self, day: date) -> bool:
        return any(0 < (day - e.date).days <= NO_RUN_AFTER.get(e.weight, 0) for e in self.events)

    # --- Une semaine ---

    def _touches(self, monday: date, events: list[Event], before: bool, after: bool) -> list[Event]:
        found = []
        for event in events:
            lead = max((d for d, _ in BEFORE[event.weight]), default=0) if before else -1
            tail = CALM_AFTER[event.weight] if after else -1
            gaps = [(monday + timedelta(days=i) - event.date).days for i in range(7)]
            if any(-lead <= g < 0 for g in gaps) or any(0 < g <= tail for g in gaps):
                found.append(event)
        return found

    def tapering(self, monday: date) -> list[Event]:
        return self._touches(monday, [e for e in self.sides if e.heavy], True, False)

    def recovering(self, monday: date) -> list[Event]:
        return self._touches(monday, [e for e in self.events if e.heavy], False, True)

    def suspended(self, monday: date) -> bool:
        """L'objectif par sport ne s'applique pas : allègement ou récupération d'un gros dossard."""
        return bool(self.tapering(monday) or self.recovering(monday))

    def disturbed(self, monday: date) -> bool:
        """Semaine qui ne reflète pas la charge ordinaire : elle ne sert pas de référence."""
        sides = [e for e in self.sides if e.weight != Weight.LIGHT]
        week = [monday + timedelta(days=i) for i in range(7)]
        raced = any(e.date in week for e in self.sides)
        mains = [e for e in self.events if e.main and e.weight != Weight.LIGHT]
        return (
            raced
            or bool(self._touches(monday, sides, True, True))
            or bool(self._touches(monday, mains, False, True))
        )

    def resuming(self, monday: date) -> bool:
        """Première semaine entière après la récupération d'un gros dossard."""
        return not self.recovering(monday) and bool(self.recovering(monday - timedelta(weeks=1)))

    def toward(self, monday: date) -> Event | None:
        """Le dossard secondaire que cette semaine prépare, le plus proche s'il y en a plusieurs."""
        for event in self.sides:
            lead = max((d for d, _ in BEFORE[event.weight]), default=0)
            end = event.date - timedelta(days=lead)
            start = monday_of(end) - timedelta(weeks=PREP_WEEKS[event.weight])
            if PREP_WEEKS[event.weight] and start <= monday < end:
                return event
        return None

    def shocks(self) -> dict[date, Event]:
        """
        Les lundis des week-ends chocs : un pour un gros dossard, trois pour un très gros, toutes
        les deux semaines, le dernier trois semaines avant la course au plus tard.
        """
        found: dict[date, Event] = {}
        for event in self.events:
            if not event.weekend:
                continue
            last = monday_of(event.date - timedelta(days=SHOCK_GAP_DAYS + 6))
            if last + timedelta(days=6 + 7 + SHOCK_GAP_DAYS) <= event.date:
                last += timedelta(weeks=1)
            for index in range(SHOCKS.get(event.weight, 0)):
                monday = last - timedelta(weeks=2 * index)
                near = any(abs((monday - other).days) < 14 for other in found)
                if not near and not self.disturbed(monday):
                    found[monday] = event
        return found

    def story(self, monday: date, preparing: bool = True) -> str:
        """
        Ce que les dossards secondaires font de cette semaine, en une phrase. Vide : rien.
        `preparing` : la semaine peut préparer un dossard (ni affûtage ni course principale).
        """
        week = [monday + timedelta(days=i) for i in range(7)]
        raced = [e for e in self.sides if e.date in week]
        recovering = self.recovering(monday)
        tapering = self.tapering(monday)
        # Une course en fin de semaine compte plus que la récupération de la précédente.
        if raced and raced[-1].weight != Weight.LIGHT and (raced[-1].date - monday).days >= 3:
            return f"Arriver frais pour {raced[-1].label}"
        if recovering:
            return f"Récupérer de {recovering[-1].label} : que du facile"
        if raced and raced[-1].weight != Weight.LIGHT:
            return f"Récupérer de {raced[-1].label}"
        if tapering:
            return f"Alléger avant {tapering[0].label}"
        target = self.toward(monday) if preparing else None
        return f"Préparer aussi {target.label}" if target else ""
