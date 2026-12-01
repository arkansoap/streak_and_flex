"""
Propositions : les semaines détaillées que le plan construirait autrement aujourd'hui.

L'app n'écrit jamais sur une semaine existante sans accord. Quand un dossard, un réglage ou ce qui a
été fait change la suite, elle propose, et Thibault choisit semaine par semaine. Jamais concernés :
le passé, la semaine en cours, et les séances validées ou retouchées, que la nouvelle version garde.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from datetime import date, timedelta

from django.db import transaction

from . import builder, services
from .builder import DraftSession, DraftWeek
from .checks import Line, WeekLines, check_plan
from .models import Plan, Role, Session, Week
from .services import TrainingError

# Sans changement de réglage ni de dossard, un petit écart n'est pas proposé : il naît de ce qui a
# été fait (quelques minutes de moins) et n'aiderait personne.
SMALL_MINUTES, SMALL_SHARE = 25, 0.1


@dataclass
class Proposal:
    week: Week
    drafted: DraftWeek
    current: list[Session]
    kept: list[Session]
    fresh: list[DraftSession]
    reasons: list[str]
    signature: str


def _first_monday(plan: Plan) -> date:
    """La première semaine qu'on peut proposer : celle d'après la semaine en cours."""
    return max(plan.start_date, builder.monday_of(services.today()) + timedelta(weeks=1))


def _merge(drafted: DraftWeek, kept: list[Session]) -> list[DraftSession]:
    """
    La nouvelle version autour des séances gardées : chacune prend la place de son équivalente, le
    même jour et le même sport d'abord, puis le même type, puis le même sport.
    """
    fresh = [s for s in drafted.sessions if s.role != Role.RECOVERY]
    for mine in kept:
        others = [s for s in fresh if s.role != Role.RACE and s.sport == mine.sport]
        gap = {id(s): abs((s.date - mine.date).days) for s in others}
        ordered = sorted(
            others, key=lambda s: (s.date != mine.date, s.role != mine.role, gap[id(s)])
        )
        if ordered:
            fresh.remove(ordered[0])
    return fresh


def _row(s) -> tuple:
    return (s.date, s.role, s.title, s.duration, s.hard)


def _rows(sessions) -> list[tuple]:
    return sorted(_row(s) for s in sessions if s.role != Role.RECOVERY)


def _matters(proposal: Proposal) -> bool:
    """Un écart qui change vraiment la semaine : phase, courses, sports, ou charge."""
    week, drafted = proposal.week, proposal.drafted
    if (week.phase, week.light) != (drafted.phase, drafted.light):
        return True
    before = [s for s in proposal.current if s.role not in builder.NOT_TRAINING]
    after = [*proposal.kept, *proposal.fresh]
    after = [s for s in after if s.role not in builder.NOT_TRAINING]
    races = [
        sorted(s.date for s in rows if s.role == Role.RACE)
        for rows in (proposal.current, [*proposal.kept, *proposal.fresh])
    ]
    if races[0] != races[1]:
        return True
    sports = [Counter(s.sport for s in rows) for rows in (before, after)]
    minutes = [sum(s.duration for s in rows) for rows in (before, after)]
    gap = abs(minutes[0] - minutes[1])
    small = gap <= max(SMALL_MINUTES, minutes[0] * SMALL_SHARE)
    moved = sum((sports[0] - sports[1]).values()) + sum((sports[1] - sports[0]).values())
    return not small or moved > 1


def _reasons(week: Week, inputs: dict, judged: bool) -> list[str]:
    if not week.inputs and not week.state:
        return ["les nouvelles règles du plan"]
    notes = []
    if week.inputs and week.inputs["races"] != inputs["races"]:
        notes.append("tes dossards")
    if week.inputs and week.inputs["settings"] != inputs["settings"]:
        notes.append("tes réglages")
    if not notes:
        notes.append("ce que tu as fait" if judged else "les semaines d'avant")
    return notes


def proposals(plan: Plan) -> list[Proposal]:
    """Toutes les semaines détaillées qui changeraient, dans l'ordre. N'écrit rien."""
    if not plan.continuous or plan.archived_at:
        return []
    stored = list(plan.weeks.prefetch_related("sessions"))
    first = _first_monday(plan)
    coming = {w.monday: w for w in stored if w.monday >= first}
    if not coming:
        return []
    brief = services.plan_make_brief(plan, max(coming))
    ref_day = services.today()
    past = [services.past_week(w, ref_day) for w in stored if w.monday < first]
    inputs = services.inputs_of(plan)
    judged = any(w.judged for w in past[-4:])
    found: list[Proposal] = []
    while first <= max(coming):
        try:
            drafted = builder.extend(brief, past, first, ref_day)
        except builder.BuilderError as exc:
            raise TrainingError(str(exc)) from exc
        first = max(coming) + timedelta(weeks=1)
        for item in drafted:
            week = coming.get(item.monday)
            if week is None:
                continue
            proposal = _compare(week, item, inputs, judged)
            same = _rows(proposal.current) == _rows([*proposal.kept, *proposal.fresh])
            apart = week.monday in brief.specials
            if apart:
                # Une semaine à part vient d'une demande explicite : rien à proposer par-dessus.
                past.append(services.past_week(week, ref_day))
                first = item.monday + timedelta(weeks=1)
                break
            if not same and proposal.signature != week.declined and _is_worth(proposal, inputs):
                found.append(proposal)
                past.append(_as_past(proposal))
                continue
            past.append(services.past_week(week, ref_day))
            if not same:
                # Elle reste telle quelle : la suite se calcule d'après elle, sinon les semaines
                # suivantes supposeraient une charge qui ne sera pas faite.
                first = item.monday + timedelta(weeks=1)
                break
    return found


def _as_past(proposal: Proposal) -> builder.PastWeek:
    """La nouvelle version, comme si elle était prise."""
    item, rows = proposal.drafted, [*proposal.kept, *proposal.fresh]
    load = sum(s.duration for s in rows if s.role not in builder.NOT_LOAD)
    return builder.PastWeek(
        item.number, item.monday, item.phase, item.light, rows, load, load, False, item.state
    )


def _compare(week: Week, item: DraftWeek, inputs: dict, judged: bool) -> Proposal:
    current = list(week.sessions.all())
    kept = [s for s in current if services.is_mine(s)]
    fresh = _merge(item, kept)
    signature = services.digest([_rows([*kept, *fresh]), item.phase, item.light, item.focus])
    return Proposal(week, item, current, kept, fresh, _reasons(week, inputs, judged), signature)


def _is_worth(proposal: Proposal, inputs: dict) -> bool:
    """Vaut-elle d'être montrée ? Oui si ce qui l'a faite a changé, ou si l'écart compte."""
    return _is_renewed(proposal.week, inputs) or _matters(proposal)


def _is_renewed(week: Week, inputs: dict) -> bool:
    """Réglages ou dossards ont changé. Une semaine d'ancien plan n'a ni état ni empreinte."""
    if not week.inputs:
        return not week.state
    return week.inputs != inputs


def lines_after(proposal: Proposal) -> WeekLines:
    item = proposal.drafted
    rows = [*proposal.kept, *proposal.fresh]
    taken = {s.date for s in rows}
    lines = [Line(s.date, s.sport, s.role, s.duration, s.hard, s.race_kind) for s in rows]
    for offset in range(7):
        if item.day(offset) not in taken:
            rest = builder.recovery_session(item.day(offset))
            lines.append(Line(rest.date, rest.sport, rest.role, rest.duration, False))
    return WeekLines(item.number, item.monday, item.phase, item.light, lines)


def broken_rules(plan: Plan, proposal: Proposal) -> list[str]:
    """
    Les règles que la nouvelle version ne tiendrait pas, à cause des séances gardées : signalées,
    jamais bloquantes. Le contrôle porte sur la semaine seule.
    """
    if not proposal.kept:
        return []
    checks = check_plan(
        [lines_after(proposal)], services.plan_marks(plan), services.plan_runs(plan)
    )
    return [c.text for c in checks if not c.ok and not c.goal and c.code != "ramp"]


@transaction.atomic
def decide(plan: Plan, choices: list[dict]) -> int:
    """
    Applique ou écarte des propositions. Chaque choix porte l'empreinte de ce qui a été vu : si la
    proposition a changé entre-temps, rien n'est écrit.
    """
    Plan.objects.select_for_update().get(pk=plan.pk)
    waiting = {p.week.monday: p for p in proposals(plan)}
    for choice in choices:
        proposal = waiting.get(choice["monday"])
        if proposal is None or proposal.signature != choice["signature"]:
            raise TrainingError("Cette proposition a changé : recharge la page pour la revoir.")
        if choice["accept"]:
            _apply(plan, proposal)
        else:
            proposal.week.declined = proposal.signature
            proposal.week.save(update_fields=["declined"])
    return len(choices)


def _apply(plan: Plan, proposal: Proposal) -> None:
    week, item = proposal.week, proposal.drafted
    kept = {s.pk for s in proposal.kept}
    week.sessions.exclude(pk__in=kept).delete()
    Session.objects.bulk_create(services.from_draft(week, s) for s in proposal.fresh)
    week.phase, week.light, week.focus = item.phase, item.light, item.focus
    week.state, week.inputs, week.declined = item.state, services.inputs_of(plan), ""
    week.save()
    for offset in range(7):
        services.keep_days_filled(plan, item.day(offset))
