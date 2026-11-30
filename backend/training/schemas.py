"""Schémas de l'API entraînement. `XxxIn` = corps attendu, `XxxOut` = réponse."""

from datetime import date as Date
from datetime import time as Time
from typing import Annotated, Literal

from ninja import Field, Schema

from streaks.schemas import ContractRefOut

from .models import Phase, RaceKind, Result, Role, Sport

TrainableSport = Literal["swim", "bike", "run", "strength"]
CoreSport = Literal["swim", "bike", "run"]
Minutes = Annotated[int, Field(ge=0, le=1440)]


class FixedSlotIn(Schema):
    sport: TrainableSport
    label: str = Field("", max_length=80)
    minutes: int = Field(..., ge=10, le=600)
    time: Time | None = None
    hard: bool = False


class DayIn(Schema):
    sessions: int = Field(..., ge=0, le=2)
    minutes: Minutes
    fixed: list[FixedSlotIn] = Field([], max_length=2)


class SideRaceIn(Schema):
    date: Date
    kind: RaceKind
    name: str = Field("", max_length=80)


class BriefIn(Schema):
    """Réponses de l'assistant. Sert à l'aperçu et à la création : mêmes réponses, même plan."""

    title: str = Field("", max_length=120)
    goal: str = Field("", max_length=200)
    start: Date
    weeks: int = Field(8, ge=1, le=60)
    race_kind: RaceKind | Literal[""] = ""
    race_date: Date | None = None
    race_name: str = Field("", max_length=80)
    goal_time: str = Field("", max_length=12)
    ref_10k: str = Field("", max_length=12)
    side_races: list[SideRaceIn] = Field([], max_length=12)
    days: list[DayIn] = Field(..., min_length=7, max_length=7)
    rest_day: int = Field(0, ge=0, le=6)
    minutes: dict[CoreSport, Annotated[int, Field(ge=0, le=3000)]]
    emphasis: CoreSport | Literal[""] = ""
    strength: int = Field(0, ge=0, le=2)
    trail: bool = False
    streak_id: int | None = None
    contract_id: int | None = None


class DayOut(DayIn):
    busy: list[str]


class BriefOut(BriefIn):
    days: list[DayOut]


class CheckOut(Schema):
    code: str
    ok: bool
    text: str
    weeks: list[int]


class DraftSessionOut(Schema):
    date: Date
    time: Time | None
    sport: Sport
    role: Role
    title: str
    content: str
    duration: int
    hard: bool


class DraftWeekOut(Schema):
    number: int
    monday: Date
    phase: Phase
    light: bool
    exempt: bool
    focus: str
    minutes: int
    sessions: list[DraftSessionOut]


class PreviewOut(Schema):
    weeks: list[DraftWeekOut]
    checks: list[CheckOut]
    advice: list[str]


class SessionOut(Schema):
    id: int
    date: Date
    planned_date: Date
    time: Time | None
    sport: Sport
    role: Role
    title: str
    content: str
    duration: int
    hard: bool
    race_kind: str
    result: Result
    note: str
    late: bool


class CompletionOut(Schema):
    due: int
    done: int
    full: int
    rate: float | None


class WeekOut(Schema):
    number: int
    monday: Date
    phase: Phase
    light: bool
    exempt: bool
    focus: str
    minutes: int
    counts: dict[str, int]
    missing: dict[str, int]
    completion: CompletionOut
    sessions: list[SessionOut]


class StreakRefOut(Schema):
    id: int
    name: str
    emoji: str
    full_label: str
    simplified_label: str
    minimum_label: str


class PlanOut(Schema):
    id: int
    title: str
    goal: str
    race_kind: str
    race_date: Date | None
    start_date: Date
    end_date: Date
    days_to_race: int | None
    archived: bool
    deletable: bool
    streak: StreakRefOut | None
    contract: ContractRefOut | None
    completion: CompletionOut


class PlanDetailOut(PlanOut):
    weeks: list[WeekOut]
    checks: list[CheckOut]


class CurrentOut(Schema):
    plan: PlanDetailOut | None


class TodayOut(Schema):
    plan: PlanOut | None
    week: int | None
    sessions: list[SessionOut]
    late: list[SessionOut]


class PlanPatch(Schema):
    title: str | None = Field(None, max_length=120)
    goal: str | None = Field(None, max_length=200)
    streak_id: int | None = None
    contract_id: int | None = None
    archived: bool | None = None


class SessionIn(Schema):
    date: Date
    role: Role
    title: str = Field(..., max_length=120)
    content: str = ""
    duration: Minutes = 0
    hard: bool = False
    time: Time | None = None


class SessionPatch(Schema):
    """Mise à jour partielle : seuls les champs envoyés changent. `date` déplace."""

    date: Date | None = None
    role: Role | None = None
    title: str | None = Field(None, max_length=120)
    content: str | None = None
    duration: Minutes | None = None
    hard: bool | None = None
    time: Time | None = None


class ResultIn(Schema):
    result: Result
    note: str | None = None


class TemplateIn(Schema):
    role: Role
    phases: list[Phase] = []
    title: str = Field(..., max_length=120)
    content: str = ""
    duration: int | None = Field(None, ge=10, le=600)


class TemplateOut(Schema):
    id: int | None
    role: Role
    phases: list[Phase]
    title: str
    content: str
    duration: int | None


class LibraryOut(Schema):
    mine: list[TemplateOut]
    builtin: list[TemplateOut]
