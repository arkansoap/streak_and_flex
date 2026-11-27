"""
Routes /api/contracts. Monté par `config.api`. Le contrat complet est dans docs/API.md.

Aucune règle ici : chaque route charge, délègue à `services`, sérialise. Une règle
violée lève `ContractError`, rendue en 400 par `config.api`. Les actions sur un contrat
renvoient toutes le contrat détaillé, pour que l'interface se mette à jour en un appel.
"""

from django.http import HttpRequest
from django.shortcuts import get_object_or_404
from ninja import Query, Router, Status

from streaks.models import Streak
from streaks.schemas import Detail
from streaks.services import compute_stats

from . import services
from .models import Attempt, Contract, JournalEntry, Milestone
from .schemas import (
    AlertOut,
    AmendIn,
    ArchiveIn,
    AssessIn,
    ContractDetailOut,
    ContractIn,
    ContractOut,
    ContractPatch,
    DetachIn,
    MilestoneIn,
    MilestonePatch,
    NoteIn,
    ReviewIn,
    SignIn,
)

router = Router()

PREFETCH = ("attempts__amendments", "attempts__milestones", "streaks__checkins")


def ref(contract: Contract) -> dict:
    return {"id": contract.id, "title": contract.title, "emoji": contract.emoji}


def serialize_attempt(attempt: Attempt) -> dict:
    return {
        "id": attempt.id,
        "number": attempt.number,
        "objective": attempt.objective,
        "level_base": attempt.level_base,
        "level_ambitious": attempt.level_ambitious,
        "level_eldorado": attempt.level_eldorado,
        "reward": attempt.reward,
        "start_date": attempt.start_date,
        "end_date": attempt.end_date,
        "signed_at": attempt.signed_at,
        "signature": attempt.signature,
        "result": attempt.result,
        "assessment": attempt.assessment,
        "assessed_at": attempt.assessed_at,
        "amendments": list(attempt.amendments.all()),
        "milestones": list(attempt.milestones.all()),
    }


def serialize(contract: Contract) -> dict:
    """Le contrat, sa tentative en cours, son avancement et les actions permises."""
    return {
        **ref(contract),
        "kind": contract.kind,
        "why": contract.why,
        "means": contract.means,
        "parent": ref(contract.parent) if contract.parent else None,
        "next_review": contract.next_review,
        "archived": contract.archived,
        "archive_note": contract.archive_note,
        "created_at": contract.created_at,
        "status": services.status(contract),
        "attempt": serialize_attempt(services.current_attempt(contract)),
        **services.progress(contract),
        "streaks": [
            {
                "id": s.id,
                "name": s.name,
                "emoji": s.emoji,
                "color": s.color,
                "period": s.period,
                "current_streak": compute_stats(s).current_streak,
                "archived": s.archived,
            }
            for s in contract.streaks.all()
        ],
        "actions": services.actions(contract),
    }


def serialize_detail(contract_id: int) -> dict:
    """Recharge le contrat avec tout son historique (après une action, l'état a changé)."""
    contract = load(contract_id)
    return {
        **serialize(contract),
        "attempts": [serialize_attempt(a) for a in contract.attempts.all()],
        "journal": list(contract.journal.all()),
        "follow_ups": [
            {**ref(c), "status": services.status(c)}
            for c in contract.follow_ups.prefetch_related("attempts")
        ],
    }


def load(contract_id: int) -> Contract:
    return get_object_or_404(
        Contract.objects.select_related("parent").prefetch_related(*PREFETCH), pk=contract_id
    )


@router.get("", response=list[ContractOut], summary="Liste des contrats")
def list_contracts(request: HttpRequest, archived: bool = Query(False)):
    qs = (
        Contract.objects.filter(archived_at__isnull=not archived)
        .select_related("parent")
        .prefetch_related(*PREFETCH)
    )
    return [serialize(c) for c in qs]


@router.post("", response={201: ContractDetailOut, 400: Detail}, summary="Crée un brouillon")
def create_contract(request: HttpRequest, payload: ContractIn):
    contract = services.create_contract(payload.dict())
    return Status(201, serialize_detail(contract.id))


@router.get("/today", response=list[AlertOut], summary="Ce que les contrats demandent aujourd'hui")
def today_alerts(request: HttpRequest):
    return services.alerts()


@router.get(
    "/{contract_id}", response={200: ContractDetailOut, 404: Detail}, summary="Détail d'un contrat"
)
def get_contract(request: HttpRequest, contract_id: int):
    return serialize_detail(contract_id)


@router.patch(
    "/{contract_id}",
    response={200: ContractDetailOut, 400: Detail, 404: Detail},
    summary="Modifie un brouillon ou un atemporel (titre et emoji : toujours)",
)
def update_contract(request: HttpRequest, contract_id: int, payload: ContractPatch):
    services.update_contract(load(contract_id), payload.dict(exclude_unset=True))
    return serialize_detail(contract_id)


@router.delete(
    "/{contract_id}",
    response={204: None, 400: Detail, 404: Detail},
    summary="Supprime un brouillon jamais signé",
)
def delete_contract(request: HttpRequest, contract_id: int):
    services.delete_contract(load(contract_id))
    return Status(204, None)


@router.post(
    "/{contract_id}/sign",
    response={200: ContractDetailOut, 400: Detail, 404: Detail},
    summary="Signe la tentative en cours et verrouille ses termes",
)
def sign(request: HttpRequest, contract_id: int, payload: SignIn):
    services.sign(load(contract_id), payload.signature)
    return serialize_detail(contract_id)


@router.post(
    "/{contract_id}/amendments",
    response={200: ContractDetailOut, 400: Detail, 404: Detail},
    summary="Avenant : change des termes signés, avec un motif",
)
def amend(request: HttpRequest, contract_id: int, payload: AmendIn):
    data = payload.dict(exclude_unset=True)
    reason = data.pop("reason")
    services.amend(load(contract_id), reason, data)
    return serialize_detail(contract_id)


@router.post(
    "/{contract_id}/assessment",
    response={200: ContractDetailOut, 400: Detail, 404: Detail},
    summary="Bilan au terme : réussi, partiel ou échec",
)
def assess(request: HttpRequest, contract_id: int, payload: AssessIn):
    services.assess(load(contract_id), payload.result, payload.text)
    return serialize_detail(contract_id)


@router.post(
    "/{contract_id}/relaunch",
    response={200: ContractDetailOut, 400: Detail, 404: Detail},
    summary="Ouvre la tentative suivante, en brouillon",
)
def relaunch(request: HttpRequest, contract_id: int):
    services.relaunch(load(contract_id))
    return serialize_detail(contract_id)


@router.post(
    "/{contract_id}/archive",
    response={200: ContractDetailOut, 400: Detail, 404: Detail},
    summary="Archive (après bilan, ou un atemporel)",
)
def archive(request: HttpRequest, contract_id: int, payload: ArchiveIn):
    services.archive(load(contract_id), payload.note)
    return serialize_detail(contract_id)


@router.post(
    "/{contract_id}/unarchive",
    response={200: ContractDetailOut, 400: Detail, 404: Detail},
    summary="Sort des archives un atemporel ou un brouillon de relance",
)
def unarchive(request: HttpRequest, contract_id: int):
    services.unarchive(load(contract_id))
    return serialize_detail(contract_id)


@router.post(
    "/{contract_id}/review",
    response={200: ContractDetailOut, 400: Detail, 404: Detail},
    summary="Revue d'un atemporel : fixe la prochaine",
)
def review(request: HttpRequest, contract_id: int, payload: ReviewIn):
    services.mark_reviewed(load(contract_id), payload.next_review, payload.note)
    return serialize_detail(contract_id)


@router.post(
    "/{contract_id}/milestones",
    response={200: ContractDetailOut, 400: Detail, 404: Detail},
    summary="Ajoute un jalon à la tentative en cours",
)
def add_milestone(request: HttpRequest, contract_id: int, payload: MilestoneIn):
    services.add_milestone(load(contract_id), payload.title, payload.due_date)
    return serialize_detail(contract_id)


@router.patch(
    "/{contract_id}/milestones/{milestone_id}",
    response={200: ContractDetailOut, 400: Detail, 404: Detail},
    summary="Modifie, coche ou rouvre un jalon",
)
def update_milestone(
    request: HttpRequest, contract_id: int, milestone_id: int, payload: MilestonePatch
):
    milestone = get_object_or_404(Milestone, pk=milestone_id, attempt__contract_id=contract_id)
    services.update_milestone(load(contract_id), milestone, payload.dict(exclude_unset=True))
    return serialize_detail(contract_id)


@router.delete(
    "/{contract_id}/milestones/{milestone_id}",
    response={200: ContractDetailOut, 400: Detail, 404: Detail},
    summary="Retire un jalon",
)
def delete_milestone(request: HttpRequest, contract_id: int, milestone_id: int):
    milestone = get_object_or_404(Milestone, pk=milestone_id, attempt__contract_id=contract_id)
    services.delete_milestone(load(contract_id), milestone)
    return serialize_detail(contract_id)


@router.post(
    "/{contract_id}/journal",
    response={200: ContractDetailOut, 400: Detail, 404: Detail},
    summary="Ajoute une note au journal",
)
def add_note(request: HttpRequest, contract_id: int, payload: NoteIn):
    services.add_note(load(contract_id), payload.text, payload.day)
    return serialize_detail(contract_id)


@router.delete(
    "/{contract_id}/journal/{entry_id}",
    response={200: ContractDetailOut, 400: Detail, 404: Detail},
    summary="Supprime une note manuelle",
)
def delete_note(request: HttpRequest, contract_id: int, entry_id: int):
    services.delete_note(get_object_or_404(JournalEntry, pk=entry_id, contract_id=contract_id))
    return serialize_detail(contract_id)


@router.post(
    "/{contract_id}/streaks/{streak_id}",
    response={200: ContractDetailOut, 400: Detail, 404: Detail},
    summary="Rattache un streak comme engagement",
)
def attach_streak(request: HttpRequest, contract_id: int, streak_id: int):
    streak = get_object_or_404(Streak.objects.select_related("contract"), pk=streak_id)
    services.attach_streak(load(contract_id), streak)
    return serialize_detail(contract_id)


@router.post(
    "/{contract_id}/streaks/{streak_id}/detach",
    response={200: ContractDetailOut, 400: Detail, 404: Detail},
    summary="Retire un engagement (avenant motivé si le contrat est signé)",
)
def detach_streak(request: HttpRequest, contract_id: int, streak_id: int, payload: DetachIn):
    streak = get_object_or_404(Streak.objects.select_related("contract"), pk=streak_id)
    services.detach_streak(load(contract_id), streak, payload.reason)
    return serialize_detail(contract_id)
