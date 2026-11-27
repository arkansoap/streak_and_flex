"""Schémas de l'API tâches."""

from datetime import date, datetime
from typing import Literal

from ninja import Field, Schema

from streaks.schemas import ContractRefOut


class TaskIn(Schema):
    title: str = Field(..., max_length=200)
    notes: str = ""
    contract_id: int | None = None
    important: bool | None = None
    urgent_flag: bool = False
    due_date: date | None = None
    send_to_google: bool = False


class TaskPatch(Schema):
    """Mise à jour partielle. `done` coche ou rouvre ; `due_date: null` retire la date."""

    title: str | None = Field(None, max_length=200)
    notes: str | None = None
    contract_id: int | None = None
    important: bool | None = None
    urgent_flag: bool | None = None
    due_date: date | None = None
    send_to_google: bool | None = None
    done: bool | None = None


class TaskOut(Schema):
    id: int
    title: str
    notes: str
    contract: ContractRefOut | None
    important: bool
    urgent_flag: bool
    urgent: bool
    quadrant: Literal["do", "plan", "quick", "later"]
    due_date: date | None
    days: int | None
    today: bool
    done: bool
    done_at: datetime | None
    send_to_google: bool
    in_google: bool
    needs_sync: bool
    created_at: datetime
