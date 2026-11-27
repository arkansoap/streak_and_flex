"""
Règles métier des contrats : c'est ici que se décide ce qu'on a le droit de faire.

Cycle d'une tentative : brouillon → signée (termes verrouillés) → terme atteint →
bilan (réussi, partiel, échec) → suite. Les règles tenues ici :

- signer verrouille les termes ; ensuite seul un avenant daté et motivé les change ;
- un contrat signé ne se supprime pas, et un contrat en cours ne s'archive pas : il va
  à son terme, ou un avenant en avance la date de fin ;
- l'échec n'est pas un bouton : c'est un résultat du bilan, écrit au terme ;
- après un bilan réussi le contrat est archivé et peut avoir un prolongement (un
  nouveau contrat relié) ; après un échec ou un résultat partiel on relance (tentative
  suivante, termes ajustables avant de re-signer) ou on archive ;
- les jalons se modifient librement, chaque changement est tracé dans le journal ;
- un contrat atemporel n'a ni terme ni bilan : ses termes restent libres, il a une
  date de revue et s'archive de façon réversible.

L'API ne fait que charger, appeler ces fonctions et sérialiser. `actions()` dit à
l'interface quels boutons proposer, pour qu'elle ne rejoue pas ces règles.
"""

from __future__ import annotations

from datetime import date, timedelta

from django.db import transaction
from django.utils import timezone

from streaks.models import Streak

from .models import Amendment, Attempt, Contract, JournalEntry, Kind, Milestone, Result

HABIT_MIN_DAYS = 90
DEFAULT_REVIEW_DAYS = 90
DEADLINE_ALERT_DAYS = 7
MILESTONE_ALERT_DAYS = 3

DRAFT, ACTIVE, TO_ASSESS, TO_DECIDE, ARCHIVED = (
    "draft",
    "active",
    "to_assess",
    "to_decide",
    "archived",
)

CONTRACT_FIELDS = ("kind", "why", "means", "next_review")
COSMETIC_FIELDS = ("title", "emoji")
TERM_FIELDS = (
    "objective",
    "level_base",
    "level_ambitious",
    "level_eldorado",
    "reward",
    "start_date",
    "end_date",
)
AMENDABLE_FIELDS = (
    "objective",
    "level_base",
    "level_ambitious",
    "level_eldorado",
    "reward",
    "end_date",
)
FIELD_LABELS = {
    "objective": "Objectif",
    "level_base": "Niveau de base",
    "level_ambitious": "Niveau ambitieux",
    "level_eldorado": "El Dorado",
    "reward": "Récompense",
    "end_date": "Date de fin",
    "streaks": "Engagements",
}


class ContractError(Exception):
    """Règle métier violée ; l'API la rend en 400 avec le message tel quel."""


def today() -> date:
    return timezone.localdate()


def fr(day: date | None) -> str:
    return day.strftime("%d/%m/%Y") if day else "sans date"


def current_attempt(contract: Contract) -> Attempt:
    """La tentative en cours : la dernière. Un contrat en a toujours au moins une."""
    return max(contract.attempts.all(), key=lambda a: a.number)


def ever_signed(contract: Contract) -> bool:
    return any(a.signed for a in contract.attempts.all())


def status(contract: Contract, ref_day: date | None = None) -> str:
    """État du contrat. `to_assess` : terme dépassé sans bilan. `to_decide` : bilan
    écrit (partiel ou échec), reste à relancer ou archiver."""
    ref_day = ref_day or today()
    attempt = current_attempt(contract)
    if contract.archived:
        return ARCHIVED
    if not attempt.signed:
        return DRAFT
    if attempt.result:
        return TO_DECIDE
    if contract.kind != Kind.TIMELESS and attempt.end_date and attempt.end_date < ref_day:
        return TO_ASSESS
    return ACTIVE


def terms_locked(contract: Contract) -> bool:
    """Vrai quand les termes ne changent plus que par avenant (signé, hors atemporel)."""
    return current_attempt(contract).signed and contract.kind != Kind.TIMELESS


def actions(contract: Contract, ref_day: date | None = None) -> dict[str, bool]:
    """Ce que l'interface peut proposer maintenant. Chaque action revérifie sa règle."""
    ref_day = ref_day or today()
    state = status(contract, ref_day)
    attempt = current_attempt(contract)
    timeless = contract.kind == Kind.TIMELESS
    running = attempt.signed and not attempt.result and not contract.archived
    reviewed_not_success = attempt.result in (Result.PARTIAL, Result.FAILURE)
    at_term = bool(attempt.end_date) and attempt.end_date <= ref_day
    return {
        "edit_terms": not contract.archived and not terms_locked(contract),
        "sign": state == DRAFT,
        "amend": state == ACTIVE and not timeless,
        "assess": running and not timeless and at_term,
        "relaunch": reviewed_not_success,
        "archive": (
            state == TO_DECIDE
            or (timeless and not contract.archived)
            or (state == DRAFT and attempt.number > 1)
        ),
        "unarchive": contract.archived and (timeless or not attempt.signed),
        "follow_up": (
            attempt.result in (Result.SUCCESS, Result.PARTIAL) or (timeless and attempt.signed)
        ),
        "review": timeless and state == ACTIVE,
        "delete": not ever_signed(contract),
        "milestones": not contract.archived and not attempt.result,
    }


def log(contract: Contract, text: str, day: date | None = None) -> JournalEntry:
    """Trace automatique dans le journal du contrat."""
    return JournalEntry.objects.create(
        contract=contract, date=day or today(), text=text, automatic=True
    )


def _check_dates(start: date | None, end: date | None) -> None:
    if start and end and end < start:
        raise ContractError("La date de fin est avant la date de début.")


# --- Création, modification, suppression ---------------------------------------------


@transaction.atomic
def create_contract(data: dict) -> Contract:
    """Crée le contrat en brouillon avec sa première tentative."""
    parent = None
    if data.get("parent_id"):
        parent = Contract.objects.filter(pk=data["parent_id"]).first()
        if parent is None:
            raise ContractError("Contrat d'origine introuvable.")
        if not actions(parent)["follow_up"]:
            raise ContractError(
                "Un prolongement se crée après un bilan réussi ou partiel, ou depuis un "
                "contrat atemporel signé."
            )
    terms = {k: data.get(k) for k in TERM_FIELDS if data.get(k) is not None}
    if data["kind"] == Kind.TIMELESS:
        terms["end_date"] = None
    _check_dates(terms.get("start_date"), terms.get("end_date"))
    contract = Contract.objects.create(
        kind=data["kind"],
        title=data["title"],
        emoji=data.get("emoji", ""),
        why=data.get("why", ""),
        means=data.get("means", ""),
        next_review=data.get("next_review") if data["kind"] == Kind.TIMELESS else None,
        parent=parent,
    )
    Attempt.objects.create(contract=contract, number=1, **terms)
    return contract


@transaction.atomic
def update_contract(contract: Contract, data: dict) -> Contract:
    """Applique une modification. Titre et emoji restent libres ; le reste ne se modifie
    qu'en brouillon ou sur un atemporel. Sinon il faut un avenant."""
    attempt = current_attempt(contract)
    substantive = [k for k in data if k in CONTRACT_FIELDS or k in TERM_FIELDS]
    if substantive and contract.archived:
        raise ContractError("Un contrat archivé ne se modifie plus.")
    if substantive and terms_locked(contract):
        raise ContractError("Ce contrat est signé : ses termes ne changent que par avenant.")
    if "kind" in data and data["kind"] != contract.kind and attempt.signed:
        raise ContractError("Le type d'un contrat signé ne change pas.")
    for key in (*COSMETIC_FIELDS, *CONTRACT_FIELDS):
        if key in data:
            setattr(contract, key, data[key])
    for key in TERM_FIELDS:
        if key in data:
            setattr(attempt, key, data[key])
    if contract.kind == Kind.TIMELESS:
        attempt.end_date = None
    else:
        contract.next_review = None
    _check_dates(attempt.start_date, attempt.end_date)
    contract.save()
    attempt.save()
    return contract


def delete_contract(contract: Contract) -> None:
    if ever_signed(contract):
        raise ContractError(
            "Un contrat signé ne se supprime pas : il va à son terme, puis il s'archive."
        )
    contract.delete()


# --- Signature ----------------------------------------------------------------------


@transaction.atomic
def sign(contract: Contract, signature: str, ref_day: date | None = None) -> Contract:
    """Signe la tentative en cours : vérifie que le contrat est complet, puis verrouille."""
    ref_day = ref_day or today()
    attempt = current_attempt(contract)
    if status(contract, ref_day) != DRAFT:
        raise ContractError("Ce contrat n'est pas un brouillon à signer.")
    if not signature.strip():
        raise ContractError("La signature est vide.")
    if not contract.why.strip():
        raise ContractError("Écris d'abord pourquoi tu veux réaliser ce contrat.")
    if not attempt.objective.strip():
        raise ContractError("Écris d'abord l'objectif du contrat.")

    attempt.start_date = attempt.start_date or ref_day
    if contract.kind == Kind.TIMELESS:
        attempt.end_date = None
        contract.next_review = contract.next_review or ref_day + timedelta(days=DEFAULT_REVIEW_DAYS)
    else:
        if not attempt.end_date:
            raise ContractError("Fixe d'abord la date de fin : un contrat a une échéance.")
        if attempt.end_date < ref_day:
            raise ContractError("La date de fin est déjà passée.")
        _check_dates(attempt.start_date, attempt.end_date)
    if contract.kind == Kind.OBJECTIVE and not attempt.level_base.strip():
        raise ContractError(
            "Décris d'abord le niveau de base : la version que tu es sûr de pouvoir réaliser."
        )
    if contract.kind == Kind.HABIT:
        days = (attempt.end_date - attempt.start_date).days + 1
        if days < HABIT_MIN_DAYS:
            raise ContractError(
                f"Un contrat habitude dure au moins {HABIT_MIN_DAYS} jours (ici {days})."
            )
        if not contract.streaks.filter(archived_at__isnull=True).exists():
            raise ContractError(
                "Rattache d'abord un streak : c'est lui qui porte l'habitude au quotidien."
            )

    attempt.signed_at = timezone.now()
    attempt.signature = signature.strip()
    attempt.save()
    contract.save()
    term = "sans échéance" if contract.kind == Kind.TIMELESS else f"jusqu'au {fr(attempt.end_date)}"
    label = "Contrat signé" if attempt.number == 1 else f"Tentative {attempt.number} signée"
    log(contract, f"{label} par {attempt.signature}, {term}.", ref_day)
    return contract


# --- Avenant ------------------------------------------------------------------------


def _display(value) -> str:
    if isinstance(value, date):
        return fr(value)
    return str(value) if value not in (None, "") else "(vide)"


@transaction.atomic
def amend(contract: Contract, reason: str, changes: dict, ref_day: date | None = None) -> Amendment:
    """Avenant : change des termes signés, avec un motif. Les anciens termes restent
    lisibles dans l'avenant. C'est aussi la seule sortie avant le terme : avancer la
    date de fin, puis écrire le bilan."""
    ref_day = ref_day or today()
    attempt = current_attempt(contract)
    if not actions(contract, ref_day)["amend"]:
        raise ContractError("Un avenant se fait sur un contrat signé et en cours.")
    if not reason.strip():
        raise ContractError("Un avenant a un motif : écris pourquoi tu changes les termes.")
    unknown = [k for k in changes if k not in AMENDABLE_FIELDS]
    if unknown:
        raise ContractError(f"Ces termes ne se modifient pas par avenant : {', '.join(unknown)}.")

    recorded = []
    for field, value in changes.items():
        before = getattr(attempt, field)
        if value == before:
            continue
        if field == "end_date":
            if value is None:
                raise ContractError("Un contrat signé garde une date de fin.")
            if value < ref_day:
                raise ContractError("La nouvelle date de fin ne peut pas être dans le passé.")
            _check_dates(attempt.start_date, value)
        if field == "objective" and not str(value).strip():
            raise ContractError("L'objectif ne peut pas être vide.")
        recorded.append(
            {
                "field": field,
                "label": FIELD_LABELS[field],
                "before": _display(before),
                "after": _display(value),
            }
        )
        setattr(attempt, field, value)
    if not recorded:
        raise ContractError("Cet avenant ne change rien.")
    attempt.save()
    amendment = Amendment.objects.create(attempt=attempt, reason=reason.strip(), changes=recorded)
    labels = ", ".join(c["label"].lower() for c in recorded)
    log(contract, f"Avenant ({labels}) : {reason.strip()}", ref_day)
    return amendment


# --- Bilan, relance, archivage --------------------------------------------------------


@transaction.atomic
def assess(contract: Contract, result: str, text: str, ref_day: date | None = None) -> Contract:
    """Bilan de la tentative. Réussi : le contrat est archivé. Sinon il reste visible
    jusqu'à la décision (relancer ou archiver)."""
    ref_day = ref_day or today()
    attempt = current_attempt(contract)
    if not actions(contract, ref_day)["assess"]:
        raise ContractError(
            "Le bilan s'écrit au terme du contrat. Pour finir plus tôt, un avenant avance "
            "la date de fin."
        )
    if not text.strip():
        raise ContractError("Le bilan est vide : écris ce qui a marché, ce qui a manqué.")
    attempt.result = Result(result)
    attempt.assessment = text.strip()
    attempt.assessed_at = timezone.now()
    attempt.save()
    log(contract, f"Bilan : {attempt.get_result_display().lower()}.", ref_day)
    if attempt.result == Result.SUCCESS:
        contract.archived_at = timezone.now()
        contract.save()
    return contract


@transaction.atomic
def relaunch(contract: Contract, ref_day: date | None = None) -> Attempt:
    """Nouvelle tentative du même contrat, en brouillon : termes recopiés et modifiables
    avant de re-signer, dates à refixer, jalons non atteints repris sans date."""
    ref_day = ref_day or today()
    previous = current_attempt(contract)
    if not actions(contract, ref_day)["relaunch"]:
        raise ContractError("On relance un contrat dont le bilan est partiel ou en échec.")
    attempt = Attempt.objects.create(
        contract=contract,
        number=previous.number + 1,
        objective=previous.objective,
        level_base=previous.level_base,
        level_ambitious=previous.level_ambitious,
        level_eldorado=previous.level_eldorado,
        reward=previous.reward,
    )
    for milestone in previous.milestones.filter(done_on__isnull=True):
        Milestone.objects.create(attempt=attempt, title=milestone.title)
    contract.archived_at = None
    contract.archive_note = ""
    contract.save()
    log(contract, f"Contrat relancé : tentative {attempt.number} en préparation.", ref_day)
    return attempt


@transaction.atomic
def archive(contract: Contract, note: str = "", ref_day: date | None = None) -> Contract:
    ref_day = ref_day or today()
    state = status(contract, ref_day)
    if state == ARCHIVED:
        raise ContractError("Ce contrat est déjà archivé.")
    if not actions(contract, ref_day)["archive"]:
        if state == TO_ASSESS:
            raise ContractError("Écris d'abord le bilan : il précède l'archivage.")
        if state == DRAFT:
            raise ContractError("Un brouillon jamais signé se supprime, il ne s'archive pas.")
        raise ContractError(
            "Un contrat en cours ne s'archive pas : il va à son terme, ou un avenant en "
            "avance la date de fin."
        )
    if contract.kind == Kind.TIMELESS and not note.strip():
        raise ContractError("Écris en une ligne pourquoi tu archives ce chantier.")
    contract.archived_at = timezone.now()
    contract.archive_note = note.strip()
    contract.save()
    log(contract, "Contrat archivé." + (f" {note.strip()}" if note.strip() else ""), ref_day)
    return contract


@transaction.atomic
def unarchive(contract: Contract, ref_day: date | None = None) -> Contract:
    if not actions(contract, ref_day)["unarchive"]:
        raise ContractError(
            "Ce contrat archivé ne se rouvre pas tel quel : relance-le ou crée un prolongement."
        )
    contract.archived_at = None
    contract.archive_note = ""
    contract.save()
    log(contract, "Contrat sorti des archives.", ref_day)
    return contract


@transaction.atomic
def mark_reviewed(
    contract: Contract, next_review: date, note: str = "", ref_day: date | None = None
) -> Contract:
    """Revue d'un contrat atemporel : on note où on en est et on fixe la suivante."""
    ref_day = ref_day or today()
    if not actions(contract, ref_day)["review"]:
        raise ContractError("La revue concerne les contrats atemporels signés et non archivés.")
    if next_review <= ref_day:
        raise ContractError("La prochaine revue doit être dans le futur.")
    contract.next_review = next_review
    contract.save()
    text = f"Revue faite, prochaine le {fr(next_review)}."
    log(contract, f"{text} {note.strip()}".strip(), ref_day)
    return contract


# --- Jalons -------------------------------------------------------------------------


def _milestones_open(contract: Contract) -> Attempt:
    if not actions(contract)["milestones"]:
        raise ContractError("Les jalons de ce contrat ne se modifient plus.")
    return current_attempt(contract)


def _trace(contract: Contract, attempt: Attempt, text: str) -> None:
    """Les jalons d'un brouillon se préparent sans laisser de trace ; ensuite tout est noté."""
    if attempt.signed:
        log(contract, text)


@transaction.atomic
def add_milestone(contract: Contract, title: str, due_date: date | None = None) -> Milestone:
    attempt = _milestones_open(contract)
    if not title.strip():
        raise ContractError("Un jalon a un intitulé.")
    milestone = Milestone.objects.create(attempt=attempt, title=title.strip(), due_date=due_date)
    _trace(contract, attempt, f"Jalon ajouté : {milestone.title} ({fr(due_date)}).")
    return milestone


@transaction.atomic
def update_milestone(contract: Contract, milestone: Milestone, data: dict) -> Milestone:
    """Modifie un jalon. `done` coche ou rouvre ; chaque changement est tracé à part."""
    attempt = _milestones_open(contract)
    if milestone.attempt_id != attempt.id:
        raise ContractError("Ce jalon appartient à une tentative terminée.")
    if "title" in data and data["title"].strip() != milestone.title:
        if not data["title"].strip():
            raise ContractError("Un jalon a un intitulé.")
        _trace(contract, attempt, f"Jalon « {milestone.title} » renommé : {data['title'].strip()}.")
        milestone.title = data["title"].strip()
    if "due_date" in data and data["due_date"] != milestone.due_date:
        _trace(
            contract,
            attempt,
            f"Jalon « {milestone.title} » déplacé : {fr(milestone.due_date)} → "
            f"{fr(data['due_date'])}.",
        )
        milestone.due_date = data["due_date"]
    if "done" in data and data["done"] != (milestone.done_on is not None):
        milestone.done_on = today() if data["done"] else None
        verb = "atteint" if data["done"] else "rouvert"
        _trace(contract, attempt, f"Jalon {verb} : {milestone.title}.")
    milestone.save()
    return milestone


@transaction.atomic
def delete_milestone(contract: Contract, milestone: Milestone) -> None:
    attempt = _milestones_open(contract)
    if milestone.attempt_id != attempt.id:
        raise ContractError("Ce jalon appartient à une tentative terminée.")
    _trace(contract, attempt, f"Jalon retiré : {milestone.title}.")
    milestone.delete()


# --- Journal ------------------------------------------------------------------------


def add_note(contract: Contract, text: str, day: date | None = None) -> JournalEntry:
    if not text.strip():
        raise ContractError("La note est vide.")
    if day and day > today():
        raise ContractError("Une note du journal ne peut pas être datée du futur.")
    return JournalEntry.objects.create(contract=contract, date=day or today(), text=text.strip())


def delete_note(entry: JournalEntry) -> None:
    if entry.automatic:
        raise ContractError("Les traces automatiques du journal ne se suppriment pas.")
    entry.delete()


# --- Engagements (streaks rattachés) -----------------------------------------------------


@transaction.atomic
def attach_streak(contract: Contract, streak: Streak) -> None:
    """Rattache un streak au contrat. Ajouter un engagement est toujours possible."""
    if contract.archived:
        raise ContractError("On ne rattache pas de streak à un contrat archivé.")
    if streak.contract_id == contract.id:
        return
    if streak.contract_id:
        raise ContractError(
            f"Ce streak est déjà l'engagement du contrat « {streak.contract.title} »."
        )
    Streak.objects.filter(pk=streak.pk).update(contract=contract)
    streak.contract = contract
    if current_attempt(contract).signed:
        log(contract, f"Engagement ajouté : streak « {streak.name} ».")


def engagement_locked(streak: Streak) -> Contract | None:
    """Le contrat qui tient ce streak comme engagement signé et en cours, s'il y en a un."""
    contract = streak.contract
    if contract and terms_locked(contract) and status(contract) in (ACTIVE, TO_ASSESS):
        return contract
    return None


def check_streak_free(streak: Streak) -> None:
    """Empêche d'archiver ou de supprimer un streak qui est un engagement signé."""
    contract = engagement_locked(streak)
    if contract:
        raise ContractError(
            f"Ce streak est un engagement du contrat « {contract.title} » : retire-le "
            "d'abord depuis le contrat, par avenant."
        )


@transaction.atomic
def detach_streak(contract: Contract, streak: Streak, reason: str = "") -> None:
    """Retire un engagement. Sur un contrat signé et en cours, c'est un avenant."""
    if streak.contract_id != contract.id:
        raise ContractError("Ce streak n'est pas rattaché à ce contrat.")
    if engagement_locked(streak):
        if not reason.strip():
            raise ContractError(
                "Retirer un engagement d'un contrat signé est un avenant : écris le motif."
            )
        Amendment.objects.create(
            attempt=current_attempt(contract),
            reason=reason.strip(),
            changes=[
                {
                    "field": "streaks",
                    "label": FIELD_LABELS["streaks"],
                    "before": f"streak « {streak.name} »",
                    "after": "retiré",
                }
            ],
        )
        log(contract, f"Avenant (engagements) : streak « {streak.name} » retiré. {reason.strip()}")
    Streak.objects.filter(pk=streak.pk).update(contract=None)
    streak.contract = None


# --- Lecture : avancement et alertes du jour -------------------------------------------


def progress(contract: Contract, ref_day: date | None = None) -> dict:
    """Où en est la tentative en cours dans le temps et dans ses jalons."""
    ref_day = ref_day or today()
    attempt = current_attempt(contract)
    days_left = days_total = ratio = None
    if attempt.signed and attempt.start_date and attempt.end_date:
        days_total = (attempt.end_date - attempt.start_date).days + 1
        days_left = (attempt.end_date - ref_day).days
        elapsed = (ref_day - attempt.start_date).days + 1
        ratio = round(min(max(elapsed / days_total, 0), 1), 3)
    milestones = list(attempt.milestones.all())
    return {
        "days_left": days_left,
        "days_total": days_total,
        "time_ratio": ratio,
        "milestones_done": sum(1 for m in milestones if m.done_on),
        "milestones_total": len(milestones),
    }


def alerts(ref_day: date | None = None) -> list[dict]:
    """Ce que les contrats demandent aujourd'hui, pour la page Aujourd'hui.

    Types : `assess` (bilan à écrire), `decide` (relancer ou archiver), `deadline`
    (échéance dans la semaine), `milestone` (jalon dû sous trois jours ou dépassé),
    `review` (revue d'un atemporel arrivée à date). `days` est le nombre de jours
    jusqu'à la date concernée, négatif si elle est passée.
    """
    ref_day = ref_day or today()
    found: list[dict] = []
    contracts = Contract.objects.filter(archived_at__isnull=True).prefetch_related(
        "attempts__milestones"
    )
    for contract in contracts:
        attempt = current_attempt(contract)
        state = status(contract, ref_day)

        def add(kind: str, day: date | None, text: str = "", contract=contract) -> None:
            found.append(
                {
                    "contract_id": contract.id,
                    "title": contract.title,
                    "emoji": contract.emoji,
                    "kind": kind,
                    "date": day,
                    "days": (day - ref_day).days if day else None,
                    "text": text,
                }
            )

        if state == TO_ASSESS:
            add("assess", attempt.end_date)
        elif state == TO_DECIDE:
            add("decide", None)
        elif state == ACTIVE and contract.kind == Kind.TIMELESS:
            if contract.next_review and contract.next_review <= ref_day:
                add("review", contract.next_review)
        elif state == ACTIVE and (attempt.end_date - ref_day).days <= DEADLINE_ALERT_DAYS:
            add("deadline", attempt.end_date)
        if state in (ACTIVE, TO_ASSESS):
            limit = ref_day + timedelta(days=MILESTONE_ALERT_DAYS)
            for milestone in attempt.milestones.all():
                if not milestone.done_on and milestone.due_date and milestone.due_date <= limit:
                    add("milestone", milestone.due_date, milestone.title)
    order = {"assess": 0, "decide": 1, "review": 2, "milestone": 3, "deadline": 4}
    found.sort(key=lambda a: (order[a["kind"]], a["days"] if a["days"] is not None else 0))
    return found
