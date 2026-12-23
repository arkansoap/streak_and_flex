"""
Règles de la banque de séances.

- La banque réunit les séances d'origine (`catalog.py`) et celles de Thibault (`Template`).
- Une séance d'origine se modifie, se désactive et se rétablit ; elle ne se supprime pas.
- Une séance posée dans un plan est une copie : changer la banque ne touche aucun plan.
- Rien n'est bloqué par le matériel : c'est une étiquette.
"""

from __future__ import annotations

from dataclasses import replace

from django.db import transaction

from . import blocks as blocks_lib
from . import catalog, importer, library, steps
from .blocks import Block, BlockError, Entry, References
from .models import ROLE_SPORT, Benchmarks, Phase, RaceKind, Role, Template, Usage

USABLE_PHASES = (Phase.BASE, Phase.DEVELOP, Phase.SPECIFIC, Phase.TAPER)
BANK_ROLES = [r for r in Role if r not in (Role.RACE, Role.RECOVERY)]
GEAR = {
    "track": "Piste",
    "hill": "Côte ou bosse",
    "trainer": "Home trainer",
    "power": "Capteur de puissance",
    "pull": "Pull-buoy",
    "paddles": "Plaquettes",
    "board": "Planche",
    "fins": "Palmes",
    "open_water": "Eau libre",
    "wetsuit": "Combinaison",
    "band": "Élastique",
    "weights": "Charges",
}


class BankError(Exception):
    """Règle de la banque violée ; l'API la rend en 400 avec le message tel quel."""


class UnknownTemplate(Exception):
    """Clé qui ne correspond à aucune séance ; l'API la rend en 404."""


# --- Lecture --------------------------------------------------------------------------


def _own_entry(row: Template) -> Entry:
    return Entry(
        key=f"m{row.pk}",
        role=row.role,
        title=row.title,
        blocks=[Block.of(b) for b in row.blocks],
        phases=row.phases,
        races=row.races,
        gear=row.gear,
        usage=row.usage,
        favorite=row.favorite,
        hard=row.hard,
    )


def _origin_entry(entry: Entry, row: Template | None) -> Entry:
    if row is None:
        return entry
    if row.edited:
        return replace(_own_entry(row), key=entry.key)
    return replace(entry, usage=row.usage, favorite=row.favorite)


def entries() -> list[Entry]:
    """Toute la banque, réglages appliqués, dans un ordre stable."""
    rows = list(Template.objects.all())
    touched = {row.origin: row for row in rows if row.origin}
    origin = [_origin_entry(e, touched.get(e.key)) for e in catalog.ENTRIES]
    return origin + [_own_entry(row) for row in sorted(rows, key=lambda r: r.pk) if not row.origin]


def find(key: str) -> Entry:
    entry = next((e for e in entries() if e.key == key), None)
    if entry is None:
        raise UnknownTemplate
    return entry


def describe(entry: Entry, refs: References) -> dict:
    """Une séance telle que l'interface l'affiche : ses blocs et tout ce qui s'en déduit."""
    low, high = entry.bounds(refs)
    swim = entry.role == Role.SWIM
    return {
        "key": entry.key,
        "origin": entry.key in catalog.BY_KEY,
        "edited": entry.key in catalog.BY_KEY
        and replace(entry, usage="auto", favorite=False)
        != replace(catalog.BY_KEY[entry.key], usage="auto", favorite=False),
        "role": entry.role,
        "sport": ROLE_SPORT[entry.role],
        "title": entry.title,
        "blocks": [b.to_dict() for b in entry.blocks],
        "phases": entry.phases,
        "races": entry.races,
        "gear": entry.gear,
        "usage": entry.usage,
        "favorite": entry.favorite,
        "hard": entry.hard,
        "is_hard": entry.is_hard,
        "intensity": blocks_lib.intensity(entry.blocks, entry.role),
        "min_duration": low,
        "max_duration": high,
        "min_meters": blocks_lib.swim_meters(entry.blocks, 0) if swim else None,
        "max_meters": blocks_lib.swim_meters(entry.blocks, 1) if swim else None,
        "lines": blocks_lib.lines(entry.blocks, entry.role, refs),
        "watch": steps.watch(entry.blocks, entry.role, refs),
    }


def gaps(items: list[Entry]) -> list[str]:
    """Types de séance que plus rien ne remplit, phase par phase."""
    notes = []
    for role in BANK_ROLES:
        missing = [
            phase.label
            for phase in USABLE_PHASES
            if not any(
                e.role == role and e.usage == Usage.AUTO and (not e.phases or phase in e.phases)
                for e in items
            )
        ]
        if missing:
            notes.append(
                f"{role.label} : aucune séance en phase {', '.join(missing)}. Les plans y "
                "poseront une séance de base."
            )
    return notes


def zones_out() -> dict[str, list[dict]]:
    return {
        sport: [{"key": k, "label": z.label, "feel": z.feel} for k, z in zones.items()]
        for sport, zones in blocks_lib.ZONES.items()
    }


# --- Écriture -------------------------------------------------------------------------


def build_entry(data: dict, key: str = "") -> Entry:
    """Une séance vérifiée à partir des champs de l'API. Lève `BankError`."""
    title = data["title"].strip()
    if not title:
        raise BankError("Une séance a un titre.")
    if data["role"] not in BANK_ROLES:
        raise BankError("Ce type de séance ne se met pas dans la banque.")
    items = [Block.of(b) for b in data["blocks"]]
    try:
        blocks_lib.check(items, data["role"])
    except BlockError as exc:
        raise BankError(str(exc)) from exc
    unknown = [g for g in data["gear"] if g not in GEAR]
    if unknown:
        raise BankError(f"Matériel inconnu : {unknown[0]}.")
    return Entry(
        key=key,
        role=Role(data["role"]),
        title=title,
        blocks=items,
        phases=[p for p in USABLE_PHASES if p in data["phases"]],
        races=[r for r in RaceKind if r in data["races"]],
        gear=[g for g in GEAR if g in data["gear"]],
        usage=data["usage"],
        favorite=data["favorite"],
        hard=data["hard"],
    )


def _write(row: Template, entry: Entry) -> Entry:
    for name in ("role", "title", "phases", "races", "gear", "usage", "favorite", "hard"):
        setattr(row, name, getattr(entry, name))
    row.blocks = [b.to_dict() for b in entry.blocks]
    row.save()
    return entry if row.origin else replace(entry, key=f"m{row.pk}")


def _row(key: str) -> Template:
    """La ligne d'une séance ; pour une séance d'origine, créée à son premier réglage."""
    if key in catalog.BY_KEY:
        row = Template.objects.filter(origin=key).first()
        return row or Template(origin=key)
    number = key[1:] if key.startswith("m") and key[1:].isdigit() else "0"
    row = Template.objects.filter(pk=number, origin="").first()
    if row is None:
        raise UnknownTemplate
    return row


def create(data: dict) -> Entry:
    return _write(Template(), build_entry(data))


@transaction.atomic
def create_many(items: list[dict]) -> list[Entry]:
    """Tout ou rien : une séance refusée n'en laisse pas d'autres à moitié importées."""
    created = []
    for data in items:
        try:
            created.append(create(data))
        except BankError as exc:
            raise BankError(f"« {data['title'].strip() or 'Sans titre'} » : {exc}") from exc
    return created


def update(key: str, data: dict) -> Entry:
    row = _row(key)
    row.edited = bool(row.origin)
    return _write(row, build_entry(data, key))


def set_flags(key: str, usage: str | None = None, favorite: bool | None = None) -> Entry:
    """Usage et favori, sans toucher au contenu : celui d'origine reste suivi."""
    current = find(key)
    row = _row(key)
    changed = replace(
        current,
        usage=current.usage if usage is None else usage,
        favorite=current.favorite if favorite is None else favorite,
    )
    return _write(row, changed)


def remove(key: str) -> None:
    """Supprime une séance à soi, ou rétablit une séance d'origine (contenu et réglages)."""
    row = _row(key)
    if row.pk:
        row.delete()


# --- Import ---------------------------------------------------------------------------


def read_text(text: str, sport: str, per_line: bool, refs: References) -> list[dict]:
    """Ce que l'import a compris, séance par séance. N'écrit rien."""
    if len(text) > importer.MAX_TEXT:
        raise BankError("Texte trop long : importe-le en plusieurs fois.")
    parts = importer.split_sessions(text, per_line)
    if not parts:
        raise BankError("Colle au moins une séance.")
    if len(parts) > importer.MAX_SESSIONS:
        raise BankError(
            f"{len(parts)} séances d'un coup : {importer.MAX_SESSIONS} au plus par import."
        )
    return [_draft_out(importer.read_session(part, sport), part, refs) for part in parts]


def _draft_out(draft: importer.Draft, source: str, refs: References) -> dict:
    data = {
        "title": draft.title,
        "role": draft.role,
        "blocks": [b.to_dict() for b in draft.blocks],
        "phases": [],
        "races": [],
        "gear": [],
        "usage": Usage.AUTO,
        "favorite": False,
        "hard": None,
    }
    out = {"input": data, "source": source, "unread": draft.unread, "guessed": draft.guessed}
    try:
        return out | {"preview": describe(build_entry(data), refs), "error": ""}
    except BankError as exc:
        return out | {"preview": None, "error": str(exc)}


# --- Repères --------------------------------------------------------------------------


def benchmarks() -> Benchmarks:
    return Benchmarks.objects.filter(pk=1).first() or Benchmarks(pk=1)


def benchmarks_out() -> dict:
    row = benchmarks()
    return {
        "run_10k": library.clock(row.run_10k),
        "swim_400": library.clock(row.swim_400),
        "ftp": row.ftp,
    }


def save_benchmarks(data: dict) -> None:
    row = benchmarks()
    try:
        row.run_10k = library.parse_time(data["run_10k"], 10)
        row.swim_400 = library.parse_swim_400(data["swim_400"])
    except library.TimeError as exc:
        raise BankError(str(exc)) from exc
    row.ftp = data["ftp"]
    row.save()


def references() -> References:
    """Repères courants, hors de tout plan : pour l'affichage de la banque."""
    row = benchmarks()
    return References(run_10k=row.run_10k, swim_400=row.swim_400, ftp=row.ftp)
