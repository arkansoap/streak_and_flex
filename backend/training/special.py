"""
Semaine à part : pas de vélo, pas de piscine, pas de chaussures, ou moins de temps cette semaine-là.

C'est la seule façon de changer la semaine en cours : seulement les jours qui restent, et seulement
parce que Thibault le demande. Ses séances validées ou retouchées ne bougent pas, sauf celles qu'il
choisit de retirer parce que leur sport manque. Annuler rend la semaine d'origine.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, time, timedelta

from django.db import transaction

from . import builder, services
from .checks import Line, WeekLines, check_plan
from .models import Plan, Result, Role, Session, SpecialWeek, Sport, Week
from .services import TrainingError

SPORTS = (Sport.RUN, Sport.BIKE, Sport.SWIM, Sport.STRENGTH)
NAMES = {Sport.RUN: "course à pied", Sport.BIKE: "vélo", Sport.SWIM: "natation"}
FIELDS = "date planned_date time sport role title content duration hard".split()
# L'identifiant est gardé : une séance rendue est la même qu'avant, pas une copie.
KEPT_FIELDS = [
    "id",
    *FIELDS,
    "template_key",
    "blocks",
    "race_kind",
    "auto",
    "touched",
    "result",
    "note",
]


@dataclass
class Version:
    phase: str
    light: bool
    focus: str
    rows: list
    kept: list


@dataclass
class Draft:
    current: Version
    proposed: Version
    conflicts: list[Session]
    warnings: list[str]
    signature: str
    removed: list[Session]
    fresh: list
    item: builder.DraftWeek


def _check(
    plan: Plan, monday: date, out: dict, minutes: list | None, refresh: bool = False
) -> None:
    if not plan.continuous:
        raise TrainingError("Passe d'abord ce plan en plan continu.")
    if monday.weekday() != 0:
        raise TrainingError("Une semaine commence un lundi.")
    first = builder.monday_of(services.today())
    if monday < max(first, plan.start_date):
        raise TrainingError("Cette semaine est passée, ou d'avant le plan.")
    if monday > first + timedelta(weeks=services.SEASON_WEEKS - 1):
        raise TrainingError("Cette semaine est trop loin : un an au plus.")
    if not refresh and not any(out.values()) and minutes is None:
        raise TrainingError("Dis ce qui manque cette semaine : un sport, ou du temps.")


def clean(plan: Plan, out: dict, minutes: list | None) -> tuple[dict, list | None]:
    """Choix rangés ; des temps égaux à ceux d'habitude ne sont pas un changement."""
    days = {str(sport): sorted(set(out.get(sport, []))) for sport in SPORTS}
    usual = [d["minutes"] for d in plan.brief["days"]]
    return {s: d for s, d in days.items() if d}, None if minutes in (None, usual) else minutes


def find(plan: Plan, monday: date) -> SpecialWeek | None:
    return plan.specials.filter(monday=monday).first()


def _impossible(session, out: dict, minutes: list | None) -> bool:
    """Son sport manque ce jour-là, un sport de son enchaînement aussi, ou le jour est fermé."""
    day = session.date.weekday()
    sports = {session.sport, *(b.get("sport") for b in session.blocks if b.get("sport"))}
    no_time = minutes is not None and minutes[day] < session.duration
    return no_time or any(day in out.get(sport, []) for sport in sports)


def _first_day(monday: date) -> int:
    return max(0, (services.today() - monday).days)


def draft(
    plan: Plan,
    monday: date,
    out: dict,
    minutes: list | None,
    drop: list[int],
    refresh: bool = False,
) -> Draft:
    """Ce que deviendrait la semaine, qui ne porte pas déjà d'exception. N'écrit rien."""
    _check(plan, monday, out, minutes, refresh)
    week = plan.weeks.filter(monday=monday).prefetch_related("sessions").first()
    if week is None:
        return _draft_projected(plan, monday, out, minutes)
    today = services.today()
    current = list(week.sessions.all())
    mine = [s for s in current if services.is_mine(s)]
    conflicts = [
        s
        for s in mine
        if s.date >= today
        and s.result == Result.TODO
        and s.role not in builder.NOT_TRAINING
        and _impossible(s, out, minutes)
    ]
    dropped = {s.pk for s in conflicts if s.pk in drop}
    stays = [
        s
        for s in current
        if s.date < today or s.role == Role.RACE or (services.is_mine(s) and s.pk not in dropped)
    ]
    kept = [s for s in stays if s.role not in builder.NOT_TRAINING]
    removed = [s for s in current if s not in stays and not (s.auto and s.result == Result.TODO)]
    item = _build(plan, monday, out, minutes, kept, _caps(current))
    fresh = [s for s in item.sessions if s.role not in builder.NOT_TRAINING and s.date >= today]
    rows = [*stays, *fresh]
    before = Version(week.phase, week.light, week.focus, current, kept)
    after = Version(item.phase, item.light, item.focus, rows, kept)
    return Draft(
        before,
        after,
        conflicts,
        _warnings(plan, week, item, rows, out),
        _signature(after, out, minutes, removed),
        removed,
        fresh,
        item,
    )


def _caps(rows) -> dict[str, int]:
    """Durée de la sortie longue et de la qualité prévues à pied."""
    roles = (Role.RUN_LONG, Role.RUN_QUALITY)
    return {
        r: max(s.duration for s in rows if s.role == r)
        for r in roles
        if any(s.role == r for s in rows)
    }


def _build(plan, monday, out, minutes, kept, caps) -> builder.DraftWeek:
    brief = services.plan_make_brief(plan, monday)
    rows = [
        builder.DraftSession(
            s.date, s.role, s.title, "", s.duration, s.hard, template_key=s.template_key
        )
        for s in kept
    ]
    brief.specials[monday] = builder.Special(
        {sport: frozenset(days) for sport, days in out.items()},
        tuple(minutes) if minutes is not None else None,
        rows,
        _first_day(monday),
        caps,
    )
    stored = plan.weeks.filter(monday__lt=monday).prefetch_related("sessions")
    past = [services.past_week(w, services.today()) for w in stored]
    try:
        return builder.extend(brief, past, monday, services.today(), follow=False)[0]
    except builder.BuilderError as exc:
        raise TrainingError(str(exc)) from exc


def _draft_projected(plan: Plan, monday: date, out: dict, minutes: list | None) -> Draft:
    """Une semaine pas encore détaillée : avant et après sont des projections."""
    stored = list(plan.weeks.prefetch_related("sessions"))
    past = [services.past_week(w, services.today()) for w in stored]
    first = max((w.monday for w in stored), default=plan.start_date - timedelta(weeks=1))
    first += timedelta(weeks=1)
    brief = services.plan_make_brief(plan, monday)
    brief.specials.pop(monday, None)
    special = builder.Special(
        {sport: frozenset(days) for sport, days in out.items()},
        tuple(minutes) if minutes is not None else None,
    )
    try:
        plain = builder.extend(brief, past, first, services.today())[-1]
        special.caps = _caps(plain.sessions)
        brief.specials[monday] = special
        item = builder.extend(brief, past, first, services.today())[-1]
    except builder.BuilderError as exc:
        raise TrainingError(str(exc)) from exc
    before = Version(plain.phase, plain.light, plain.focus, plain.sessions, [])
    after = Version(item.phase, item.light, item.focus, item.sessions, [])
    notes = _race_notes(plan, monday, out)
    return Draft(before, after, [], notes, _signature(after, out, minutes, []), [], [], item)


def _signature(after: Version, out: dict, minutes: list | None, removed: list) -> str:
    rows = sorted(
        (s.date, s.role, s.title, s.duration, s.hard) for s in after.rows if s.role != Role.RECOVERY
    )
    return services.digest([rows, out, minutes, sorted(s.pk for s in removed)])


def _race_notes(plan: Plan, monday: date, out: dict) -> list[str]:
    notes = []
    for event in services.plan_events(plan.start_date):
        day = (event.date - monday).days
        sports = [Sport.SWIM, Sport.BIKE, Sport.RUN] if event.tri else [Sport.RUN]
        missing = [NAMES[s] for s in sports if day in out.get(s, [])]
        if 0 <= day < 7 and missing:
            notes.append(f"{event.label} reste au plan, sans {' ni '.join(missing)} ce jour-là.")
    return notes


def _warnings(plan: Plan, week: Week, item, rows: list, out: dict) -> list[str]:
    notes = _race_notes(plan, week.monday, out)
    taken = {s.date for s in rows}
    lines = [Line(s.date, s.sport, s.role, s.duration, s.hard, s.race_kind) for s in rows]
    for offset in range(7):
        day = week.monday + timedelta(days=offset)
        if day not in taken:
            lines.append(Line(day, Sport.RECOVERY, Role.RECOVERY, 20, False))
    checks = check_plan(
        [WeekLines(week.number, week.monday, item.phase, item.light, lines)],
        services.plan_marks(plan),
        services.plan_runs(plan),
        apart={week.monday: set()},
    )
    broken = [c.text for c in checks if not c.ok and not c.goal and c.code != "rest"]
    return notes + [
        f"Avec tes séances gardées, une règle ne tient pas : {t.lower()}." for t in broken
    ]


# --- Écriture -------------------------------------------------------------------------


@transaction.atomic
def preview(plan: Plan, monday: date, out: dict, minutes: list | None, drop: list[int]) -> Draft:
    """
    Comme `draft`, à partir de la semaine d'origine si elle est déjà à part. La transaction est
    annulée : rien ne reste écrit.
    """
    out, minutes = clean(plan, out, minutes)
    existing = find(plan, monday)
    if existing:
        _give_back(plan, existing)
    result = draft(plan, monday, out, minutes, drop)
    # Lus avant l'annulation : les objets servent encore à l'affichage.
    transaction.set_rollback(True)
    return result


@transaction.atomic
def apply(
    plan: Plan, monday: date, out: dict, minutes: list | None, drop: list[int], signature: str
) -> SpecialWeek:
    """Met la semaine à part, telle que l'aperçu l'a montrée : sinon rien n'est écrit."""
    Plan.objects.select_for_update().get(pk=plan.pk)
    out, minutes = clean(plan, out, minutes)
    existing = find(plan, monday)
    if existing:
        _give_back(plan, existing)
    result = draft(plan, monday, out, minutes, drop)
    if result.signature != signature:
        raise TrainingError("La semaine a changé entre-temps : regarde l'aperçu à nouveau.")
    row = SpecialWeek(plan=plan, monday=monday, out=out, minutes=minutes)
    _write(plan, row, result)
    return row


def settle(plan: Plan, row: SpecialWeek) -> None:
    """La semaine annoncée à part vient d'être détaillée : elle prend sa forme à part."""
    _write(plan, row, draft(plan, row.monday, row.out, row.minutes, []))


def _write(plan: Plan, row: SpecialWeek, result: Draft) -> None:
    week = plan.weeks.filter(monday=row.monday).first()
    if week:
        row.removed = [_freeze(s) for s in result.removed]
        row.before = {
            "phase": week.phase,
            "light": week.light,
            "focus": week.focus,
            "state": week.state,
            "inputs": week.inputs,
            "declined": week.declined,
        }
        Session.objects.filter(pk__in=[s.pk for s in result.removed]).delete()
        made = Session.objects.bulk_create(services.from_draft(week, s) for s in result.fresh)
        row.created = [s.pk for s in made]
        item = result.item
        week.phase, week.light, week.focus = item.phase, item.light, item.focus
        week.state = item.state
        week.save()
        _fill_days(plan, row.monday)
    row.save()


@transaction.atomic
def cancel(plan: Plan, monday: date) -> None:
    """Rend la semaine d'origine, pour les jours qui restent."""
    Plan.objects.select_for_update().get(pk=plan.pk)
    row = find(plan, monday)
    if row is None:
        raise TrainingError("Cette semaine n'est pas à part.")
    _give_back(plan, row)


def _give_back(plan: Plan, row: SpecialWeek) -> None:
    """
    Enlève ce que la semaine à part a posé et remet ce qu'elle avait enlevé. Ce qui a été validé ou
    retouché entre-temps reste, et garde sa place ; le passé ne revient pas.
    """
    week = plan.weeks.filter(monday=row.monday).first()
    row.delete()
    if week is None or not row.before:
        return
    today = services.today()
    made = list(Session.objects.filter(pk__in=row.created, date__gte=today))
    Session.objects.filter(pk__in=[s.pk for s in made if not services.is_mine(s)]).delete()
    taken = {(s.date, s.sport) for s in week.sessions.exclude(role__in=builder.NOT_TRAINING)}
    for data in row.removed:
        session = _thaw(week, data)
        if session.date >= today and (session.date, session.sport) not in taken:
            session.save()
    for name, value in row.before.items():
        setattr(week, name, value)
    week.save()
    _fill_days(plan, row.monday)


# --- Recalculer la fin de la semaine en cours ----------------------------------------------


def _refresh_draft(plan: Plan) -> Draft:
    monday = builder.monday_of(services.today())
    if not plan.weeks.filter(monday=monday).exists():
        raise TrainingError("Pas de semaine détaillée en cours.")
    if find(plan, monday):
        raise TrainingError(
            "Cette semaine est à part : refais-la depuis « Semaine à part », ou rends la semaine "
            "d'origine d'abord."
        )
    result = draft(plan, monday, {}, None, [], refresh=True)
    # La semaine ne devient pas « à part » : son en-tête reste celui d'origine.
    result.proposed.focus = result.current.focus
    result.proposed.phase, result.proposed.light = result.current.phase, result.current.light
    return result


def unchanged(result: Draft) -> bool:
    """Les jours qui restent seraient les mêmes : rien à proposer."""

    def rows(sessions):
        return sorted(
            (s.date, s.role, s.title, s.duration, s.hard)
            for s in sessions
            if s.role not in builder.NOT_TRAINING
        )

    today = services.today()
    before = [s for s in result.removed if s.date >= today]
    return rows(before) == rows(result.fresh)


def refresh_preview(plan: Plan) -> Draft:
    """
    La fin de la semaine en cours refaite avec les réglages du moment : un créneau fixe ajouté,
    du temps en plus ou en moins. Comme une semaine à part sans rien qui manque : le passé et les
    séances à soi restent, la sortie longue et la qualité prévues ne grandissent pas. N'écrit rien.
    """
    return _refresh_draft(plan)


@transaction.atomic
def refresh_apply(plan: Plan, signature: str) -> None:
    """Écrit la fin de semaine que l'aperçu a montrée. La semaine ne devient pas « à part »."""
    Plan.objects.select_for_update().get(pk=plan.pk)
    result = _refresh_draft(plan)
    if result.signature != signature:
        raise TrainingError("La semaine a changé entre-temps : regarde l'aperçu à nouveau.")
    Session.objects.filter(pk__in=[s.pk for s in result.removed]).delete()
    week = plan.weeks.get(monday=builder.monday_of(services.today()))
    Session.objects.bulk_create(services.from_draft(week, s) for s in result.fresh)
    _fill_days(plan, week.monday)


def _fill_days(plan: Plan, monday: date) -> None:
    for offset in range(7):
        day = monday + timedelta(days=offset)
        if day >= services.today():
            services.keep_days_filled(plan, day)


def _freeze(session: Session) -> dict:
    data = {name: getattr(session, name) for name in KEPT_FIELDS}
    for name in ("date", "planned_date", "time"):
        data[name] = data[name].isoformat() if data[name] else None
    return data


def _thaw(week: Week, data: dict) -> Session:
    values = dict(data)
    for name in ("date", "planned_date"):
        values[name] = date.fromisoformat(values[name])
    values["time"] = time.fromisoformat(values["time"]) if values["time"] else None
    return Session(week=week, **values)
