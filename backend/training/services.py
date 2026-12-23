"""
Règles de l'entraînement : créer un plan, valider une séance, la déplacer, la modifier.

- Un seul plan actif à la fois ; les autres sont archivés.
- Valider une séance coche le streak du plan ce jour-là : faite = objectif réel, version
  allégée = simplifié, le minimum = minimum. Plusieurs séances le même jour : la meilleure
  compte. Une validation peut améliorer la coche du jour, jamais la baisser.
- Annuler une validation rend au jour sa coche d'avant (voir `DayMark`).
- Un jour du plan n'est jamais vide : sans séance, il porte une récupération, que l'app
  retire dès qu'une séance s'y pose.
- Une séance validée ne se déplace ni ne se modifie : il faut d'abord annuler.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, replace
from datetime import date, time, timedelta

from django.db import transaction
from django.utils import timezone

from contracts.models import Contract
from streaks import services as streak_services
from streaks.models import CheckIn, Level, Period, Streak

from . import bank, builder, importer, library, races, season, steps
from . import blocks as blocks_lib
from .blocks import Block, BlockError, Entry, Kind, References
from .checks import Check, Line, Mark, WeekLines, check_plan
from .models import (
    ROLE_SPORT,
    DayMark,
    Plan,
    Race,
    Result,
    Role,
    Session,
    Sport,
    Usage,
    Week,
)

LEVELS = {
    Result.DONE: Level.FULL,
    Result.ADAPTED: Level.SIMPLIFIED,
    Result.MINIMUM: Level.MINIMUM,
}
LATE_DAYS = 7
DETAILED_WEEKS = 8
SEASON_WEEKS = 52
PREVIEW_WEEKS = 16
SETTINGS = ("ref_10k", "days", "rest_day", "minutes", "emphasis", "strength", "runs", "trail")
# Part d'une séance prévue qui compte comme faite, selon sa validation.
DONE_SHARE = {Result.DONE: 1.0, Result.ADAPTED: 0.7, Result.MINIMUM: 0.35}


class TrainingError(Exception):
    """Règle métier violée ; l'API la rend en 400 avec le message tel quel."""


def today() -> date:
    return timezone.localdate()


# --- Assistant ------------------------------------------------------------------------


def next_monday() -> date:
    """Aujourd'hui si c'est lundi, sinon le lundi qui vient."""
    day = today()
    return day + timedelta(days=-day.weekday() % 7)


def busy_days() -> list[list[str]]:
    """Par jour de la semaine, les streaks hebdomadaires déjà planifiés."""
    busy: list[list[str]] = [[] for _ in range(7)]
    for streak in Streak.objects.filter(archived_at__isnull=True, period=Period.WEEK):
        for weekday in streak.schedule_weekdays:
            busy[weekday].append(streak.name)
    return busy


def default_brief() -> dict:
    """
    Réponses proposées par l'assistant : la semaine type, resserrée les jours où un streak
    hebdomadaire est déjà planifié (Lindy Hop le mardi et le jeudi, par exemple).
    """
    busy = busy_days()
    usual = [30, 75, 150, 75, 75, 240, 180]
    days = [
        {"minutes": minutes, "limit": None, "fixed": [], "busy": busy[index]}
        for index, minutes in enumerate(usual)
    ]
    start = next_monday()
    daily = list(Streak.objects.filter(archived_at__isnull=True, period=Period.DAY))
    linked = next((s for s in daily if "séance" in s.full_label.lower()), None)
    return {
        "title": "",
        "goal": "",
        "start": start,
        "with_maybe": False,
        "ref_10k": bank.benchmarks_out()["run_10k"],
        "days": days,
        "rest_day": 0,
        "minutes": {"run": 150, "bike": 120, "swim": 60},
        "emphasis": "",
        "strength": 0,
        "runs": 5,
        "trail": False,
        "streak_id": linked.id if linked else None,
        "contract_id": None,
    }


def event_of(race: Race) -> season.Event:
    road = race.discipline == Race.Discipline.ROAD
    return season.Event(
        date=race.date,
        kind=races.kind_of(race),
        name=races.label(race),
        weight=races.weight_of(race),
        weekend=race.weekend_minutes,
        main=race.status == Race.Status.MAIN,
        goal=float(race.goal_seconds) if road and race.goal_seconds else None,
        km=race.distance_km if road else None,
    )


def plan_events(start: date, with_maybe: bool = False) -> list[season.Event]:
    """
    Les dossards d'un plan qui commence à `start`. Ceux d'avant comptent tant que leur récupération
    peut déborder sur lui, mais ne sont plus un objectif. Un jour porte une seule course : à date
    égale, un dossard ferme passe avant un envisagé.
    """
    found = Race.objects.filter(date__gte=start - timedelta(days=season.LONGEST_AFTER))
    if not with_maybe:
        found = found.exclude(status=Race.Status.MAYBE)
    by_date: dict[date, season.Event] = {}
    for race in sorted(found, key=lambda r: (r.status == Race.Status.MAYBE, r.id)):
        event = event_of(race)
        if event.date < start:
            event = replace(event, main=False)
        by_date.setdefault(race.date, event)
    return sorted(by_date.values(), key=lambda e: e.date)


def plan_specials(plan: Plan) -> dict[date, builder.Special]:
    """Les semaines à part d'un plan, au format du constructeur."""
    return {
        row.monday: builder.Special(
            {sport: frozenset(days) for sport, days in row.out.items() if days},
            tuple(row.minutes) if row.minutes else None,
        )
        for row in plan.specials.all()
    }


def plan_apart(plan: Plan) -> dict[date, set[str]]:
    """Les mêmes au format du contrôleur : les sports absents toute la semaine."""
    return {
        row.monday: {sport for sport, days in row.out.items() if len(days) == 7}
        for row in plan.specials.all()
    }


def plan_make_brief(plan: Plan, last: date) -> builder.Brief:
    """Les réponses du constructeur pour un plan, jusqu'à la semaine du lundi `last`."""
    brief = make_brief(plan.brief, plan.start_date, horizon(plan, last))
    brief.specials = plan_specials(plan)
    return brief


def make_brief(
    settings: dict, start: date, horizon: int, with_maybe: bool = False
) -> builder.Brief:
    """Réglages et dossards → réponses du constructeur, chronos lus."""
    try:
        ref = library.parse_time(settings["ref_10k"], 10)
    except library.TimeError as exc:
        raise TrainingError(str(exc)) from exc
    marks = bank.benchmarks()
    events = plan_events(start, with_maybe)
    mains = [e for e in events if e.main]
    return builder.Brief(
        start=start,
        days=[
            builder.Day(d["minutes"], d["limit"], [_fixed_slot(slot) for slot in d["fixed"]])
            for d in settings["days"]
        ],
        rest_day=settings["rest_day"],
        minutes=settings["minutes"],
        horizon=horizon,
        main=mains[0] if mains else None,
        later=mains[1:],
        sides=[e for e in events if not e.main],
        ref_10k=ref or marks.run_10k,
        emphasis=settings["emphasis"],
        strength=settings["strength"],
        runs=settings["runs"],
        trail=settings["trail"],
        swim_400=marks.swim_400,
        ftp=marks.ftp,
        library=bank.entries(),
    )


def _fixed_slot(slot: dict) -> builder.FixedSlot:
    """Un créneau fixe, qu'il vienne de l'API (heure) ou de la base (texte)."""
    at = slot["time"]
    return builder.FixedSlot(
        **slot | {"time": time.fromisoformat(at) if at and isinstance(at, str) else at}
    )


def draft(data: dict) -> tuple[builder.Brief, list[builder.DraftWeek]]:
    """
    L'aperçu d'un plan continu : jusqu'à la récupération de la dernière course principale des douze
    prochains mois, seize semaines au moins.
    """
    if data["start"] < today():
        raise TrainingError("Un plan commence aujourd'hui ou plus tard.")
    brief = make_brief(data, data["start"], SEASON_WEEKS, data["with_maybe"])
    try:
        weeks = builder.build(brief)
    except builder.BuilderError as exc:
        raise TrainingError(str(exc)) from exc
    last = max((w.number for w in weeks if w.goal), default=0)
    return brief, weeks[: max(PREVIEW_WEEKS, min(last, SEASON_WEEKS))]


def draft_lines(weeks: list[builder.DraftWeek]) -> list[WeekLines]:
    return [
        WeekLines(
            w.number,
            w.monday,
            w.phase,
            w.light,
            [Line(s.date, s.sport, s.role, s.duration, s.hard, s.race_kind) for s in w.sessions],
        )
        for w in weeks
    ]


def advice(brief: builder.Brief, weeks: list[builder.DraftWeek]) -> list[str]:
    """Ce que les règles ne bloquent pas mais qu'il vaut mieux savoir avant de s'engager."""
    notes = []
    current = sum(brief.minutes.values())
    first = weeks[0].load if weeks else 0
    main = brief.main
    if current and first > current * 1.15:
        notes.append(
            f"La première semaine demande {duration_text(first)}, pour {duration_text(current)} "
            "aujourd'hui : une séance a une durée minimale. Prévois de l'alléger."
        )
    distance = brief.refs.race_distance
    if main and main.goal and brief.ref_10k and distance:
        expected = library.predict(brief.ref_10k, 10, distance)
        if main.goal < expected * 0.97:
            notes.append(
                f"Objectif ambitieux : ton chrono sur 10 km annonce plutôt "
                f"{clock_text(expected)}. Les séances à allure course seront dures."
            )
    if not brief.ref_10k:
        notes.append("Sans chrono sur 10 km, les séances parlent en effort et non en allures.")
    notes += _time_advice(brief, weeks) + _race_advice(brief, weeks)
    days = [
        {"fixed": [{"sport": f.sport, "minutes": f.minutes} for f in d.fixed]} for d in brief.days
    ]
    notes += slot_notes(days, brief.minutes)
    if brief.race_kind in builder.LONG_KINDS:
        longest = max(
            (s.duration for w in weeks for s in w.sessions if s.role == Role.RUN_LONG), default=0
        )
        if longest < 105:
            notes.append(
                f"La plus longue sortie à pied fait {duration_text(longest)} : c'est court pour "
                "cette course. Allonge une journée, ou pars de plus loin."
            )
    return notes


def _time_advice(brief: builder.Brief, weeks: list[builder.DraftWeek]) -> list[str]:
    """Ce que le temps disponible a fait laisser de côté."""
    notes = []
    ordinary = [w for w in weeks if w.phase in builder.BUILDING and not w.suspended and not w.shock]
    if not ordinary:
        return notes
    placed = sum(s.role == Role.STRENGTH for w in ordinary for s in w.training)
    if brief.strength and placed < 0.75 * brief.strength * len(ordinary):
        notes.append(
            f"Le renfo demandé ne tient que {placed} fois sur {brief.strength * len(ordinary)} : "
            "les journées sont trop courtes."
        )
    if brief.emphasis and not any(
        s.sport == brief.emphasis and s.extra for w in ordinary for s in w.training
    ):
        sport = Sport(brief.emphasis).label.lower()
        notes.append(
            f"Pas de séance en plus en {sport} : le volume actuel ou le temps n'en laissent pas."
        )
    return notes


def _race_advice(brief: builder.Brief, weeks: list[builder.DraftWeek]) -> list[str]:
    """Week-ends chocs demandés et vraiment posés, dossards mal placés."""
    notes = []
    end = weeks[-1].monday + timedelta(days=6) if weeks else brief.start
    for event in brief.events:
        if event.date > end or not event.weekend or not event.heavy:
            continue
        wanted, done = season.SHOCKS[event.weight], sum(w.shock == event for w in weeks)
        if done < wanted and event.date >= brief.start:
            notes.append(
                f"{event.label} : {done} week-end{'s' if done > 1 else ''} choc"
                f"{'s posés' if done > 1 else ' posé'} sur {wanted}. "
                "Il faut samedi et dimanche libres, assez de charge déjà faite, et aucun autre "
                "dossard autour."
            )
    for event in brief.sides:
        for goal in brief.mains:
            if event.heavy and event.date <= end and 0 < (goal.date - event.date).days < 84:
                notes.append(
                    f"{event.label} tombe moins de 12 semaines avant {goal.label} : sa "
                    "récupération passe avant, et en raccourcit la préparation."
                )
    return notes


def duration_text(minutes: float) -> str:
    hours, rest = divmod(round(minutes), 60)
    return f"{hours} h {rest:02d}" if hours else f"{rest} min"


def clock_text(seconds: float) -> str:
    total = round(seconds)
    hours, rest = divmod(total, 3600)
    minutes = rest // 60
    return f"{hours} h {minutes:02d}" if hours else f"{minutes} min {rest % 60:02d}"


@transaction.atomic
def create_plan(data: dict) -> Plan:
    """Construit et enregistre le plan : exactement celui de l'aperçu, pour les mêmes réponses."""
    if Plan.objects.filter(archived_at__isnull=True).exists():
        raise TrainingError("Un plan est déjà en cours : archive-le avant d'en créer un autre.")
    title = data["title"].strip()
    if not title:
        raise TrainingError("Donne un nom au plan.")
    brief, _ = draft(data | {"with_maybe": False})
    plan = Plan.objects.create(
        title=title,
        goal=data["goal"].strip(),
        race_kind=brief.race_kind,
        race_date=brief.race_date,
        start_date=brief.start,
        streak=_streak(data["streak_id"]),
        contract=_contract(data["contract_id"]),
        brief={key: data["raw"][key] for key in SETTINGS},
        continuous=True,
    )
    keep_ahead(plan)
    return plan


# --- Plan continu ---------------------------------------------------------------------


def past_week(week: Week, ref_day: date) -> builder.PastWeek:
    """Une semaine de la base, telle que le constructeur la reprend."""
    sessions, planned, done, judged = [], 0, 0.0, False
    for s in week.sessions.all():
        sessions.append(
            builder.DraftSession(
                s.date, s.role, s.title, "", s.duration, s.hard, template_key=s.template_key
            )
        )
        if s.role in builder.NOT_TRAINING:
            continue
        judged = judged or s.result != Result.TODO
        if s.role in builder.NOT_LOAD:
            continue
        planned += s.duration
        done += s.duration * DONE_SHARE.get(s.result, 0)
    judged = judged and week.monday + timedelta(days=7) <= ref_day
    minutes = round(done) if judged else planned
    return builder.PastWeek(
        week.number,
        week.monday,
        week.phase,
        week.light,
        sessions,
        minutes,
        planned,
        judged,
        week.state,
    )


def horizon(plan: Plan, last: date) -> int:
    return max(1, (last - plan.start_date).days // 7 + 1)


def special_weeks():
    """Le module des semaines à part, qui importe celui-ci."""
    from . import special

    return special


def last_detailed(plan: Plan) -> date:
    """Le lundi de la dernière semaine à détailler : la semaine en cours et les sept suivantes."""
    first = max(plan.start_date, builder.monday_of(today()))
    return first + timedelta(weeks=DETAILED_WEEKS - 1)


@transaction.atomic
def keep_ahead(plan: Plan) -> bool:
    """
    Ajoute les semaines qui manquent pour en avoir toujours huit de détaillées. Ne touche à aucune
    semaine existante. Une semaine passée sans l'app est créée vide : rien n'y était prévu.
    """
    if not plan.continuous or plan.archived_at:
        return False
    last = last_detailed(plan)
    if plan.weeks.filter(monday=last).exists() and plan.weeks.count() >= horizon(plan, last):
        return False
    # Verrou : deux ouvertures de l'app en même temps n'ajoutent pas deux fois la même semaine.
    Plan.objects.select_for_update().get(pk=plan.pk)
    brief = plan_make_brief(plan, last)
    this_monday = builder.monday_of(today())
    existing = {w.monday: w for w in plan.weeks.prefetch_related("sessions")}
    mondays = [plan.start_date + timedelta(weeks=i) for i in range(horizon(plan, last))]
    phases = {w.monday: w for w in builder.skeleton(brief)}
    for monday in mondays:
        if monday in existing:
            continue
        if monday < this_monday:
            empty = phases[monday]
            existing[monday] = _save_week(plan, empty, [])
            continue
        past = [past_week(w, today()) for m, w in existing.items() if m < monday]
        announced = plan.specials.filter(monday=monday).first()
        if announced:
            # D'abord la semaine d'origine, pour pouvoir la rendre, puis sa forme à part.
            plain = replace(
                brief, specials={m: s for m, s in brief.specials.items() if m != monday}
            )
            drafted = builder.extend(plain, past, monday, today())[0]
            _save_week(plan, drafted, drafted.sessions)
            special_weeks().settle(plan, announced)
            existing[monday] = plan.weeks.prefetch_related("sessions").get(monday=monday)
            continue
        for drafted in builder.extend(brief, past, monday, today()):
            if drafted.monday in existing or drafted.monday in brief.specials:
                break
            existing[drafted.monday] = _save_week(plan, drafted, drafted.sessions)
    return True


def _save_week(plan: Plan, item: builder.DraftWeek, sessions: list) -> Week:
    week = Week.objects.create(
        plan=plan,
        number=item.number,
        monday=item.monday,
        phase=item.phase,
        light=item.light,
        focus=item.focus,
        state=item.state,
        inputs=inputs_of(plan),
    )
    Session.objects.bulk_create(from_draft(week, s) for s in sessions)
    return week


def digest(value) -> str:
    """Empreinte courte et stable d'une valeur : deux empreintes égales, deux valeurs égales."""
    text = json.dumps(value, sort_keys=True, default=str)
    return hashlib.sha256(text.encode()).hexdigest()[:32]


def inputs_of(plan: Plan) -> dict:
    """Ce dont dépendent les semaines : si ça n'a pas changé, il n'y a rien à mettre à jour."""
    events = [asdict(e) for e in plan_events(plan.start_date)]
    return {"settings": digest(plan.brief), "races": digest(events)}


def season_weeks(plan: Plan) -> list[dict]:
    """
    Douze mois : les semaines détaillées telles qu'elles sont en base, les suivantes telles que le
    plan les construirait aujourd'hui. Rien n'est écrit.
    """
    first = max(plan.start_date, builder.monday_of(today()))
    last = first + timedelta(weeks=SEASON_WEEKS - 1)
    events = plan_events(plan.start_date)
    rows = []
    stored = list(plan.weeks.prefetch_related("sessions"))
    for week in stored:
        if week.monday < first:
            continue
        sessions = [s for s in week.sessions.all() if s.role not in builder.NOT_TRAINING]
        longs = [s for s in sessions if s.template_key.startswith("choc-")]
        rows.append(
            {
                "monday": week.monday,
                "number": week.number,
                "phase": week.phase,
                "light": week.light,
                "shock": bool(longs),
                "focus": week.focus,
                "minutes": sum(s.duration for s in sessions),
                "sessions": len(sessions),
            }
        )
    following = max((w.monday for w in stored), default=first - timedelta(weeks=1))
    following += timedelta(weeks=1)
    if plan.continuous and following <= last:
        brief = plan_make_brief(plan, last)
        past = [past_week(w, today()) for w in stored]
        try:
            drafted = builder.extend(brief, past, following, today())
        except builder.BuilderError as exc:
            raise TrainingError(str(exc)) from exc
        for week in drafted:
            rows.append(
                {
                    "monday": week.monday,
                    "number": None,
                    "phase": week.phase,
                    "light": week.light,
                    "shock": week.shock is not None,
                    "focus": week.focus,
                    "minutes": week.minutes,
                    "sessions": len(week.training),
                }
            )
    apart = set(plan.specials.values_list("monday", flat=True))
    for row in rows:
        row["special"] = row["monday"] in apart
        end = row["monday"] + timedelta(days=7)
        row["races"] = [e for e in events if row["monday"] <= e.date < end]
    return rows


def settings_out(plan: Plan) -> dict:
    busy = busy_days()
    days = [day | {"busy": busy[index]} for index, day in enumerate(plan.brief["days"])]
    notes = slot_notes(plan.brief["days"], plan.brief["minutes"])
    return {key: plan.brief[key] for key in SETTINGS} | {"days": days, "notes": notes}


SLOT_SPORTS = {Sport.RUN: "course à pied", Sport.BIKE: "vélo", Sport.SWIM: "natation"}


def slot_notes(days: list[dict], minutes: dict) -> list[str]:
    """
    Les créneaux fixes prennent leur temps sur celui de leur sport : s'ils dépassent le volume
    déclaré, les autres séances de ce sport tombent à leur minimum ou disparaissent.
    """
    notes = []
    for sport, name in SLOT_SPORTS.items():
        held = sum(
            slot["minutes"] for day in days for slot in day["fixed"] if slot["sport"] == sport
        )
        declared = minutes.get(sport, 0)
        if held > declared:
            notes.append(
                f"Tes créneaux fixes de {name} font {duration_text(held)} par semaine, pour "
                f"{duration_text(declared)} déclarés : les autres séances de {name} sont au "
                "minimum ou laissées de côté. Si c'est ton vrai volume, monte-le dans "
                "« Mon niveau »."
            )
    return notes


def save_settings(plan: Plan, data: dict, raw: dict) -> Plan:
    """Nouveaux réglages. Les semaines déjà détaillées ne changent pas."""
    if not plan.continuous:
        raise TrainingError("Passe d'abord ce plan en plan continu.")
    brief = make_brief(data, plan.start_date, DETAILED_WEEKS)
    try:
        builder.check_answers(brief)
    except builder.BuilderError as exc:
        raise TrainingError(str(exc)) from exc
    plan.brief = {key: raw[key] for key in SETTINGS}
    plan.save()
    return plan


@transaction.atomic
def convert(plan: Plan, restart: bool) -> Plan:
    """
    Passe un ancien plan, qui avait une fin, en plan continu. Le passé et la semaine en cours ne
    changent pas ; une semaine où une séance est validée ou retouchée non plus. `restart` refait le
    reste dès lundi prochain, sinon les semaines prévues restent jusqu'à la huitième.
    """
    if plan.continuous:
        raise TrainingError("Ce plan est déjà continu.")
    if plan.archived_at:
        raise TrainingError("Reprends d'abord ce plan : il est archivé.")
    old = plan.brief or {}
    settings = {key: value for key, value in default_brief().items() if key in SETTINGS}
    settings |= {key: old[key] for key in SETTINGS if key in old}
    settings["days"] = [
        {"minutes": d["minutes"], "limit": d.get("limit"), "fixed": d["fixed"]}
        for d in settings["days"]
    ]
    plan.brief = settings
    plan.continuous = True
    plan.save()
    first = builder.monday_of(today()) + timedelta(weeks=1)
    kept = first if restart else first + timedelta(weeks=DETAILED_WEEKS - 1)
    for week in plan.weeks.filter(monday__gte=kept).prefetch_related("sessions"):
        if not any(is_mine(s) for s in week.sessions.all()):
            week.delete()
    keep_ahead(plan)
    return plan


def is_mine(session: Session) -> bool:
    """Validée, ajoutée, déplacée ou retouchée à la main : l'app n'y touche plus."""
    return (
        session.touched
        or session.result != Result.TODO
        or session.date != session.planned_date
        or bool(session.note)
    )


def brief_marks(brief: builder.Brief) -> list[Mark]:
    return [Mark(e.date, e.weight, e.main, e.weekend, e.kind) for e in brief.events]


def plan_marks(plan: Plan) -> list[Mark]:
    """Les dossards d'un plan, au format du contrôleur : les siens, ou sa copie s'il a une fin."""
    if plan.continuous:
        events = plan_events(plan.start_date)
        return [Mark(e.date, e.weight, e.main, e.weekend, e.kind) for e in events]
    return [
        Mark(date.fromisoformat(r["date"]), r["weight"], r["main"], r["weekend"])
        for r in (plan.brief or {}).get("races", [])
    ]


def plan_runs(plan: Plan) -> int:
    """Courses à pied visées par semaine. Les plans d'avant ce réglage en visaient trois."""
    return (plan.brief or {}).get("runs", 3)


def from_draft(week: Week, s: builder.DraftSession) -> Session:
    return Session(
        week=week,
        date=s.date,
        planned_date=s.date,
        time=s.time,
        sport=s.sport,
        role=s.role,
        title=s.title[:120],
        content=s.content,
        duration=s.duration,
        hard=s.hard,
        race_kind=s.race_kind,
        auto=s.auto,
        template_key=s.template_key,
        blocks=[b.to_dict() for b in s.blocks],
    )


def _streak(streak_id: int | None) -> Streak | None:
    if not streak_id:
        return None
    streak = Streak.objects.filter(pk=streak_id, archived_at__isnull=True).first()
    if streak is None:
        raise TrainingError("Streak introuvable ou archivé.")
    return streak


def _contract(contract_id: int | None) -> Contract | None:
    if not contract_id:
        return None
    contract = Contract.objects.filter(pk=contract_id).first()
    if contract is None:
        raise TrainingError("Contrat introuvable.")
    return contract


@transaction.atomic
def update_plan(plan: Plan, data: dict) -> Plan:
    """Titre, objectif, streak, contrat, archivage. Rien ici ne touche aux séances."""
    if "title" in data:
        if not (data["title"] or "").strip():
            raise TrainingError("Donne un nom au plan.")
        plan.title = data["title"].strip()
    if "goal" in data:
        plan.goal = (data["goal"] or "").strip()
    if "streak_id" in data:
        plan.streak = _streak(data["streak_id"])
    if "contract_id" in data:
        plan.contract = _contract(data["contract_id"])
    if "archived" in data:
        if not data["archived"] and _other_active(plan):
            raise TrainingError("Un autre plan est en cours : archive-le d'abord.")
        plan.archived_at = timezone.now() if data["archived"] else None
    plan.save()
    return plan


def _other_active(plan: Plan) -> bool:
    return Plan.objects.filter(archived_at__isnull=True).exclude(pk=plan.pk).exists()


def delete_plan(plan: Plan) -> None:
    """Un plan se supprime tant que rien n'y a été validé ; ensuite il s'archive."""
    if Session.objects.filter(week__plan=plan).exclude(result=Result.TODO).exists():
        raise TrainingError("Ce plan a des séances validées : archive-le plutôt.")
    plan.delete()


# --- Séances --------------------------------------------------------------------------


@transaction.atomic
def set_result(session: Session, result: str, note: str | None = None) -> Session:
    """Valide, saute ou remet à faire une séance, puis met le streak d'accord."""
    if result != Result.TODO and session.date > today():
        raise TrainingError("Impossible de valider une séance à venir : déplace-la d'abord.")
    session.result = result
    session.result_at = None if result == Result.TODO else timezone.now()
    if note is not None:
        session.note = note.strip()
    session.save()
    apply_to_streak(session.week.plan, session.date)
    return session


def apply_to_streak(plan: Plan, day: date) -> None:
    """Aligne la coche du jour sur les séances validées, sans perdre une coche faite à la main."""
    streak = plan.streak
    if streak is None or streak.archived:
        return
    results = Session.objects.filter(week__plan=plan, date=day).values_list("result", flat=True)
    levels = [LEVELS[r] for r in results if r in LEVELS]
    mark = DayMark.objects.filter(streak=streak, date=day).first()
    checkin = CheckIn.objects.filter(streak=streak, date=day).first()
    current = checkin.level if checkin else None
    if mark is None and not levels:
        return
    base = mark.base_level if mark and mark.written_level == current else current
    wanted = max([level for level in [base, *levels] if level is not None], default=None)
    if wanted is None:
        streak_services.delete_checkin(streak, day)
    elif wanted != current:
        note = checkin.note if checkin else ""
        streak_services.record_checkin(streak, day, wanted, note)
    if levels and wanted is not None:
        DayMark.objects.update_or_create(
            streak=streak, date=day, defaults={"base_level": base, "written_level": wanted}
        )
    elif mark:
        mark.delete()


def _editable(session: Session) -> None:
    if session.result != Result.TODO:
        raise TrainingError("Séance déjà traitée : annule d'abord sa validation.")


def _week_of(plan: Plan, day: date) -> Week:
    week = plan.weeks.filter(monday=builder.monday_of(day)).first()
    if week is None:
        raise TrainingError("Ce jour est hors des semaines détaillées du plan.")
    return week


@transaction.atomic
def update_session(session: Session, data: dict) -> Session:
    """Déplace ou modifie une séance à faire."""
    _editable(session)
    plan, origin = session.week.plan, session.date
    if "title" in data:
        if not (data["title"] or "").strip():
            raise TrainingError("Une séance a un titre.")
        session.title = data["title"].strip()
    blocks = data.get("blocks")
    if blocks is None and any(
        key in data and data[key] != getattr(session, key) for key in ("content", "duration")
    ):
        # Texte repris à la main : les blocs ne le décrivent plus.
        session.blocks = []
    for key in ("content", "duration", "hard", "time"):
        if key in data and (blocks is None or key in ("hard", "time")):
            setattr(session, key, data[key])
    if "role" in data and data["role"] != session.role:
        if Role.RACE in (data["role"], session.role):
            raise TrainingError("Une course ne change pas de nature.")
        session.role = data["role"]
        session.sport = ROLE_SPORT[data["role"]]
    if blocks is not None:
        _write_blocks(session, blocks, plan_references(plan))
    target = data.get("date") or origin
    if target != origin:
        session.week = _week_of(plan, target)
        session.date = target
    session.auto, session.touched = False, True
    session.save()
    if target != origin:
        keep_days_filled(plan, origin)
        keep_days_filled(plan, target)
    return session


@transaction.atomic
def add_session(plan: Plan, data: dict) -> Session:
    week = _week_of(plan, data["date"])
    if data["role"] == Role.RACE:
        raise TrainingError("Une course se déclare dans l'onglet Dossards.")
    if not data["title"].strip():
        raise TrainingError("Une séance a un titre.")
    session = Session.objects.create(
        week=week,
        date=data["date"],
        planned_date=data["date"],
        time=data.get("time"),
        sport=ROLE_SPORT[data["role"]],
        role=data["role"],
        title=data["title"].strip(),
        content=data.get("content", ""),
        duration=data.get("duration", 0),
        hard=data.get("hard", False),
        touched=True,
    )
    if data.get("blocks") is not None:
        _write_blocks(session, data["blocks"], plan_references(plan))
        session.save()
    keep_days_filled(plan, session.date)
    return session


def _session_blocks(role: str, raw: list[dict]) -> list[Block]:
    """Les étapes envoyées pour une séance du plan, vérifiées. Lève `TrainingError`."""
    if ROLE_SPORT[role] in (Sport.RACE, Sport.RECOVERY):
        raise TrainingError("Une course ou une récupération ne se décrit pas en étapes.")
    items = [Block.of(b) for b in raw]
    try:
        blocks_lib.check(items, role)
    except BlockError as exc:
        raise TrainingError(str(exc)) from exc
    if any(b.value_max is not None or b.reps_max is not None for b, _ in blocks_lib.expand(items)):
        raise TrainingError("Une séance du plan est figée : pas de fourchette dans ses étapes.")
    return items


def _write_blocks(session: Session, raw: list[dict], refs: References) -> None:
    """Les étapes deviennent le contenu : texte et durée s'en déduisent."""
    items = _session_blocks(session.role, raw)
    session.blocks = [b.to_dict() for b in items]
    session.content = "\n".join(blocks_lib.lines(items, session.role, refs))
    session.duration = blocks_lib.total_minutes(items, session.role, 0, refs)


def session_watch(session: Session) -> dict:
    """La séance telle que la montre la verra ; vide sans étapes."""
    if not session.blocks or session.sport in (Sport.RACE, Sport.RECOVERY):
        return {"steps": [], "warnings": []}
    refs = plan_references(session.week.plan)
    return steps.watch([Block.of(b) for b in session.blocks], session.role, refs)


def preview_session(session: Session, role: str, raw: list[dict]) -> dict:
    """Ce que donneraient ces étapes dans le plan, avec les repères du plan. N'écrit rien."""
    items = _session_blocks(role, raw)
    refs = plan_references(session.week.plan)
    return {
        "duration": blocks_lib.total_minutes(items, role, 0, refs),
        "intensity": blocks_lib.intensity(items, role),
        "lines": blocks_lib.lines(items, role, refs),
        "watch": steps.watch(items, role, refs),
    }


@transaction.atomic
def delete_session(session: Session) -> None:
    _editable(session)
    plan, day = session.week.plan, session.date
    session.delete()
    keep_days_filled(plan, day)


def keep_days_filled(plan: Plan, day: date) -> None:
    """Pose une récupération sur un jour vide, retire celle de l'app s'il ne l'est plus."""
    sessions = list(Session.objects.filter(week__plan=plan, date=day))
    automatic = [s for s in sessions if s.auto and s.result == Result.TODO]
    if not sessions:
        from_draft(_week_of(plan, day), builder.recovery_session(day)).save()
    elif len(sessions) > len(automatic):
        for s in automatic:
            s.delete()


# --- Lecture --------------------------------------------------------------------------


def week_lines(week: Week) -> WeekLines:
    """Semaine telle qu'elle est en base, au format du contrôleur. Une séance sautée ne compte
    plus dans le minimum : c'est le prévu restant et le fait qui le tiennent."""
    return WeekLines(
        week.number,
        week.monday,
        week.phase,
        week.light,
        [
            Line(s.date, s.sport, s.role, s.duration, s.hard, s.race_kind)
            for s in week.sessions.all()
            if s.result != Result.SKIPPED
        ],
    )


def plan_checks(plan: Plan) -> list[Check]:
    return check_plan(
        [week_lines(w) for w in plan.weeks.all()],
        plan_marks(plan),
        plan_runs(plan),
        apart=plan_apart(plan),
    )


def is_late(session: Session, ref_day: date) -> bool:
    """Séance passée encore à faire. Une récupération oubliée ne se rattrape pas."""
    return (
        session.result == Result.TODO and session.date < ref_day and session.sport != Sport.RECOVERY
    )


def completion(sessions: list[Session], ref_day: date) -> dict:
    """
    Part des séances faites parmi celles dont le jour est passé ou qui sont déjà traitées,
    hors récupération. Les trois niveaux comptent comme faits, comme pour un streak.
    """
    counted = [
        s
        for s in sessions
        if s.sport != Sport.RECOVERY and (s.date < ref_day or s.result != Result.TODO)
    ]
    done = [s for s in counted if s.result in LEVELS]
    return {
        "due": len(counted),
        "done": len(done),
        "full": sum(s.result == Result.DONE for s in done),
        "rate": round(len(done) / len(counted), 3) if counted else None,
    }


def active_plan() -> Plan | None:
    return (
        Plan.objects.filter(archived_at__isnull=True)
        .select_related("streak", "contract")
        .prefetch_related("weeks__sessions")
        .first()
    )


def current_plan() -> Plan | None:
    """Le plan en cours, ses semaines à venir ajoutées s'il en manque."""
    plan = active_plan()
    if plan and keep_ahead(plan):
        plan = active_plan()
    return plan


def today_sessions(plan: Plan) -> tuple[list[Session], list[Session]]:
    """(séances du jour, séances en retard des sept derniers jours)."""
    ref_day = today()
    sessions = [s for w in plan.weeks.all() for s in w.sessions.all()]
    mine = [s for s in sessions if s.date == ref_day]
    since = ref_day - timedelta(days=LATE_DAYS)
    late = [s for s in sessions if is_late(s, ref_day) and s.date >= since]
    return mine, late


# --- Séances de la banque dans le plan ------------------------------------------------


def plan_references(plan: Plan) -> References:
    """Les repères d'un plan : ses réponses d'abord, les repères courants pour le reste."""
    marks, brief = bank.benchmarks(), plan.brief or {}
    ref = library.parse_time(brief.get("ref_10k", ""), 10) or marks.run_10k
    if plan.continuous:
        goal = next_goal(plan)
        kind, seconds, km = (goal.kind, goal.goal, goal.km) if goal else ("", None, None)
        return References(ref, marks.swim_400, marks.ftp, kind, seconds, km)
    distance = brief.get("race_km") or library.DISTANCES.get(plan.race_kind)
    seconds = brief.get("goal_seconds")
    if seconds is None and distance and brief.get("goal_time"):
        # Plans créés avant les dossards : le chrono visé y est en texte.
        seconds = library.parse_time(brief["goal_time"], distance)
    return References(ref, marks.swim_400, marks.ftp, plan.race_kind, seconds, brief.get("race_km"))


def next_goal(plan: Plan) -> season.Event | None:
    """La prochaine course principale d'un plan continu."""
    coming = plan_events(plan.start_date)
    return next((e for e in coming if e.main and e.date >= today()), None)


def plan_race(plan: Plan) -> tuple[str, date | None]:
    """Type et date de la course principale que vise le plan aujourd'hui."""
    if not plan.continuous:
        return plan.race_kind, plan.race_date
    goal = next_goal(plan)
    return (goal.kind, goal.date) if goal else ("", None)


def _swappable(session: Session) -> None:
    _editable(session)
    if session.sport in (Sport.RACE, Sport.RECOVERY):
        raise TrainingError("Cette séance ne se remplace pas par une séance de la banque.")


def swap_options(session: Session) -> list[tuple[Entry, bool]]:
    """
    Les séances de la banque du même sport, avec « tient dans la durée prévue ? ». D'abord
    celles qui tiennent, puis celles du même type, adaptées à la phase et à la course, favorites,
    et le moins déjà posées dans le plan.
    """
    _swappable(session)
    plan = session.week.plan
    refs = plan_references(plan)
    used: dict[str, int] = {}
    for key in Session.objects.filter(week__plan=plan).values_list("template_key", flat=True):
        used[key] = used.get(key, 0) + 1
    rows = []
    for rank, entry in enumerate(bank.entries()):
        if ROLE_SPORT[entry.role] != session.sport or entry.usage == Usage.OFF:
            continue
        fits = entry.bounds(refs)[0] <= max(session.duration, 15) + 5
        order = (
            not fits,
            entry.role != session.role,
            not entry.usable(session.week.phase, plan_race(plan)[0]),
            used.get(entry.key, 0),
            not entry.favorite,
            rank,
        )
        rows.append((order, entry, fits))
    return [(entry, fits) for _, entry, fits in sorted(rows, key=lambda r: r[0])]


@transaction.atomic
def swap_session(session: Session, key: str | None) -> Session:
    """
    Remplace le contenu d'une séance par une copie d'une séance de la banque, ajustée à la
    durée prévue. Sans clé, l'app propose : la première qui convient et qui n'est pas celle-là.
    """
    if key:
        _swappable(session)
        entry = bank.find(key)
        if ROLE_SPORT[entry.role] != session.sport:
            raise TrainingError("Cette séance est d'un autre sport.")
    else:
        entry = _next_option(session)
    refs = plan_references(session.week.plan)
    chosen = blocks_lib.fit(entry.blocks, entry.role, session.duration, refs)
    session.role = entry.role
    session.title = entry.title[:120]
    session.blocks = [b.to_dict() for b in chosen]
    session.content = "\n".join(blocks_lib.lines(chosen, entry.role, refs))
    session.duration = blocks_lib.total_minutes(chosen, entry.role, 0, refs)
    session.hard = entry.is_hard or (entry.role == Role.RUN_LONG and entry.hard is not False)
    session.template_key = entry.key
    session.auto, session.touched = False, True
    session.save()
    return session


def _next_option(session: Session) -> Entry:
    """
    La suivante dans la liste des séances équivalentes : même type, adaptée à la phase, et pas
    plus dure que celle qu'elle remplace. La liste est parcourue en boucle, dans l'ordre de la
    banque, pour que recliquer finisse par les montrer toutes.
    """
    _swappable(session)
    plan, refs = session.week.plan, plan_references(session.week.plan)
    options = [
        e
        for e in bank.entries()
        if e.role == session.role
        and e.usable(session.week.phase, plan_race(plan)[0])
        and e.bounds(refs)[0] <= max(session.duration, 15) + 5
        and (session.hard or not e.is_hard)
    ]
    keys = [e.key for e in options]
    start = keys.index(session.template_key) + 1 if session.template_key in keys else 0
    others = [e for e in options[start:] + options[:start] if e.key != session.template_key]
    if not others:
        raise TrainingError(
            "Aucune autre séance équivalente dans la banque : choisis-en une à la main."
        )
    return others[0]


def as_template(session: Session) -> dict:
    """Une séance du plan, prête à entrer dans la banque : ses blocs, sinon son texte lu."""
    if session.sport in (Sport.RACE, Sport.RECOVERY):
        raise TrainingError("Cette séance ne se met pas dans la banque.")
    items = [Block.of(b) for b in session.blocks]
    if not items:
        items = _blocks_of_text(session)
    hard = None
    role_hard = session.role in (Role.RUN_LONG, Role.RUN_QUALITY, Role.BIKE_QUALITY)
    if session.hard != (blocks_lib.intensity(items, session.role) == "hard") and not role_hard:
        hard = session.hard
    return {
        "title": session.title,
        "role": session.role,
        "blocks": [b.to_dict() for b in items],
        "phases": [],
        "races": [],
        "gear": [],
        "usage": Usage.AUTO,
        "favorite": False,
        "hard": hard,
    }


def _blocks_of_text(session: Session) -> list[Block]:
    """Le texte relu en blocs s'il est entièrement compris, sinon gardé tel quel."""
    whole = [Block(Kind.TEXT, value=session.duration, note=session.content or session.title)]
    draft = importer.read_session(session.content, session.sport) if session.content else None
    if draft is None or draft.unread or not draft.blocks:
        return whole
    try:
        blocks_lib.check(draft.blocks, session.role)
    except BlockError:
        return whole
    return draft.blocks
