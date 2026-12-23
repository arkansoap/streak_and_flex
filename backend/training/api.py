"""
Routes /api/training. Les règles sont dans `services`, la construction dans `builder`, les
contraintes dans `checks` ; ici on charge, on délègue, on sérialise.
"""

from datetime import date, time, timedelta

from django.http import HttpRequest
from django.shortcuts import get_object_or_404
from ninja import Query, Router, Status

from streaks.schemas import Detail

from . import bank, exercises, proposals, races, services
from . import special as special_weeks
from .blocks import Entry
from .builder import NOT_TRAINING
from .checks import (
    Mark,
    check_plan,
    missing,
    sport_counts,
    suspended,
    targets,
    training_minutes,
)
from .models import Plan, Race, Result, Role, Session, Week
from .schemas import (
    BenchmarksIn,
    BriefIn,
    BriefOut,
    ConvertIn,
    CurrentOut,
    DecisionsIn,
    GarminExercisesOut,
    ImportDraftOut,
    ImportIn,
    LibraryOut,
    PlanDetailOut,
    PlanOut,
    PlanPatch,
    PreviewOut,
    ProposalsOut,
    RaceIn,
    RaceOut,
    RacePreviewOut,
    RacesOut,
    RefreshIn,
    RefreshOut,
    ResultIn,
    SeasonOut,
    SessionIn,
    SessionOut,
    SessionPatch,
    SessionPreviewIn,
    SessionPreviewOut,
    SettingsIn,
    SettingsOut,
    SpecialApplyIn,
    SpecialIn,
    SpecialOut,
    SpecialPreviewOut,
    SwapIn,
    SwapOptionOut,
    TemplateFlags,
    TemplateIn,
    TemplateOut,
    TemplatesIn,
    TodayOut,
    WatchOut,
)

router = Router()


def session_out(session: Session, ref_day: date) -> dict:
    fields = (
        "id date planned_date time sport role title content duration hard race_kind result note"
    )
    row = {name: getattr(session, name) for name in fields.split()}
    return row | {"late": services.is_late(session, ref_day), "blocks": session.blocks}


def week_out(week: Week, ref_day: date, marks: list[Mark], apart: dict) -> dict:
    lines, plan = services.week_lines(week), week.plan
    runs = services.plan_runs(plan)
    absent = apart.get(week.monday)
    sessions = list(week.sessions.all())
    return {
        "number": week.number,
        "monday": week.monday,
        "phase": week.phase,
        "light": week.light,
        "exempt": suspended(lines, marks),
        "focus": week.focus,
        "minutes": training_minutes(lines),
        "counts": sport_counts(lines.lines),
        "special": week.monday in apart,
        "targets": targets(lines, runs, absent),
        "missing": missing(lines, marks, runs, absent),
        "completion": services.completion(sessions, ref_day),
        "sessions": [session_out(s, ref_day) for s in sessions],
    }


def plan_out(plan: Plan, ref_day: date) -> dict:
    weeks = list(plan.weeks.all())
    sessions = [s for w in weeks for s in w.sessions.all()]
    last = weeks[-1].monday if weeks else plan.start_date
    kind, race_date = services.plan_race(plan)
    return {
        "id": plan.id,
        "title": plan.title,
        "goal": plan.goal,
        "race_kind": kind,
        "race_date": race_date,
        "continuous": plan.continuous,
        "start_date": plan.start_date,
        "end_date": last + timedelta(days=6),
        "days_to_race": (race_date - ref_day).days if race_date else None,
        "archived": plan.archived_at is not None,
        "deletable": all(s.result == Result.TODO for s in sessions),
        "streak": plan.streak,
        "contract": plan.contract,
        "completion": services.completion(sessions, ref_day),
    }


def plan_detail(plan: Plan) -> dict:
    ref_day, marks = services.today(), services.plan_marks(plan)
    apart = services.plan_apart(plan)
    return plan_out(plan, ref_day) | {
        "weeks": [week_out(w, ref_day, marks, apart) for w in plan.weeks.all()],
        "checks": services.plan_checks(plan),
    }


def _plans():
    return Plan.objects.select_related("streak", "contract").prefetch_related("weeks__sessions")


def _get_plan(plan_id: int) -> Plan:
    return get_object_or_404(_plans(), pk=plan_id)


def _get_session(session_id: int) -> Session:
    return get_object_or_404(Session.objects.select_related("week__plan__streak"), pk=session_id)


def _brief_data(payload: BriefIn) -> dict:
    return payload.dict() | {"raw": payload.model_dump(mode="json")}


@router.get("/defaults", response=BriefOut, summary="Réponses proposées par l'assistant")
def defaults(request: HttpRequest):
    return services.default_brief()


@router.post(
    "/preview", response={200: PreviewOut, 400: Detail}, summary="Plan construit, non enregistré"
)
def preview(request: HttpRequest, payload: BriefIn):
    data = _brief_data(payload)
    brief, weeks = services.draft(data)
    return {
        "weeks": weeks,
        "checks": check_plan(services.draft_lines(weeks), services.brief_marks(brief), brief.runs),
        "advice": services.advice(brief, weeks),
        "marks": [e for e in brief.events if e.date < weeks[-1].monday + timedelta(days=7)],
    }


@router.get("/current", response=CurrentOut, summary="Plan en cours, avec semaines et séances")
def current(request: HttpRequest):
    plan = services.current_plan()
    return {"plan": plan_detail(plan) if plan else None}


@router.get("/today", response=TodayOut, summary="Séances du jour et séances en retard")
def today(request: HttpRequest):
    plan = services.current_plan()
    if plan is None:
        return {"plan": None, "week": None, "sessions": [], "late": []}
    ref_day = services.today()
    mine, late = services.today_sessions(plan)
    number = next((s.week.number for s in mine), None)
    return {
        "plan": plan_out(plan, ref_day),
        "week": number,
        "sessions": [session_out(s, ref_day) for s in mine],
        "late": [session_out(s, ref_day) for s in late],
    }


@router.get("/season", response=SeasonOut, summary="Les douze mois à venir, semaine par semaine")
def season(request: HttpRequest):
    plan = services.current_plan()
    return {"weeks": services.season_weeks(plan) if plan else []}


def _version_out(phase, light: bool, focus: str, rows: list, kept: list) -> dict:
    mine = {id(s) for s in kept}
    sessions = sorted(rows, key=lambda s: (s.date, s.time or time.max))
    return {
        "phase": phase,
        "light": light,
        "focus": focus,
        "minutes": sum(s.duration for s in rows if s.role not in NOT_TRAINING),
        "sessions": [
            {
                "kept": id(s) in mine,
                **{
                    name: getattr(s, name)
                    for name in "date time sport role title content duration hard".split()
                },
            }
            for s in sessions
            if s.role != Role.RECOVERY
        ],
    }


def proposals_out(plan: Plan) -> list[dict]:
    rows = []
    for p in proposals.proposals(plan):
        week, item = p.week, p.drafted
        rows.append(
            {
                "number": week.number,
                "monday": week.monday,
                "signature": p.signature,
                "reasons": p.reasons,
                "warnings": proposals.broken_rules(plan, p),
                "current": _version_out(week.phase, week.light, week.focus, p.current, p.kept),
                "proposed": _version_out(
                    item.phase, item.light, item.focus, [*p.kept, *p.fresh], p.kept
                ),
            }
        )
    return rows


@router.get(
    "/proposals",
    response=ProposalsOut,
    summary="Semaines détaillées à mettre à jour ; n'écrit rien",
)
def list_proposals(request: HttpRequest):
    plan = services.current_plan()
    return {"proposals": proposals_out(plan) if plan else []}


@router.post(
    "/proposals",
    response={200: ProposalsOut, 400: Detail},
    summary="Prend ou écarte des propositions ; rend celles qui restent",
)
def decide_proposals(request: HttpRequest, payload: DecisionsIn):
    plan = services.current_plan()
    if plan is None:
        raise services.TrainingError("Aucun plan en cours.")
    proposals.decide(plan, [choice.dict() for choice in payload.choices])
    return {"proposals": proposals_out(plan)}


def _running_plan() -> Plan:
    plan = services.current_plan()
    if plan is None or not plan.continuous:
        raise services.TrainingError("Il faut un plan continu en cours.")
    return plan


def special_out(plan: Plan, monday: date) -> dict:
    row = special_weeks.find(plan, monday)
    usual = [d["minutes"] for d in plan.brief["days"]]
    week = plan.weeks.filter(monday=monday).first()
    return {
        "monday": monday,
        "number": week.number if week else None,
        "active": row is not None,
        "out": row.out if row else {},
        "minutes": row.minutes if row and row.minutes else usual,
        "usual": usual,
        "rest_day": plan.brief["rest_day"],
    }


@router.get(
    "/special/{monday}",
    response={200: SpecialOut, 400: Detail},
    summary="Les choix d'une semaine à part",
)
def get_special(request: HttpRequest, monday: date):
    return special_out(_running_plan(), monday)


@router.post(
    "/special/{monday}/preview",
    response={200: SpecialPreviewOut, 400: Detail},
    summary="Ce que deviendrait la semaine ; n'écrit rien",
)
def preview_special(request: HttpRequest, monday: date, payload: SpecialIn):
    d = special_weeks.preview(_running_plan(), monday, payload.out, payload.minutes, payload.drop)
    ref_day = services.today()
    return {
        "signature": d.signature,
        "conflicts": [session_out(s, ref_day) for s in d.conflicts],
        "warnings": d.warnings,
        **{
            name: _version_out(v.phase, v.light, v.focus, v.rows, v.kept)
            for name, v in (("current", d.current), ("proposed", d.proposed))
        },
    }


@router.put(
    "/special/{monday}",
    response={200: SpecialOut, 400: Detail},
    summary="Met la semaine à part, telle que l'aperçu l'a montrée",
)
def put_special(request: HttpRequest, monday: date, payload: SpecialApplyIn):
    plan = _running_plan()
    special_weeks.apply(plan, monday, payload.out, payload.minutes, payload.drop, payload.signature)
    return special_out(plan, monday)


@router.get(
    "/week/refresh",
    response={200: RefreshOut, 400: Detail},
    summary="La fin de la semaine en cours refaite avec les réglages du moment ; n'écrit rien",
)
def preview_refresh(request: HttpRequest):
    d = special_weeks.refresh_preview(_running_plan())
    ref_day = services.today()
    return {
        "signature": d.signature,
        "unchanged": special_weeks.unchanged(d),
        "conflicts": [session_out(s, ref_day) for s in d.conflicts],
        "warnings": d.warnings,
        **{
            name: _version_out(v.phase, v.light, v.focus, v.rows, v.kept)
            for name, v in (("current", d.current), ("proposed", d.proposed))
        },
    }


@router.post(
    "/week/refresh",
    response={204: None, 400: Detail},
    summary="Écrit la fin de semaine que l'aperçu a montrée",
)
def apply_refresh(request: HttpRequest, payload: RefreshIn):
    special_weeks.refresh_apply(_running_plan(), payload.signature)
    return Status(204, None)


@router.delete(
    "/special/{monday}",
    response={204: None, 400: Detail},
    summary="Rend la semaine d'origine, pour les jours qui restent",
)
def delete_special(request: HttpRequest, monday: date):
    special_weeks.cancel(_running_plan(), monday)
    return Status(204, None)


@router.get("/plans", response=list[PlanOut], summary="Plans en cours ou archivés")
def list_plans(request: HttpRequest, archived: bool = Query(False)):
    ref_day = services.today()
    return [plan_out(p, ref_day) for p in _plans().filter(archived_at__isnull=not archived)]


@router.post(
    "/plans", response={201: PlanDetailOut, 400: Detail}, summary="Construit et enregistre un plan"
)
def create_plan(request: HttpRequest, payload: BriefIn):
    plan = services.create_plan(_brief_data(payload))
    return Status(201, plan_detail(_get_plan(plan.id)))


@router.get("/plans/{plan_id}", response={200: PlanDetailOut, 404: Detail}, summary="Un plan")
def get_plan(request: HttpRequest, plan_id: int):
    return plan_detail(_get_plan(plan_id))


@router.patch(
    "/plans/{plan_id}",
    response={200: PlanDetailOut, 400: Detail, 404: Detail},
    summary="Titre, objectif, streak, contrat, archivage",
)
def update_plan(request: HttpRequest, plan_id: int, payload: PlanPatch):
    services.update_plan(_get_plan(plan_id), payload.dict(exclude_unset=True))
    return plan_detail(_get_plan(plan_id))


@router.get(
    "/plans/{plan_id}/settings",
    response={200: SettingsOut, 400: Detail, 404: Detail},
    summary="Réglages d'un plan continu",
)
def get_settings(request: HttpRequest, plan_id: int):
    plan = _get_plan(plan_id)
    if not plan.continuous:
        raise services.TrainingError("Passe d'abord ce plan en plan continu.")
    return services.settings_out(plan)


@router.put(
    "/plans/{plan_id}/settings",
    response={200: SettingsOut, 400: Detail, 404: Detail},
    summary="Change les réglages ; les semaines déjà détaillées ne changent pas",
)
def put_settings(request: HttpRequest, plan_id: int, payload: SettingsIn):
    plan = _get_plan(plan_id)
    services.save_settings(plan, payload.dict(), payload.model_dump(mode="json"))
    return services.settings_out(plan)


@router.post(
    "/plans/{plan_id}/convert",
    response={200: PlanDetailOut, 400: Detail, 404: Detail},
    summary="Passe un ancien plan en plan continu",
)
def convert_plan(request: HttpRequest, plan_id: int, payload: ConvertIn):
    services.convert(_get_plan(plan_id), payload.restart)
    return plan_detail(_get_plan(plan_id))


@router.delete(
    "/plans/{plan_id}",
    response={204: None, 400: Detail, 404: Detail},
    summary="Supprime un plan où rien n'a été validé",
)
def delete_plan(request: HttpRequest, plan_id: int):
    services.delete_plan(_get_plan(plan_id))
    return Status(204, None)


@router.post(
    "/plans/{plan_id}/sessions",
    response={201: SessionOut, 400: Detail, 404: Detail},
    summary="Ajoute une séance",
)
def add_session(request: HttpRequest, plan_id: int, payload: SessionIn):
    session = services.add_session(_get_plan(plan_id), payload.dict())
    return Status(201, session_out(session, services.today()))


@router.patch(
    "/sessions/{session_id}",
    response={200: SessionOut, 400: Detail, 404: Detail},
    summary="Déplace ou modifie une séance à faire",
)
def update_session(request: HttpRequest, session_id: int, payload: SessionPatch):
    session = services.update_session(_get_session(session_id), payload.dict(exclude_unset=True))
    return session_out(session, services.today())


@router.post(
    "/sessions/{session_id}/result",
    response={200: SessionOut, 400: Detail, 404: Detail},
    summary="Valide, saute ou remet à faire une séance",
)
def set_result(request: HttpRequest, session_id: int, payload: ResultIn):
    session = services.set_result(_get_session(session_id), payload.result, payload.note)
    return session_out(session, services.today())


@router.delete(
    "/sessions/{session_id}",
    response={204: None, 400: Detail, 404: Detail},
    summary="Retire une séance à faire",
)
def delete_session(request: HttpRequest, session_id: int):
    services.delete_session(_get_session(session_id))
    return Status(204, None)


@router.get(
    "/sessions/{session_id}/options",
    response={200: list[SwapOptionOut], 400: Detail, 404: Detail},
    summary="Séances de la banque qui peuvent la remplacer",
)
def session_options(request: HttpRequest, session_id: int):
    session = _get_session(session_id)
    refs = services.plan_references(session.week.plan)
    return [
        {"fits": fits, "template": bank.describe(entry, refs)}
        for entry, fits in services.swap_options(session)
    ]


@router.post(
    "/sessions/{session_id}/swap",
    response={200: SessionOut, 400: Detail, 404: Detail},
    summary="Remplace la séance par une de la banque, ou par une autre proposition",
)
def swap_session(request: HttpRequest, session_id: int, payload: SwapIn):
    session = services.swap_session(_get_session(session_id), payload.key)
    return session_out(session, services.today())


@router.get(
    "/sessions/{session_id}/template",
    response={200: TemplateIn, 400: Detail, 404: Detail},
    summary="La séance, prête à entrer dans la banque",
)
def session_template(request: HttpRequest, session_id: int):
    return services.as_template(_get_session(session_id))


@router.get(
    "/sessions/{session_id}/watch",
    response={200: WatchOut, 404: Detail},
    summary="La séance telle que la montre la verra",
)
def session_watch(request: HttpRequest, session_id: int):
    return services.session_watch(_get_session(session_id))


@router.post(
    "/sessions/{session_id}/preview",
    response={200: SessionPreviewOut, 400: Detail, 404: Detail},
    summary="Durée, texte et montre d'étapes en cours d'écriture, avec les repères du plan",
)
def preview_session(request: HttpRequest, session_id: int, payload: SessionPreviewIn):
    session = _get_session(session_id)
    return services.preview_session(session, payload.role, payload.dict()["blocks"])


@router.get(
    "/garmin-exercises",
    response=GarminExercisesOut,
    summary="Catalogue d'exercices de renfo de Garmin, en français",
)
def garmin_exercises(request: HttpRequest):
    return exercises.catalog()


def template_out(entry: Entry) -> dict:
    return bank.describe(entry, bank.references())


@router.get("/templates", response=LibraryOut, summary="Banque de séances")
def list_templates(request: HttpRequest):
    entries, refs = bank.entries(), bank.references()
    return {
        "templates": [bank.describe(e, refs) for e in entries],
        "gaps": bank.gaps(entries),
        "zones": bank.zones_out(),
        "gear": bank.GEAR,
        "benchmarks": bank.benchmarks_out(),
    }


@router.put(
    "/benchmarks",
    response={200: BenchmarksIn, 400: Detail},
    summary="Repères d'allure : 10 km, 400 m nage libre, FTP",
)
def save_benchmarks(request: HttpRequest, payload: BenchmarksIn):
    bank.save_benchmarks(payload.dict())
    return bank.benchmarks_out()


@router.post(
    "/templates", response={201: TemplateOut, 400: Detail}, summary="Ajoute une séance à la banque"
)
def create_template(request: HttpRequest, payload: TemplateIn):
    return Status(201, template_out(bank.create(payload.dict())))


@router.post(
    "/templates/preview",
    response={200: TemplateOut, 400: Detail},
    summary="Durée, difficulté et texte d'une séance en cours d'écriture ; n'écrit rien",
)
def preview_template(request: HttpRequest, payload: TemplateIn):
    return template_out(bank.build_entry(payload.dict()))


@router.post(
    "/templates/import/preview",
    response={200: list[ImportDraftOut], 400: Detail},
    summary="Ce que l'app comprend d'un texte collé ; n'écrit rien",
)
def preview_import(request: HttpRequest, payload: ImportIn):
    return bank.read_text(payload.text, payload.sport, payload.per_line, bank.references())


@router.post(
    "/templates/import",
    response={201: list[TemplateOut], 400: Detail},
    summary="Ajoute plusieurs séances, toutes ou aucune",
)
def import_templates(request: HttpRequest, payload: TemplatesIn):
    created = bank.create_many([t.dict() for t in payload.templates])
    return Status(201, [template_out(e) for e in created])


@router.put(
    "/templates/{key}",
    response={200: TemplateOut, 400: Detail, 404: Detail},
    summary="Modifie une séance de la banque, d'origine comprise",
)
def update_template(request: HttpRequest, key: str, payload: TemplateIn):
    return template_out(bank.update(key, payload.dict()))


@router.patch(
    "/templates/{key}",
    response={200: TemplateOut, 404: Detail},
    summary="Usage et favori, sans toucher au contenu",
)
def flag_template(request: HttpRequest, key: str, payload: TemplateFlags):
    return template_out(bank.set_flags(key, payload.usage, payload.favorite))


@router.delete(
    "/templates/{key}",
    response={204: None, 404: Detail},
    summary="Supprime une séance à soi, rétablit une séance d'origine",
)
def delete_template(request: HttpRequest, key: str):
    bank.remove(key)
    return Status(204, None)


def race_out(race: Race) -> dict:
    everyone = list(Race.objects.all())
    return races.describe(race, races.list_alerts(race, everyone), services.today())


def _get_race(race_id: int) -> Race:
    return get_object_or_404(Race, pk=race_id)


@router.get("/races", response=RacesOut, summary="Dossards, et formats proposés")
def list_races(request: HttpRequest):
    everyone, ref_day = list(Race.objects.all()), services.today()
    return {
        "races": [races.describe(r, races.list_alerts(r, everyone), ref_day) for r in everyone],
        "forms": races.forms_out(),
    }


@router.post("/races", response={201: RaceOut, 400: Detail}, summary="Ajoute un dossard")
def create_race(request: HttpRequest, payload: RaceIn):
    return Status(201, race_out(races.save(payload.dict())))


@router.post(
    "/races/preview",
    response={200: RacePreviewOut, 400: Detail, 404: Detail},
    summary="Poids, conflit et alertes d'une fiche en cours de saisie ; n'écrit rien",
)
def preview_race(request: HttpRequest, payload: RaceIn, race_id: int | None = Query(None)):
    return races.preview(payload.dict(), _get_race(race_id) if race_id else None)


@router.put(
    "/races/{race_id}",
    response={200: RaceOut, 400: Detail, 404: Detail},
    summary="Modifie un dossard",
)
def update_race(request: HttpRequest, race_id: int, payload: RaceIn):
    return race_out(races.save(payload.dict(), _get_race(race_id)))


@router.delete("/races/{race_id}", response={204: None, 404: Detail}, summary="Supprime un dossard")
def delete_race(request: HttpRequest, race_id: int):
    _get_race(race_id).delete()
    return Status(204, None)
