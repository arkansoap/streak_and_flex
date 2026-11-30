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

from datetime import date, timedelta

from django.db import transaction
from django.utils import timezone

from contracts.models import Contract
from streaks import services as streak_services
from streaks.models import CheckIn, Level, Period, Streak

from . import builder, library
from .checks import Check, Line, WeekLines, check_plan
from .models import (
    ROLE_SPORT,
    DayMark,
    Phase,
    Plan,
    RaceKind,
    Result,
    Role,
    Session,
    Sport,
    Template,
    Week,
)

LEVELS = {
    Result.DONE: Level.FULL,
    Result.ADAPTED: Level.SIMPLIFIED,
    Result.MINIMUM: Level.MINIMUM,
}
LATE_DAYS = 7


class TrainingError(Exception):
    """Règle métier violée ; l'API la rend en 400 avec le message tel quel."""


def today() -> date:
    return timezone.localdate()


# --- Assistant ------------------------------------------------------------------------


def next_monday() -> date:
    """Aujourd'hui si c'est lundi, sinon le lundi qui vient."""
    day = today()
    return day + timedelta(days=-day.weekday() % 7)


def default_brief() -> dict:
    """
    Réponses proposées par l'assistant : la semaine type, resserrée les jours où un streak
    hebdomadaire est déjà planifié (Lindy Hop le mardi et le jeudi, par exemple).
    """
    busy: dict[int, list[str]] = {index: [] for index in range(7)}
    weekly = Streak.objects.filter(archived_at__isnull=True, period=Period.WEEK)
    for streak in weekly:
        for weekday in streak.schedule_weekdays:
            busy[weekday].append(streak.name)
    usual = [(0, 30), (1, 75), (2, 150), (1, 75), (1, 75), (1, 240), (1, 180)]
    days = [
        {"sessions": s, "minutes": m, "fixed": [], "busy": busy[index]}
        for index, (s, m) in enumerate(usual)
    ]
    daily = list(Streak.objects.filter(archived_at__isnull=True, period=Period.DAY))
    linked = next((s for s in daily if "séance" in s.full_label.lower()), None)
    return {
        "title": "",
        "goal": "",
        "start": next_monday(),
        "weeks": 8,
        "race_kind": "",
        "race_date": None,
        "race_name": "",
        "goal_time": "",
        "ref_10k": "",
        "side_races": [],
        "days": days,
        "rest_day": 0,
        "minutes": {"run": 150, "bike": 120, "swim": 60},
        "emphasis": "",
        "strength": 0,
        "trail": False,
        "streak_id": linked.id if linked else None,
        "contract_id": None,
    }


def to_brief(data: dict) -> builder.Brief:
    """Réponses de l'API → réponses du constructeur, chronos lus."""
    if data["start"] < today():
        raise TrainingError("Un plan commence aujourd'hui ou plus tard.")
    distance = library.DISTANCES.get(data["race_kind"])
    try:
        ref = library.parse_time(data["ref_10k"], 10)
        goal = library.parse_time(data["goal_time"], distance) if distance else None
    except library.TimeError as exc:
        raise TrainingError(str(exc)) from exc
    return builder.Brief(
        start=data["start"],
        days=[
            builder.Day(
                d["sessions"], d["minutes"], [builder.FixedSlot(**slot) for slot in d["fixed"]]
            )
            for d in data["days"]
        ],
        rest_day=data["rest_day"],
        minutes=data["minutes"],
        weeks=data["weeks"],
        race_kind=data["race_kind"],
        race_date=data["race_date"],
        race_name=data["race_name"].strip(),
        ref_10k=ref,
        goal=goal,
        side_races=[builder.SideRace(**r) for r in data["side_races"]],
        emphasis=data["emphasis"],
        strength=data["strength"],
        trail=data["trail"],
        templates=[
            builder.CustomTemplate(t.role, t.phases, t.title, t.content, t.duration)
            for t in Template.objects.all()
        ],
    )


def draft(data: dict) -> tuple[builder.Brief, list[builder.DraftWeek]]:
    brief = to_brief(data)
    try:
        return brief, builder.build(brief)
    except builder.BuilderError as exc:
        raise TrainingError(str(exc)) from exc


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
    first = weeks[0].minutes if weeks else 0
    if current and first > current * 1.15:
        notes.append(
            f"La première semaine demande {duration_text(first)}, pour {duration_text(current)} "
            "aujourd'hui : c'est le minimum de sept séances qui l'impose. Prévois de l'alléger."
        )
    if brief.goal and brief.ref_10k and brief.race_kind in library.DISTANCES:
        distance = library.DISTANCES[brief.race_kind]
        expected = library.predict(brief.ref_10k, 10, distance)
        if brief.goal < expected * 0.97:
            notes.append(
                f"Objectif ambitieux : ton chrono sur 10 km annonce plutôt "
                f"{clock_text(expected)}. Les séances à allure course seront dures."
            )
    if not brief.ref_10k:
        notes.append("Sans chrono sur 10 km, les séances parlent en effort et non en allures.")
    if brief.race_kind in (RaceKind.MARATHON, RaceKind.TRAIL, RaceKind.TRI_L):
        longest = max(
            (s.duration for w in weeks for s in w.sessions if s.role == Role.RUN_LONG), default=0
        )
        if longest < 105:
            notes.append(
                f"La plus longue sortie à pied fait {duration_text(longest)} : c'est court pour "
                "cette course. Allonge une journée, ou pars de plus loin."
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
    brief, weeks = draft(data)
    plan = Plan.objects.create(
        title=title,
        goal=data["goal"].strip(),
        race_kind=brief.race_kind,
        race_date=brief.race_date,
        start_date=brief.start,
        streak=_streak(data["streak_id"]),
        contract=_contract(data["contract_id"]),
        brief=data["raw"],
    )
    for item in weeks:
        week = Week.objects.create(
            plan=plan,
            number=item.number,
            monday=item.monday,
            phase=item.phase,
            light=item.light,
            focus=item.focus,
        )
        Session.objects.bulk_create(_from_draft(week, s) for s in item.sessions)
    return plan


def _from_draft(week: Week, s: builder.DraftSession) -> Session:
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
        raise TrainingError("Ce jour est hors du plan.")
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
    for key in ("content", "duration", "hard", "time"):
        if key in data:
            setattr(session, key, data[key])
    if "role" in data and data["role"] != session.role:
        if Role.RACE in (data["role"], session.role):
            raise TrainingError("Une course ne change pas de nature.")
        session.role = data["role"]
        session.sport = ROLE_SPORT[data["role"]]
    target = data.get("date") or origin
    if target != origin:
        session.week = _week_of(plan, target)
        session.date = target
    session.auto = False
    session.save()
    if target != origin:
        _keep_days_filled(plan, origin)
        _keep_days_filled(plan, target)
    return session


@transaction.atomic
def add_session(plan: Plan, data: dict) -> Session:
    week = _week_of(plan, data["date"])
    if data["role"] == Role.RACE:
        raise TrainingError("Une course se déclare dans l'assistant.")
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
    )
    _keep_days_filled(plan, session.date)
    return session


@transaction.atomic
def delete_session(session: Session) -> None:
    _editable(session)
    plan, day = session.week.plan, session.date
    session.delete()
    _keep_days_filled(plan, day)


def _keep_days_filled(plan: Plan, day: date) -> None:
    """Pose une récupération sur un jour vide, retire celle de l'app s'il ne l'est plus."""
    sessions = list(Session.objects.filter(week__plan=plan, date=day))
    automatic = [s for s in sessions if s.auto and s.result == Result.TODO]
    if not sessions:
        _from_draft(_week_of(plan, day), builder.recovery_session(day)).save()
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
    return check_plan([week_lines(w) for w in plan.weeks.all()])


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


def today_sessions(plan: Plan) -> tuple[list[Session], list[Session]]:
    """(séances du jour, séances en retard des sept derniers jours)."""
    ref_day = today()
    sessions = [s for w in plan.weeks.all() for s in w.sessions.all()]
    mine = [s for s in sessions if s.date == ref_day]
    since = ref_day - timedelta(days=LATE_DAYS)
    late = [s for s in sessions if is_late(s, ref_day) and s.date >= since]
    return mine, late


def save_template(template: Template | None, data: dict) -> Template:
    template = template or Template()
    if not data["title"].strip():
        raise TrainingError("Une séance a un titre.")
    if data["role"] in (Role.RACE, Role.RECOVERY):
        raise TrainingError("Ce type de séance ne se met pas dans la banque.")
    if data["role"] == Role.RUN_QUALITY and not data.get("duration"):
        raise TrainingError("Une séance de qualité a une durée, échauffement compris.")
    template.role = data["role"]
    template.phases = [p for p in Phase.values if p in data["phases"]]
    template.title = data["title"].strip()
    template.content = data["content"].strip()
    template.duration = data.get("duration") or None
    template.save()
    return template
