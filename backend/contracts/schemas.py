"""Schémas de l'API contrats. `XxxIn` = corps attendu, `XxxOut` = réponse."""

from datetime import date, datetime
from typing import Literal

from ninja import Field, Schema

from .models import Kind, Result


class ContractIn(Schema):
    kind: Kind
    title: str = Field(..., min_length=1, max_length=120)
    emoji: str = Field("", max_length=8)
    why: str = ""
    means: str = ""
    objective: str = ""
    level_base: str = ""
    level_ambitious: str = ""
    level_eldorado: str = ""
    reward: str = Field("", max_length=200)
    start_date: date | None = None
    end_date: date | None = None
    next_review: date | None = None
    parent_id: int | None = None


class ContractPatch(Schema):
    """Mise à jour partielle : seuls les champs envoyés changent (une date à `null` l'efface)."""

    kind: Kind | None = None
    title: str | None = Field(None, min_length=1, max_length=120)
    emoji: str | None = Field(None, max_length=8)
    why: str | None = None
    means: str | None = None
    objective: str | None = None
    level_base: str | None = None
    level_ambitious: str | None = None
    level_eldorado: str | None = None
    reward: str | None = Field(None, max_length=200)
    start_date: date | None = None
    end_date: date | None = None
    next_review: date | None = None


class SignIn(Schema):
    signature: str = Field(..., max_length=100)


class AmendIn(Schema):
    """Avenant : le motif, et seulement les termes qui changent."""

    reason: str
    objective: str | None = None
    level_base: str | None = None
    level_ambitious: str | None = None
    level_eldorado: str | None = None
    reward: str | None = Field(None, max_length=200)
    end_date: date | None = None


class AssessIn(Schema):
    result: Result
    text: str


class ArchiveIn(Schema):
    note: str = ""


class ReviewIn(Schema):
    next_review: date
    note: str = ""


class MilestoneIn(Schema):
    title: str = Field(..., max_length=200)
    due_date: date | None = None


class MilestonePatch(Schema):
    title: str | None = Field(None, max_length=200)
    due_date: date | None = None
    done: bool | None = None


class NoteIn(Schema):
    text: str
    day: date | None = None


class DetachIn(Schema):
    reason: str = ""


class RefOut(Schema):
    id: int
    title: str
    emoji: str


class FollowUpOut(RefOut):
    status: str


class ChangeOut(Schema):
    field: str
    label: str
    before: str
    after: str


class AmendmentOut(Schema):
    id: int
    reason: str
    changes: list[ChangeOut]
    created_at: datetime


class MilestoneOut(Schema):
    id: int
    title: str
    due_date: date | None
    done_on: date | None


class AttemptOut(Schema):
    id: int
    number: int
    objective: str
    level_base: str
    level_ambitious: str
    level_eldorado: str
    reward: str
    start_date: date | None
    end_date: date | None
    signed_at: datetime | None
    signature: str
    result: str
    assessment: str
    assessed_at: datetime | None
    amendments: list[AmendmentOut]
    milestones: list[MilestoneOut]


class StreakRefOut(Schema):
    id: int
    name: str
    emoji: str
    color: str
    period: str
    current_streak: int
    archived: bool


class ActionsOut(Schema):
    edit_terms: bool
    sign: bool
    amend: bool
    assess: bool
    relaunch: bool
    archive: bool
    unarchive: bool
    follow_up: bool
    review: bool
    delete: bool
    milestones: bool


class ContractOut(Schema):
    id: int
    kind: Kind
    title: str
    emoji: str
    why: str
    means: str
    parent: RefOut | None
    next_review: date | None
    archived: bool
    archive_note: str
    created_at: datetime
    status: Literal["draft", "active", "to_assess", "to_decide", "archived"]
    attempt: AttemptOut
    days_left: int | None
    days_total: int | None
    time_ratio: float | None
    milestones_done: int
    milestones_total: int
    streaks: list[StreakRefOut]
    actions: ActionsOut


class JournalOut(Schema):
    id: int
    date: date
    text: str
    automatic: bool
    created_at: datetime


class ContractDetailOut(ContractOut):
    attempts: list[AttemptOut]
    journal: list[JournalOut]
    follow_ups: list[FollowUpOut]


class AlertOut(Schema):
    contract_id: int
    title: str
    emoji: str
    kind: Literal["assess", "decide", "review", "milestone", "deadline"]
    date: date | None
    days: int | None
    text: str
