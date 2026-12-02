"""
Dossards : les courses où Thibault est inscrit, ou qu'il envisage.

Le poids d'un dossard (léger à très gros) se déduit de sa distance et de son dénivelé, et dit ce
qu'il demande à l'entraînement avant et après. Il se corrige à la main. Entre deux dossards
principaux, il faut au moins la récupération du premier et huit semaines de préparation ; sous 24
semaines, c'est signalé. Tout le reste est signalé, jamais bloqué.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

from . import library
from .models import Race, RaceKind

MAIN_GAP_WEEKS = 24
HUGE_GAP_WEEKS = 12
MAIN_PREP_WEEKS = 8
ULTRA_KM = 100
ULTRA_EFFORT = 115
MARATHON = 42.195
# Swimrun : un kilomètre de nage compte comme quatre de course, à peu près le même temps.
SWIM_KM_EFFORT = 4

Discipline, Status, Weight, Form = Race.Discipline, Race.Status, Race.Weight, Race.Form


class RaceError(Exception):
    """Dossard refusé ; l'API le rend en 400 avec le message tel quel."""


@dataclass(frozen=True)
class Profile:
    """Ce qu'un poids demande : semaines de préparation, jours allégés, jours de récupération."""

    prep_weeks: int
    taper_days: int
    recover_days: int
    prep: str
    before: str
    after: str


PROFILES: dict[str, Profile] = {
    Weight.LIGHT: Profile(0, 1, 1, "aucune préparation propre", "veille calme", "lendemain calme"),
    Weight.MEDIUM: Profile(
        3,
        4,
        7,
        "2 à 3 semaines avec la sortie longue adaptée",
        "4 jours allégés de moitié",
        "2 jours de repos, 5 jours faciles, séances dures dès le 8e jour",
    ),
    Weight.BIG: Profile(
        6,
        14,
        21,
        "4 à 6 semaines avec la sortie longue et une séance de qualité adaptées",
        "10 à 14 jours allégés",
        "3 jours de repos, 2 semaines faciles, séances dures dès la 4e",
    ),
    Weight.HUGE: Profile(
        12,
        14,
        35,
        "10 à 12 semaines de préparation propre",
        "2 semaines allégées",
        "1 semaine sans courir, 4 semaines de reprise, séances dures dès la 6e",
    ),
}

ROAD_KM = {Form.RUN10: 10.0, Form.HALF: 21.0975, Form.MARATHON: MARATHON}
# Natation (m), vélo (km), course (km). Distances fédérales, sauf le half, absent de leur liste.
TRI_DISTANCES = {
    Form.TRI_XS: (400, 10, 2.5),
    Form.TRI_S: (750, 20, 5),
    Form.TRI_M: (1500, 40, 10),
    Form.TRI_HALF: (1900, 90, 21.1),
    Form.TRI_L: (3000, 80, 30),
    Form.TRI_XL: (4000, 120, 30),
    Form.TRI_XXL: (3800, 180, 42.2),
}
TRI_WEIGHTS = {
    Form.TRI_XS: Weight.LIGHT,
    Form.TRI_S: Weight.LIGHT,
    Form.TRI_M: Weight.MEDIUM,
    Form.TRI_HALF: Weight.BIG,
    Form.TRI_L: Weight.BIG,
    Form.TRI_XL: Weight.BIG,
    Form.TRI_XXL: Weight.HUGE,
}
FORMS = {
    Discipline.ROAD: [*ROAD_KM, Form.OTHER],
    Discipline.TRAIL: [Form.TRAIL],
    Discipline.TRI: list(TRI_DISTANCES),
    Discipline.SWIMRUN: [Form.SWIMRUN],
}
# Une discipline à un seul format : il est choisi d'office.
SINGLE_FORM = {Discipline.TRAIL: Form.TRAIL, Discipline.SWIMRUN: Form.SWIMRUN}


# --- Poids ----------------------------------------------------------------------------


def kind_of(race: Race) -> str:
    """Le type de course que connaissent le constructeur et la banque."""
    if race.discipline == Discipline.TRAIL:
        return RaceKind.ULTRA if is_ultra(race) else RaceKind.TRAIL
    if race.discipline == Discipline.SWIMRUN:
        return RaceKind.SWIMRUN
    if race.form != Form.OTHER:
        return RaceKind(race.form)
    if race.distance_km <= 15:
        return RaceKind.RUN10
    if race.distance_km <= 30:
        return RaceKind.HALF
    return RaceKind.MARATHON if race.distance_km < 75 else RaceKind.LONG_ROAD


def km_effort(race: Race) -> float | None:
    """
    Distance plus un kilomètre par 100 m de D+ ; en swimrun, la nage compte quatre fois. Vide
    pour un triathlon.
    """
    if race.discipline == Discipline.TRI:
        return None
    climb = (race.elevation or 0) / 100
    if race.discipline == Discipline.SWIMRUN:
        return race.run_km + race.swim_m / 1000 * SWIM_KM_EFFORT + climb
    return race.distance_km + climb


def is_ultra(race: Race) -> bool:
    return race.discipline == Discipline.TRAIL and (
        race.distance_km > ULTRA_KM or km_effort(race) >= ULTRA_EFFORT
    )


def auto_weight(race: Race) -> str:
    """
    Le poids déduit. Une distance de marathon ou plus est au moins « gros » : sans ça, un trail
    plat de 50 km pèserait moins qu'un marathon sur route.
    """
    if race.discipline == Discipline.TRI:
        return TRI_WEIGHTS[race.form]
    effort = km_effort(race)
    if race.discipline == Discipline.SWIMRUN:
        if effort >= 75:
            return Weight.HUGE
        if effort >= 42:
            return Weight.BIG
        return Weight.LIGHT if effort <= 15 else Weight.MEDIUM
    if is_ultra(race) or (race.discipline == Discipline.ROAD and race.distance_km >= 75):
        return Weight.HUGE
    if effort >= 75 or race.distance_km >= 42:
        return Weight.BIG
    return Weight.LIGHT if effort <= 15 else Weight.MEDIUM


def weight_of(race: Race) -> str:
    return race.weight or auto_weight(race)


def profile_of(race: Race) -> Profile:
    return PROFILES[weight_of(race)]


def is_incomplete(race: Race) -> bool:
    climbs = race.discipline in (Discipline.TRAIL, Discipline.SWIMRUN)
    return climbs and race.elevation is None


# --- Texte ----------------------------------------------------------------------------


def number(value: float) -> str:
    return f"{value:,.1f}".removesuffix(".0").replace(",", " ").replace(".", ",")


def day_text(day: date) -> str:
    return f"{day:%d/%m/%Y}"


def span_text(days: int) -> str:
    """Une durée en semaines si elle est longue, en jours sinon."""
    if days >= 14:
        return f"{round(days / 7)} semaines"
    return f"{days} jour{'s' if days > 1 else ''}"


def shape(race: Race) -> str:
    """« Trail 85 km, 5 000 m D+ », « Triathlon M », « Marathon »."""
    climb = f", {number(race.elevation)} m D+" if race.elevation else ""
    if race.discipline == Discipline.SWIMRUN:
        swim = number(race.swim_m / 1000)
        return f"Swimrun {swim} km de nage, {number(race.run_km)} km de course{climb}"
    if race.discipline == Discipline.TRAIL:
        kind = "Ultra-trail" if is_ultra(race) else "Trail"
        return f"{kind} {number(race.distance_km)} km{climb}"
    if race.form == Form.OTHER:
        return f"{number(race.distance_km)} km sur route{climb}"
    return f"{Form(race.form).label}{climb}"


def label(race: Race) -> str:
    return race.name or shape(race)


def quoted(race: Race) -> str:
    """Entre guillemets, avec des espaces insécables pour qu'ils ne finissent pas seuls."""
    return f"«\u00a0{label(race)}\u00a0»"


def reason(race: Race) -> str:
    """D'où vient le poids déduit."""
    if race.discipline == Discipline.TRI:
        return f"{number(race.swim_m)} m, {number(race.bike_km)} km, {number(race.run_km)} km"
    if race.discipline == Discipline.SWIMRUN:
        swim = number(race.swim_m / 1000)
        climb = (
            f" + {number(race.elevation)} m D+"
            if race.elevation
            else (", D+ à préciser" if race.elevation is None else "")
        )
        effort = number(round(km_effort(race), 1))
        return (
            f"{swim} km de nage × {SWIM_KM_EFFORT} + {number(race.run_km)} km de course"
            f"{climb} = {effort} km-effort"
        )
    distance = f"{number(race.distance_km)} km"
    if race.elevation is None and race.discipline == Discipline.TRAIL:
        return f"{distance}, D+ à préciser : poids estimé sur la distance seule"
    if not race.elevation:
        return distance
    effort = number(round(km_effort(race), 1))
    return f"{distance} + {number(race.elevation)} m D+ = {effort} km-effort"


# --- Chrono visé ----------------------------------------------------------------------


def _is_paced(race: Race) -> bool:
    """Route jusqu'au marathon : l'allure dit si « 2:59 » est en heures ou en minutes."""
    return race.discipline == Discipline.ROAD and race.distance_km <= MARATHON


def parse_goal(text: str, race: Race) -> int | None:
    """
    Temps visé en secondes. Sur route, `38:00` ou `2h59` selon la distance. En trail, en
    triathlon et au-delà du marathon, deux nombres sont toujours des heures et des minutes :
    `12h`, `12h30`, `4:45`.
    """
    text = text.strip().lower().replace(" ", "")
    if not text:
        return None
    if _is_paced(race):
        try:
            seconds = library.parse_time(text + "00" * text.endswith("h"), race.distance_km)
        except library.TimeError as exc:
            raise RaceError(str(exc)) from None
        return round(seconds) if seconds else None
    parts = text.replace("h", ":").replace("'", ":").rstrip("s").split(":")
    while len(parts) > 1 and not parts[-1]:
        parts.pop()
    if not 1 <= len(parts) <= 3 or not all(p.isascii() and p.isdigit() for p in parts):
        raise RaceError(f"Temps visé illisible : « {text} ». Exemples : 12h30, 4:45, 10:15:00.")
    if len(parts) == 1 and "h" not in text:
        raise RaceError(f"Temps visé : écris « {text}h » pour des heures, ou « 4:45 ».")
    hours, minutes, seconds = [*map(int, parts), 0, 0][:3]
    total = hours * 3600 + minutes * 60 + seconds
    if minutes > 59 or seconds > 59 or not 600 <= total <= 100 * 3600:
        raise RaceError(f"Temps visé improbable : « {text} ».")
    return total


def goal_text(race: Race) -> str:
    """Relisible tel quel par `parse_goal`."""
    if not race.goal_seconds:
        return ""
    if _is_paced(race):
        return library.clock(race.goal_seconds)
    minutes, seconds = divmod(race.goal_seconds, 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours}h{minutes:02d}" if not seconds else f"{hours}:{minutes:02d}:{seconds:02d}"


# --- Écriture -------------------------------------------------------------------------


def build(data: dict, race: Race | None = None) -> Race:
    """
    Le dossard décrit par les champs de l'API, vérifié, pas enregistré. Les champs qui ne
    concernent pas sa discipline sont vidés, pour qu'aucune vieille valeur ne pèse.
    """
    race = race or Race()
    race.name = data["name"].strip()
    race.note = data["note"].strip()
    race.date = data["date"]
    race.status = data["status"]
    race.discipline = data["discipline"]
    race.weight = data["weight"]
    race.form = SINGLE_FORM.get(race.discipline, data["form"])
    if race.form not in FORMS[race.discipline]:
        raise RaceError("Choisis le format de la course.")
    race.elevation = data["elevation"]
    race.distance_km = race.swim_m = race.bike_km = race.run_km = race.sections = None
    if race.discipline == Discipline.SWIMRUN:
        race.swim_m, race.run_km = data["swim_m"], data["run_km"]
        if not race.swim_m or not race.run_km:
            raise RaceError("Donne la natation totale (m) et la course totale (km) du swimrun.")
        race.sections = data.get("sections")
        if is_incomplete(race) and race.status != Status.MAYBE:
            raise RaceError("Donne le D+ du swimrun (0 s'il est plat) : son poids en dépend.")
    elif race.discipline == Discipline.TRI:
        swim, bike, run = TRI_DISTANCES[race.form]
        race.swim_m = data["swim_m"] or swim
        race.bike_km = data["bike_km"] or bike
        race.run_km = data["run_km"] or run
    else:
        race.distance_km = ROAD_KM.get(race.form) or data["distance_km"]
        if not race.distance_km:
            raise RaceError("Donne la distance de la course.")
        if is_incomplete(race) and race.status != Status.MAYBE:
            raise RaceError("Donne le D+ du trail (0 s'il est plat) : son poids en dépend.")
    race.goal_seconds = parse_goal(data["goal"], race)
    heavy = weight_of(race) in (Weight.BIG, Weight.HUGE)
    race.weekend_minutes = data["weekend_minutes"] if heavy else None
    return race


def _others(race: Race) -> list[Race]:
    return list(Race.objects.exclude(pk=race.pk))


def same_day(race: Race, others: list[Race]) -> str:
    """Deux courses fermes le même jour : sûrement une saisie en double."""
    if race.status == Status.MAYBE:
        return ""
    for other in others:
        if other.date == race.date and other.status != Status.MAYBE:
            return f"{quoted(other)} est déjà prévu ce jour-là."
    return ""


def least_main_gap(first: Race) -> int:
    """Semaines au moins après un principal avant le suivant : sa récupération, puis huit."""
    return -(-profile_of(first).recover_days // 7) + MAIN_PREP_WEEKS


def main_conflict(race: Race, others: list[Race]) -> str:
    """
    Le principal trop proche d'un autre ; vide si le dossard peut être principal. Il faut la
    récupération du premier puis huit semaines de préparation ; un écart plus court que 24
    semaines est permis, et signalé par les alertes.
    """
    if race.status != Status.MAIN:
        return ""
    mains = [o for o in others if o.status == Status.MAIN]
    for other in sorted(mains, key=lambda o: abs((o.date - race.date).days)):
        first = min(race, other, key=lambda r: r.date)
        days = abs((other.date - race.date).days)
        least = least_main_gap(first)
        if days < least * 7:
            return (
                f"{quoted(other)}, le {day_text(other.date)}, est déjà principal : après "
                f"{quoted(first)}, il faut {least} semaines (récupération puis "
                f"{MAIN_PREP_WEEKS} de préparation) avant un autre principal, il y en a "
                f"{days // 7}."
            )
    return ""


def save(data: dict, race: Race | None = None) -> Race:
    race = build(data, race)
    others = _others(race)
    problem = same_day(race, others) or main_conflict(race, others)
    if problem:
        raise RaceError(problem)
    race.save()
    return race


# --- Ce qui est signalé ---------------------------------------------------------------


def _pair_alert(first: Race, second: Race) -> str:
    """Ce que le premier des deux dossards coûte au second."""
    before, after = profile_of(first), profile_of(second)
    recovered = first.date + timedelta(days=before.recover_days)
    main = second.status == Status.MAIN
    weeks = (second.date - first.date).days / 7
    huge = weight_of(first) == Weight.HUGE and first.status != Status.MAIN
    if main and huge and weeks < HUGE_GAP_WEEKS:
        left = max(0, (second.date - recovered).days)
        rest = f"il resterait {span_text(left)}" if left else "il ne resterait rien"
        return (
            f"{quoted(first)} est très gros et tombe {span_text(round(weeks * 7))} avant "
            f"{quoted(second)} : après {before.recover_days // 7} semaines de récupération, "
            f"{rest} pour le préparer. Si c'est ton vrai objectif, passe-le en principal et "
            f"{quoted(second)} en secondaire."
        )
    if main and first.status == Status.MAIN and weeks < MAIN_GAP_WEEKS:
        left = (second.date - recovered).days
        return (
            f"Deux principaux à {span_text(round(weeks * 7))} : après la récupération de "
            f"{quoted(first)} (jusqu'au {day_text(recovered)}), il reste {span_text(left)} pour "
            f"préparer {quoted(second)}, affûtage compris. Un bloc court : la base vient de "
            f"{quoted(first)}."
        )
    taper = second.date - timedelta(days=after.taper_days)
    prep_weeks = max(after.prep_weeks, MAIN_PREP_WEEKS) if main else after.prep_weeks
    prep = taper - timedelta(weeks=prep_weeks)
    until = f"{quoted(first)} (jusqu'au {day_text(recovered)})"
    if second.date <= recovered:
        return f"{quoted(second)} tombe pendant la récupération de {until}, qui passe avant."
    if weight_of(first) == Weight.LIGHT:
        return ""
    if taper <= recovered:
        return (
            f"La récupération de {until} passe avant l'allègement de {quoted(second)}, et "
            f"prend {span_text((recovered - taper).days + 1)}."
        )
    # Un dossard moyen au milieu d'une préparation est courant : rien à signaler.
    if prep <= recovered and weight_of(first) != Weight.MEDIUM:
        return (
            f"La récupération de {until} passe avant la préparation de {quoted(second)}, et "
            f"en prend {span_text((recovered - prep).days + 1)}."
        )
    return ""


def alerts(race: Race, others: list[Race]) -> list[str]:
    """Tout ce qui oppose ce dossard aux autres. Un dossard envisagé ne gêne que lui-même."""
    firm = [o for o in others if o.status != Status.MAYBE and o.date != race.date]
    notes = []
    for other in sorted(firm, key=lambda o: o.date):
        first, second = sorted((race, other), key=lambda r: r.date)
        note = _pair_alert(first, second)
        if note:
            notes.append(note)
    return notes


def list_alerts(race: Race, races: list[Race]) -> list[str]:
    """Comme `alerts`, mais une paire de dossards fermes n'est dite qu'une fois, sur le second."""
    others = [r for r in races if r.pk != race.pk]
    if race.status != Status.MAYBE:
        others = [r for r in others if r.date < race.date]
    return alerts(race, others)


def preview(data: dict, race: Race | None = None) -> dict:
    """Poids, conflit et alertes d'une fiche en cours de saisie ; n'écrit rien."""
    race = build(data, race)
    others = _others(race)
    return describe(race, alerts(race, others)) | {
        "conflict": main_conflict(race, others),
        "same_day": same_day(race, others),
    }


def describe(race: Race, notes: list[str], ref_day: date | None = None) -> dict:
    """Un dossard tel que l'interface l'affiche."""
    profile = profile_of(race)
    fields = (
        "name date discipline status form distance_km elevation swim_m bike_km run_km "
        "sections weekend_minutes note"
    )
    return {name: getattr(race, name) for name in fields.split()} | {
        "id": race.pk,
        "goal": goal_text(race),
        "weight": race.weight,
        "label": label(race),
        "shape": shape(race),
        "weight_auto": auto_weight(race),
        "weight_used": weight_of(race),
        "reason": reason(race),
        "ultra": is_ultra(race),
        "incomplete": is_incomplete(race),
        "prep": profile.prep,
        "before": profile.before,
        "after": profile.after,
        "days_left": (race.date - ref_day).days if ref_day else None,
        "alerts": notes,
    }


def forms_out() -> list[dict]:
    """Les formats proposés, avec les distances que la fiche remplit d'office."""
    rows = []
    for discipline, forms in FORMS.items():
        for form in forms:
            swim, bike, run = TRI_DISTANCES.get(form, (None, None, None))
            rows.append(
                {
                    "form": form,
                    "label": Form(form).label,
                    "discipline": discipline,
                    "distance_km": ROAD_KM.get(form),
                    "swim_m": swim,
                    "bike_km": bike,
                    "run_km": run,
                }
            )
    return rows
