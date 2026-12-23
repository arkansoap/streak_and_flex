"""Schémas de l'API entraînement. `XxxIn` = corps attendu, `XxxOut` = réponse."""

from datetime import date as Date
from datetime import time as Time
from typing import Annotated, Literal

from ninja import Field, Schema

from streaks.schemas import ContractRefOut

from .models import Phase, Race, RaceKind, Result, Role, Sport, Usage

TrainableSport = Literal["swim", "bike", "run", "strength"]
CoreSport = Literal["swim", "bike", "run"]
Minutes = Annotated[int, Field(ge=0, le=1440)]


class FixedSlotIn(Schema):
    sport: TrainableSport
    label: str = Field("", max_length=80)
    minutes: int = Field(..., ge=10, le=600)
    time: Time | None = None
    hard: bool = False
    kind: Literal["", "easy", "quality", "long"] = ""
    content: Literal["club", "bank"] = "club"


class DayIn(Schema):
    """Temps disponible un jour. `limit` : séances au plus ce jour-là, vide s'il n'y en a pas."""

    minutes: Minutes
    limit: int | None = Field(None, ge=0, le=4)
    fixed: list[FixedSlotIn] = Field([], max_length=3)


class BriefIn(Schema):
    """
    Réponses de l'assistant. Sert à l'aperçu et à la création : mêmes réponses, mêmes dossards,
    même plan. `runs` : courses à pied visées une semaine de base. `with_maybe` : l'aperçu simule
    les dossards envisagés ; le plan créé, lui, ne suit que les dossards fermes.
    """

    title: str = Field("", max_length=120)
    goal: str = Field("", max_length=200)
    start: Date
    with_maybe: bool = False
    ref_10k: str = Field("", max_length=12)
    days: list[DayIn] = Field(..., min_length=7, max_length=7)
    rest_day: int = Field(0, ge=0, le=6)
    minutes: dict[CoreSport, Annotated[int, Field(ge=0, le=3000)]]
    emphasis: CoreSport | Literal[""] = ""
    strength: int = Field(0, ge=0, le=2)
    runs: int = Field(5, ge=3, le=6)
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
    goal: bool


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


class DraftMarkOut(Schema):
    """Un dossard pris en compte par l'aperçu."""

    date: Date
    name: str
    weight: Race.Weight
    main: bool


class PreviewOut(Schema):
    weeks: list[DraftWeekOut]
    checks: list[CheckOut]
    advice: list[str]
    marks: list[DraftMarkOut]


class BlockIn(Schema):
    """Un bloc de séance, à plat (voir `blocks.Block`). La cohérence est vérifiée par la banque."""

    kind: Literal["effort", "repeat", "exercise", "text", "group"] = "effort"
    sport: CoreSport | Literal[""] = ""
    zone: str = Field("", max_length=20)
    value: float = Field(0, ge=0, le=100_000)
    value_max: float | None = Field(None, ge=0, le=100_000)
    unit: Literal["s", "min", "m", "km", "reps"] = "min"
    reps: int = Field(1, ge=1, le=60)
    reps_max: int | None = Field(None, ge=1, le=60)
    sets: int = Field(1, ge=1, le=20)
    rest: float = Field(0, ge=0, le=10_000)
    rest_unit: Literal["s", "min", "m"] = "s"
    set_rest: float = Field(0, ge=0, le=60)
    name: str = Field("", max_length=80)
    note: str = Field("", max_length=2000)
    step: Literal["", "warmup", "recovery", "rest", "cooldown", "other"] = ""
    lap: bool = False
    target: Literal["", "pace", "hr", "power", "cadence", "feel", "none"] = ""
    cadence: int | None = Field(None, ge=20, le=200)
    cadence_max: int | None = Field(None, ge=20, le=200)
    stroke: Literal["", "free", "back", "breast", "fly", "im", "mixed", "any", "drill", "kick"] = ""
    equipment: Literal["", "none", "pull_buoy", "kickboard", "paddles", "fins", "snorkel"] = ""
    rest_mode: Literal["", "sendoff", "lap"] = ""
    exercise: str = Field("", max_length=80)
    weight: float | None = Field(None, gt=0, le=500)
    steps: list["BlockIn"] = Field(default_factory=list, max_length=30)


BlockIn.model_rebuild()


class WatchEndOut(Schema):
    """Fin d'une étape. `value` : secondes, mètres ou répétitions ; estimation pour `lap`."""

    kind: Literal["time", "distance", "reps", "lap", "sendoff"]
    value: float
    max: float | None
    text: str


class WatchTargetOut(Schema):
    """Cible. Allure en secondes par km (ou par 100 m), puissance en W, cadence en tr/min."""

    kind: Literal["none", "pace", "hr", "power", "cadence", "feel"]
    low: float | str | None
    high: float | str | None
    text: str


class WatchItemOut(Schema):
    """Une étape (`kind` = step) ou un groupe de répétitions (`kind` = repeat, avec `steps`)."""

    kind: Literal["step", "repeat"]
    text: str = ""
    times: int | None = None
    times_max: int | None = None
    steps: list["WatchItemOut"] = []
    type: str = ""
    sport: str = ""
    label: str = ""
    end: WatchEndOut | None = None
    target: WatchTargetOut | None = None
    target2: WatchTargetOut | None = None
    stroke: str = ""
    equipment: str = ""
    exercise: str = ""
    weight: float | None = None
    details: list[str] = []
    note: str = ""


WatchItemOut.model_rebuild()


class WatchOut(Schema):
    """La séance telle que la montre la verra, et ce qu'elle ne saura pas afficher."""

    steps: list[WatchItemOut]
    warnings: list[str]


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
    blocks: list[BlockIn]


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
    special: bool
    counts: dict[str, int]
    targets: dict[str, int]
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
    continuous: bool
    days_to_race: int | None
    archived: bool
    deletable: bool
    streak: StreakRefOut | None
    contract: ContractRefOut | None
    completion: CompletionOut


class PlanDetailOut(PlanOut):
    weeks: list[WeekOut]
    checks: list[CheckOut]


class SettingsIn(Schema):
    """Réglages d'un plan continu. S'appliquent aux semaines pas encore détaillées."""

    ref_10k: str = Field("", max_length=12)
    days: list[DayIn] = Field(..., min_length=7, max_length=7)
    rest_day: int = Field(0, ge=0, le=6)
    minutes: dict[CoreSport, Annotated[int, Field(ge=0, le=3000)]]
    emphasis: CoreSport | Literal[""] = ""
    strength: int = Field(0, ge=0, le=2)
    runs: int = Field(5, ge=3, le=6)
    trail: bool = False


class SettingsOut(SettingsIn):
    days: list[DayOut]
    notes: list[str] = []


class ConvertIn(Schema):
    """`restart` : nouvelles règles dès lundi prochain ; sinon les huit semaines prévues restent."""

    restart: bool = True


class ProposedSessionOut(Schema):
    """`kept` : validée ou retouchée, la nouvelle version la garde."""

    date: Date
    time: Time | None
    sport: Sport
    role: Role
    title: str
    content: str
    duration: int
    hard: bool
    kept: bool


class ProposedVersionOut(Schema):
    phase: Phase
    light: bool
    focus: str
    minutes: int
    sessions: list[ProposedSessionOut]


class ProposalOut(Schema):
    """Une semaine à mettre à jour. `signature` se renvoie telle quelle avec la décision."""

    number: int
    monday: Date
    signature: str
    reasons: list[str]
    warnings: list[str]
    current: ProposedVersionOut
    proposed: ProposedVersionOut


class ProposalsOut(Schema):
    proposals: list[ProposalOut]


class DecisionIn(Schema):
    monday: Date
    signature: str = Field(..., max_length=64)
    accept: bool


class DecisionsIn(Schema):
    choices: list[DecisionIn] = Field(..., min_length=1, max_length=12)


Weekday = Annotated[int, Field(ge=0, le=6)]


class SpecialIn(Schema):
    """
    Ce qui manque cette semaine : par sport, les jours (0 = lundi) où il est impossible, et le temps
    de chaque jour s'il change. `drop` : les séances à soi qu'on accepte de retirer.
    """

    out: dict[TrainableSport, list[Weekday]] = {}
    minutes: list[Minutes] | None = Field(None, min_length=7, max_length=7)
    drop: list[int] = Field([], max_length=30)


class SpecialApplyIn(SpecialIn):
    signature: str = Field(..., max_length=64)


class SpecialOut(Schema):
    """Les choix en place (vides si la semaine n'est pas à part) et le temps d'habitude."""

    monday: Date
    number: int | None
    active: bool
    out: dict[str, list[int]]
    minutes: list[int]
    usual: list[int]
    rest_day: int


class SpecialPreviewOut(Schema):
    """`conflicts` : séances à soi dont le sport manque ; à garder, ou à retirer avec `drop`."""

    signature: str
    conflicts: list[SessionOut]
    warnings: list[str]
    current: ProposedVersionOut
    proposed: ProposedVersionOut


class RefreshOut(SpecialPreviewOut):
    """`unchanged` : les réglages du moment donnent la même fin de semaine."""

    unchanged: bool


class RefreshIn(Schema):
    signature: str = Field(..., max_length=64)


class SeasonRaceOut(Schema):
    date: Date
    name: str
    weight: Race.Weight
    main: bool


class SeasonWeekOut(Schema):
    """Une semaine de la saison. `number` : seulement si elle est détaillée."""

    monday: Date
    number: int | None
    special: bool
    phase: Phase
    light: bool
    shock: bool
    focus: str
    minutes: int
    sessions: int
    races: list[SeasonRaceOut]


class SeasonOut(Schema):
    weeks: list[SeasonWeekOut]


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
    """`blocks` : la séance en étapes ; durée et texte s'en déduisent alors."""

    date: Date
    role: Role
    title: str = Field(..., max_length=120)
    content: str = ""
    duration: Minutes = 0
    hard: bool = False
    time: Time | None = None
    blocks: list[BlockIn] | None = None


class SessionPatch(Schema):
    """Mise à jour partielle : seuls les champs envoyés changent. `date` déplace."""

    date: Date | None = None
    role: Role | None = None
    title: str | None = Field(None, max_length=120)
    content: str | None = None
    duration: Minutes | None = None
    hard: bool | None = None
    time: Time | None = None
    blocks: list[BlockIn] | None = None


class SessionPreviewIn(Schema):
    role: Role
    blocks: list[BlockIn]


class SessionPreviewOut(Schema):
    """Ce que donneraient ces étapes dans le plan : durée, difficulté, texte, montre."""

    duration: int
    intensity: Literal["easy", "moderate", "hard"]
    lines: list[str]
    watch: WatchOut


class GarminExercisesOut(Schema):
    """Catalogue Garmin : `exercises` = [catégorie, exercice, nom français]."""

    categories: dict[str, str]
    exercises: list[tuple[str, str, str]]


class ResultIn(Schema):
    result: Result
    note: str | None = None


class TemplateIn(Schema):
    role: Role
    title: str = Field(..., max_length=120)
    blocks: list[BlockIn]
    phases: list[Phase] = []
    races: list[RaceKind] = []
    gear: list[str] = []
    usage: Usage = Usage.AUTO
    favorite: bool = False
    hard: bool | None = None


class TemplateOut(TemplateIn):
    """Une séance de la banque, avec ce qui se déduit de ses blocs."""

    key: str
    origin: bool
    edited: bool
    sport: Sport
    is_hard: bool
    intensity: Literal["easy", "moderate", "hard"]
    min_duration: int
    max_duration: int
    min_meters: int | None
    max_meters: int | None
    lines: list[str]
    watch: WatchOut


class TemplateFlags(Schema):
    usage: Usage | None = None
    favorite: bool | None = None


class TemplatesIn(Schema):
    templates: list[TemplateIn] = Field(..., min_length=1, max_length=60)


class ImportIn(Schema):
    text: str
    sport: TrainableSport | Literal[""] = ""
    per_line: bool = False


class ImportDraftOut(Schema):
    """Une séance lue dans un texte collé. `error` : pourquoi elle ne peut pas être enregistrée."""

    input: TemplateIn
    source: str
    unread: list[str]
    guessed: list[str]
    preview: TemplateOut | None
    error: str


class ZoneOut(Schema):
    key: str
    label: str
    feel: str


class BenchmarksIn(Schema):
    run_10k: str = Field("", max_length=12)
    swim_400: str = Field("", max_length=12)
    ftp: int | None = Field(None, ge=50, le=600)


class LibraryOut(Schema):
    templates: list[TemplateOut]
    gaps: list[str]
    zones: dict[str, list[ZoneOut]]
    gear: dict[str, str]
    benchmarks: BenchmarksIn


class SwapOptionOut(Schema):
    fits: bool
    template: TemplateOut


class SwapIn(Schema):
    """`key` vide : l'app propose une autre séance équivalente."""

    key: str | None = None


# --- Dossards ---------------------------------------------------------------------------


class RaceIn(Schema):
    """
    La fiche d'un dossard. Seuls les champs de sa discipline comptent : distance et D+ en trail
    et sur route, trois distances en triathlon (vides : celles du format), natation (m), course
    (km), D+ et sections en swimrun.
    """

    name: str = Field("", max_length=80)
    date: Date
    discipline: Race.Discipline
    status: Race.Status
    form: Race.Form | Literal[""] = ""
    distance_km: float | None = Field(None, gt=0, le=1000)
    elevation: int | None = Field(None, ge=0, le=60_000)
    swim_m: int | None = Field(None, gt=0, le=20_000)
    bike_km: float | None = Field(None, gt=0, le=1000)
    run_km: float | None = Field(None, gt=0, le=300)
    sections: int | None = Field(None, ge=1, le=100)
    goal: str = Field("", max_length=12)
    weight: Race.Weight | Literal[""] = ""
    weekend_minutes: int | None = Field(None, ge=60, le=1800)
    note: str = Field("", max_length=1000)


class RaceShown(RaceIn):
    """Un dossard et ce que le serveur en déduit. `weight` : imposé, `weight_used` : retenu."""

    label: str
    shape: str
    weight_auto: Race.Weight
    weight_used: Race.Weight
    reason: str
    ultra: bool
    incomplete: bool
    prep: str
    before: str
    after: str
    alerts: list[str]


class RaceOut(RaceShown):
    id: int
    days_left: int


class RacePreviewOut(RaceShown):
    """`conflict` : ne peut pas être principal. `same_day` : un autre dossard ce jour-là."""

    conflict: str
    same_day: str


class RaceFormOut(Schema):
    form: Race.Form
    label: str
    discipline: Race.Discipline
    distance_km: float | None
    swim_m: int | None
    bike_km: float | None
    run_km: float | None


class RacesOut(Schema):
    races: list[RaceOut]
    forms: list[RaceFormOut]
