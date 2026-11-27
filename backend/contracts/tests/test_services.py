"""Tests des règles de contrat : ce que la signature verrouille et ce qui reste permis."""

from datetime import date, timedelta

import pytest

from contracts import services
from contracts.models import Kind, Result
from contracts.services import ContractError
from streaks.models import Streak

D0 = date(2026, 11, 16)  # un lundi


def draft(kind=Kind.OBJECTIVE, **over):
    data = {
        "kind": kind,
        "title": "Marathon en moins de 3 h",
        "why": "Me prouver que je tiens un plan sur quinze semaines.",
        "objective": "Finir le marathon du 28 février.",
        "level_base": "Finir la course",
        "level_ambitious": "Moins de 3 h 10",
        "level_eldorado": "Moins de 3 h",
        "start_date": D0,
        "end_date": None if kind == Kind.TIMELESS else D0 + timedelta(days=104),
    }
    return services.create_contract(data | over)


def make_streak(name="Sport") -> Streak:
    return Streak.objects.create(
        name=name,
        full_label="Séance prévue",
        simplified_label="30 min",
        minimum_label="15 min",
        start_date=D0,
    )


def signed(kind=Kind.OBJECTIVE, **over):
    contract = draft(kind, **over)
    services.sign(contract, "Thibault", D0)
    return contract


@pytest.mark.django_db
def test_draft_is_free_then_signature_locks_terms():
    contract = draft()
    assert services.status(contract, D0) == "draft"
    services.update_contract(contract, {"objective": "Finir le marathon de Séville."})
    services.sign(contract, "Thibault", D0)
    assert services.status(contract, D0) == "active"
    assert services.current_attempt(contract).signature == "Thibault"

    with pytest.raises(ContractError, match="avenant"):
        services.update_contract(contract, {"objective": "Finir un semi."})
    with pytest.raises(ContractError, match="avenant"):
        services.update_contract(contract, {"why": "Autre raison."})
    # Le titre et l'emoji ne sont pas des termes.
    services.update_contract(contract, {"title": "Marathon sub 3", "emoji": "🏃"})
    assert contract.title == "Marathon sub 3"
    assert contract.journal.filter(automatic=True).count() == 1


@pytest.mark.django_db
def test_signature_requires_a_complete_contract():
    with pytest.raises(ContractError, match="pourquoi"):
        services.sign(draft(why=""), "Thibault", D0)
    with pytest.raises(ContractError, match="date de fin"):
        services.sign(draft(end_date=None), "Thibault", D0)
    with pytest.raises(ContractError, match="niveau de base"):
        services.sign(draft(level_base=""), "Thibault", D0)
    with pytest.raises(ContractError, match="signature"):
        services.sign(draft(), "  ", D0)


@pytest.mark.django_db
def test_habit_needs_ninety_days_and_a_streak():
    short = draft(Kind.HABIT, end_date=D0 + timedelta(days=88))
    services.attach_streak(short, make_streak())
    with pytest.raises(ContractError, match="au moins 90 jours"):
        services.sign(short, "Thibault", D0)

    no_streak = draft(Kind.HABIT, end_date=D0 + timedelta(days=89))
    with pytest.raises(ContractError, match="streak"):
        services.sign(no_streak, "Thibault", D0)
    services.attach_streak(no_streak, make_streak("Lecture"))
    services.sign(no_streak, "Thibault", D0)
    assert services.status(no_streak, D0) == "active"


@pytest.mark.django_db
def test_signed_contract_is_neither_deleted_nor_archived_while_running():
    contract = signed()
    with pytest.raises(ContractError, match="ne se supprime pas"):
        services.delete_contract(contract)
    with pytest.raises(ContractError, match="terme"):
        services.archive(contract, "", D0)
    services.delete_contract(draft(title="Idée en vrac"))


@pytest.mark.django_db
def test_amendment_records_old_terms_and_needs_a_reason():
    contract = signed()
    end = services.current_attempt(contract).end_date
    with pytest.raises(ContractError, match="motif"):
        services.amend(contract, " ", {"objective": "Finir un semi."}, D0)
    with pytest.raises(ContractError, match="ne change rien"):
        services.amend(contract, "Pour voir", {"end_date": end}, D0)
    with pytest.raises(ContractError, match="passé"):
        services.amend(contract, "Trop tard", {"end_date": D0 - timedelta(days=1)}, D0)

    amendment = services.amend(
        contract,
        "Blessure au mollet, la course est reportée.",
        {"end_date": end + timedelta(days=30), "level_base": "Finir sans marcher"},
        D0 + timedelta(days=10),
    )
    assert [c["field"] for c in amendment.changes] == ["end_date", "level_base"]
    assert amendment.changes[1]["before"] == "Finir la course"
    assert services.current_attempt(contract).level_base == "Finir sans marcher"
    assert "Avenant (date de fin, niveau de base)" in contract.journal.first().text


@pytest.mark.django_db
def test_assessment_waits_for_the_term_unless_an_amendment_brings_it_forward():
    contract = signed()
    midway = D0 + timedelta(days=40)
    with pytest.raises(ContractError, match="terme"):
        services.assess(contract, Result.FAILURE, "Je n'y arrive pas.", midway)
    # La seule sortie avant le terme : un avenant avance la date de fin, puis le bilan.
    services.amend(contract, "Course annulée par l'organisateur.", {"end_date": midway}, midway)
    services.assess(contract, Result.PARTIAL, "Le plan était tenu à 80 %.", midway)
    assert services.status(contract, midway) == "to_decide"


@pytest.mark.django_db
def test_term_passed_asks_for_assessment_and_success_archives():
    contract = signed()
    after = services.current_attempt(contract).end_date + timedelta(days=3)
    assert services.status(contract, after) == "to_assess"
    with pytest.raises(ContractError, match="en cours"):
        services.amend(contract, "Encore un mois", {"end_date": after + timedelta(days=30)}, after)
    with pytest.raises(ContractError, match="bilan"):
        services.archive(contract, "", after)
    with pytest.raises(ContractError, match="vide"):
        services.assess(contract, Result.SUCCESS, "", after)

    services.assess(contract, Result.SUCCESS, "2 h 58, plan suivi de bout en bout.", after)
    assert contract.archived and services.status(contract, after) == "archived"
    flags = services.actions(contract, after)
    assert flags["follow_up"] is True and flags["relaunch"] is False

    follow_up = draft(title="Marathon en 2 h 50", parent_id=contract.id)
    assert follow_up.parent_id == contract.id


@pytest.mark.django_db
def test_failure_then_relaunch_opens_next_attempt_with_copied_terms():
    contract = signed()
    services.add_milestone(contract, "Test VMA", D0 + timedelta(days=14))
    kept = services.add_milestone(contract, "Sortie reine", D0 + timedelta(days=70))
    done = contract.attempts.first().milestones.get(title="Test VMA")
    services.update_milestone(contract, done, {"done": True})
    after = services.current_attempt(contract).end_date + timedelta(days=1)
    services.assess(contract, Result.FAILURE, "Abandon au 30e km, départ trop rapide.", after)
    assert services.status(contract, after) == "to_decide"
    with pytest.raises(ContractError, match="prolongement"):
        draft(title="Suite", parent_id=contract.id)

    services.archive(contract, "", after)
    attempt = services.relaunch(contract, after)
    contract.refresh_from_db()
    assert attempt.number == 2 and not contract.archived
    assert attempt.objective == "Finir le marathon du 28 février."
    assert attempt.end_date is None and not attempt.signed
    assert [m.title for m in attempt.milestones.all()] == [kept.title]
    assert services.status(contract, after) == "draft"
    # La tentative suivante est un brouillon : ses termes se réécrivent avant de re-signer.
    services.update_contract(
        contract, {"level_base": "Finir en gestion", "end_date": after + timedelta(days=120)}
    )
    services.sign(contract, "Thibault", after)
    assert services.status(contract, after) == "active"
    assert contract.attempts.get(number=1).result == Result.FAILURE


@pytest.mark.django_db
def test_timeless_stays_editable_is_reviewed_and_archives_reversibly():
    contract = signed(Kind.TIMELESS, title="Site arkansoap", end_date=None)
    assert services.current_attempt(contract).end_date is None
    assert contract.next_review == D0 + timedelta(days=90)
    services.update_contract(contract, {"objective": "Un site avec une section jeux."})
    flags = services.actions(contract, D0)
    assert flags["amend"] is False and flags["assess"] is False and flags["review"] is True

    assert services.alerts(D0) == []
    due = D0 + timedelta(days=90)
    assert [a["kind"] for a in services.alerts(due)] == ["review"]
    services.mark_reviewed(contract, due + timedelta(days=60), "Toujours d'actualité.", due)
    assert services.alerts(due) == []

    with pytest.raises(ContractError, match="pourquoi"):
        services.archive(contract, "", due)
    services.archive(contract, "Plus envie de ce chantier.", due)
    assert services.status(contract, due) == "archived"
    services.unarchive(contract, due)
    assert services.status(contract, due) == "active"


@pytest.mark.django_db
def test_milestones_are_free_but_traced_once_signed():
    contract = draft()
    services.add_milestone(contract, "Inscription", D0 + timedelta(days=5))
    assert contract.journal.count() == 0  # brouillon : aucune trace
    services.sign(contract, "Thibault", D0)
    milestone = services.current_attempt(contract).milestones.get()
    services.update_milestone(contract, milestone, {"due_date": D0 + timedelta(days=9)})
    services.update_milestone(contract, milestone, {"done": True})
    texts = list(contract.journal.values_list("text", flat=True))
    assert any("déplacé : 21/11/2026 → 25/11/2026" in t for t in texts)
    assert any(t == "Jalon atteint : Inscription." for t in texts)
    assert services.progress(contract, D0)["milestones_done"] == 1


@pytest.mark.django_db
def test_detaching_a_signed_engagement_is_an_amendment():
    contract = draft(Kind.SEASONAL, end_date=D0 + timedelta(days=60))
    sport, reading = make_streak(), make_streak("Lecture")
    services.attach_streak(contract, sport)
    services.detach_streak(contract, sport)  # brouillon : libre
    services.attach_streak(contract, sport)
    services.sign(contract, "Thibault", D0)
    services.attach_streak(contract, reading)  # ajouter un engagement reste permis

    with pytest.raises(ContractError, match="engagement du contrat"):
        services.check_streak_free(sport)
    with pytest.raises(ContractError, match="motif"):
        services.detach_streak(contract, sport)
    services.detach_streak(contract, sport, "Tendinite, je garde la lecture.")
    sport.refresh_from_db()
    assert sport.contract is None
    amendment = services.current_attempt(contract).amendments.get()
    assert amendment.changes[0]["field"] == "streaks"

    other = draft(title="Autre contrat")
    with pytest.raises(ContractError, match="déjà l'engagement"):
        services.attach_streak(other, reading)


@pytest.mark.django_db
def test_alerts_cover_deadline_milestones_assessment_and_decision():
    contract = signed()
    end = services.current_attempt(contract).end_date
    services.add_milestone(contract, "Dossard retiré", end - timedelta(days=2))
    assert services.alerts(D0) == []

    near = end - timedelta(days=4)
    assert [(a["kind"], a["days"]) for a in services.alerts(near)] == [
        ("milestone", 2),
        ("deadline", 4),
    ]
    late = end + timedelta(days=2)
    assert [(a["kind"], a["days"]) for a in services.alerts(late)] == [
        ("assess", -2),
        ("milestone", -4),
    ]
    services.assess(contract, Result.FAILURE, "Blessé une semaine avant.", late)
    assert [a["kind"] for a in services.alerts(late)] == ["decide"]


@pytest.mark.django_db
def test_notes_are_manual_and_automatic_traces_stay():
    contract = signed()
    note = services.add_note(contract, "Semaine 4 : fatigue, j'allège le vélo.", D0)
    with pytest.raises(ContractError, match="futur"):
        services.add_note(contract, "Demain", services.today() + timedelta(days=1))
    with pytest.raises(ContractError, match="automatiques"):
        services.delete_note(contract.journal.get(automatic=True))
    services.delete_note(note)
    assert contract.journal.count() == 1
