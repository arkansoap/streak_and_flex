"""
Import par collage : d'un texte à des séances en blocs.

Lit les notations courantes (`3x10' seuil R=2'`, `8 à 12 x 100m R=20s`, `2x(10x30"/30")`,
`20' EF + 3x3 km AS42 (R=3') + 10' RC`). Ce qui n'est pas compris n'est jamais perdu ni deviné :
cela devient un bloc de texte, signalé dans l'aperçu. Rien n'est enregistré ici.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field, replace

from .blocks import ZONES, Block, Kind, amount_text, block_minutes, intensity
from .models import ROLE_SPORT, Role, Sport
from .steps import garmin_ready

MAX_TEXT = 20_000
MAX_SESSIONS = 60

NUM = r"\d+(?:[.,]\d+)?"
REST_WORD = r"(?:r[ée]cup(?:[ée]ration)?|repos|rec|r)"
RANGE = r"\s*(?:à|a|-|–)\s*"

# Mot → intensité, du plus précis au plus vague : le premier trouvé l'emporte.
WORDS: dict[str, list[tuple[str, str]]] = {
    Sport.RUN: [
        (r"\bas\s?42\b|\bam\b|allure (?:marathon|42)|\bmarathon\b", "marathon"),
        (r"\bas\s?21\b|allure semi|\bsemi\b", "half"),
        (r"\bas\s?10\b|allure 10(?: ?km)?\b|\b10 ?km\b", "10k"),
        (r"allure (?:course|sp[ée]cifique|objectif)", "race"),
        (r"\bvma\b|\bpma\b", "vma"),
        (r"\bseuil\b|\bsv2\b|\btempo\b|\bsoutenue?s?\b", "threshold"),
        (r"lignes? droites?|\bligne\b", "stride"),
        (r"c[ôo]tes?\b|mont[ée]es?\b", "hill"),
        (r"\bdescentes?\b", "descent"),
        (r"\bvives?\b|\bvite\b|\brapides?\b", "10k"),
    ],
    Sport.BIKE: [
        (r"\bpma\b|\bvo2", "vo2"),
        (r"\bseuil\b|\bsv2\b|\bftp\b", "threshold"),
        (r"sweet ?spot|\btempo\b|\bi3\b", "tempo"),
        (r"\bforce\b", "force"),
        (r"v[ée]locit[ée]|\bcadence\b", "spin"),
        (r"\bsprints?\b", "sprint"),
        (r"allure (?:course|sp[ée]cifique)", "race"),
        (r"\bendurance\b|\bef\b|\bi2\b|\bz2\b", "endurance"),
    ],
    Sport.SWIM: [
        (r"[ée]duc\w*|technique|rattrap\w*|poings", "drill"),
        (r"battements?|\bplanche\b", "kick"),
        (r"\bpull\w*|plaq\w*", "pull"),
        (r"\bcss\b|\bseuil\b|soutenu", "threshold"),
        (r"\bsprints?\b|\bmax\b|[àa] fond", "sprint"),
        (r"\bvite\b|\brapides?\b|\bvma\b", "fast"),
        (r"\bendurance\b|r[ée]guli\w*|\bsteady\b|\baisance\b", "steady"),
    ],
}
EASY = (
    r"\bef\b|endurance|footing|souple|facile|[ée]ch(?:auff\w*)?\b|\brc\b|retour au calme|"
    r"\bcalme\b|r[ée]cup\w*|\blent\w*|\btrot\w*"
)
SPORT_WORDS = [
    (Sport.SWIM, r"natation|\bnage|\bswim|piscine|\bnat\b|\bcrawl\b"),
    (Sport.BIKE, r"v[ée]lo\b|\bht\b|home ?trainer|\bbike|cyclisme|\bpma\b|\bftp\b"),
    (Sport.STRENGTH, r"renfo|muscu|gainage|\bppg\b|\bsquats?\b|\bpompes?\b|\bfentes?\b"),
    (
        Sport.RUN,
        r"\bcap\b|course|footing|sortie longue|\bsl\b|\bvma\b|\bas ?(?:10|21|42)\b|fartlek",
    ),
]
EASY_ZONE = {Sport.RUN: "easy", Sport.BIKE: "easy", Sport.SWIM: "easy"}
# Intensité d'un effort nu, sans mot : simple bloc, puis répétitions.
PLAIN_ZONE = {Sport.RUN: "easy", Sport.BIKE: "endurance", Sport.SWIM: "easy"}
REPEAT_ZONE = {Sport.RUN: "10k", Sport.BIKE: "threshold", Sport.SWIM: "steady"}


@dataclass
class Draft:
    """Une séance lue. `unread` : ce qui est resté en texte ; `guessed` : intensités supposées."""

    title: str
    role: str
    blocks: list[Block] = field(default_factory=list)
    unread: list[str] = field(default_factory=list)
    guessed: list[str] = field(default_factory=list)


def split_sessions(text: str, per_line: bool) -> list[str]:
    """Une séance par ligne, ou des séances séparées par une ligne vide."""
    text = text.replace("\r", "")
    parts = text.split("\n") if per_line else re.split(r"\n\s*\n", text)
    return [p.strip() for p in parts if p.strip()]


def read(text: str, sport: str = "", per_line: bool = False) -> list[Draft]:
    return [read_session(part, sport) for part in split_sessions(text, per_line)[:MAX_SESSIONS]]


def read_session(text: str, sport: str = "") -> Draft:
    title, body = _title(text)
    sport = sport or _sport(text)
    draft = Draft(title=title, role=Role.RUN_QUALITY)
    for part in _parts(body):
        blocks, guessed = _read_part(part, sport)
        draft.blocks += blocks
        if any(b.kind == Kind.TEXT for b in blocks):
            draft.unread.append(part)
        elif guessed:
            draft.guessed.append(part)
    draft.role = _role(draft.blocks, sport, text)
    draft.blocks = garmin_ready(draft.blocks, draft.role)
    draft.title = (title or _default_title(draft, text))[:120]
    return draft


def normalize(text: str) -> str:
    """Une seule écriture pour les apostrophes, les guillemets et le signe multiplier."""
    text = re.sub(r"['’′]{2}|[’′]{2}", '"', text)
    table = str.maketrans({"’": "'", "′": "'", "″": '"', "”": '"', "“": '"', "×": "x", "*": "x"})
    return text.translate(table).replace(" ", " ").replace(" ", " ")


def _title(text: str) -> tuple[str, str]:
    """Titre et corps. Une première ligne sans effort chiffré, ou un début suivi de « : »."""
    text = re.sub(r"^\s*[-•–]\s+", "", text)
    first, _, rest = text.partition("\n")
    if rest.strip() and not re.search(rf"{NUM}\s*(?:'|\"|x|×|m\b|km|min|h|s\b)", normalize(first)):
        return first.strip(" :-*#"), rest
    match = re.match(r"^([^:\n\d]{3,80}?)\s*:\s+(?=\S)", text)
    # « Récup : 2' » et « Squats : 3x15 » sont des blocs, pas des titres.
    if match and not re.match(rf"(?i){REST_WORD}\s*$", match[1]) and not _exercise_head(text):
        return match[1].strip(" -*#"), text[match.end() :]
    return "", text


def _exercise_head(text: str) -> bool:
    first = text.partition("\n")[0]
    return bool(re.match(rf"(?i)^[^:\d]+:\s*\d+\s*[x×]\s*{NUM}\s*(?:$|r\b|reps?)", first))


def _sport(text: str) -> str:
    """Le sport dont le premier mot apparaît le plus tôt ; à pied si aucun."""
    found = []
    for sport, words in SPORT_WORDS:
        match = re.search(words, text, re.IGNORECASE)
        if match:
            found.append((match.start(), sport))
    if found:
        return min(found)[1]
    # « 8x100 » sans unité ne s'écrit qu'en natation.
    bare = re.search(r"(?i)\d\s*x\s*(?:25|50|100|200|300|400|500)\b(?!\s*(?:m|km|'|\"))", text)
    return Sport.SWIM if bare else Sport.RUN


def _parts(body: str) -> list[str]:
    """
    Découpe en blocs sur les retours à la ligne, « + », « ; », « puis » et les virgules, hors
    parenthèses. Une virgule suivie d'une récupération ou entre deux chiffres ne coupe pas.
    """
    body = normalize(body)
    parts, depth, current, i = [], 0, "", 0
    while i < len(body):
        char = body[i]
        depth += (char == "(") - (char == ")")
        cut = 0
        if char == "\n":
            cut, depth = 1, 0
        elif depth <= 0:
            if char in "+;":
                cut = 1
            elif char == "," and not (
                re.match(r",\d", body[i:]) or re.match(rf"(?i),\s*{REST_WORD}\b", body[i:])
            ):
                cut = 1
            else:
                word = re.match(r"(?i)\s(?:puis|suivie?s? de)\s", body[i:])
                cut = word.end() if word else 0
        if cut:
            parts.append(current)
            current, i = "", i + cut
        else:
            current, i = current + char, i + 1
    parts.append(current)
    cleaned = [re.sub(r"^\s*(?:[-•–]\s*)", "", p).strip(" .\t") for p in parts]
    return [p for p in cleaned if p]


# --- Un bloc --------------------------------------------------------------------------


def _number(text: str) -> float:
    return float(text.replace(",", "."))


AMOUNT_PATTERN = rf"""
    (?P<h>\d+)\s*h\s*(?P<hm>\d{{2}})?(?:\s*min)?\b
    | (?P<mm>\d+)\s*(?:'|min|mn)\s*(?P<ss>[0-5]\d)(?!\d)\s*"?
    | (?P<min>{NUM})\s*(?:'|minutes?\b|min\b|mn\b)
    | (?P<s>{NUM})\s*(?:"|secondes?\b|sec\b|s\b)
    | (?P<km>{NUM})\s*(?:km|kms)\b
    | (?P<m>{NUM})\s*(?:m[èe]tres?\b|m\b)
"""
AMOUNT = re.compile(f"(?ix){AMOUNT_PATTERN}")
# « départ 2'00 » : un départ fixe (la répétition repart toutes les 2'00, récupération comprise).
START = re.compile(rf"(?ix)[,\s]*\bd[ée]parts?\s+(?:toutes\s+les\s+|les\s+)?(?:{AMOUNT_PATTERN})")


def _amount(match: re.Match) -> tuple[float, str]:
    got = match.groupdict()
    if got["h"]:
        return int(got["h"]) * 60 + int(got["hm"] or 0), "min"
    if got["mm"]:
        return int(got["mm"]) + int(got["ss"]) / 60, "min"
    for unit in ("min", "s", "km", "m"):
        if got[unit]:
            return _number(got[unit]), unit
    raise AssertionError("motif AMOUNT sans groupe")


def _first_amount(text: str, sport: str) -> tuple[float, float | None, str, int, int] | None:
    """(valeur, maximum, unité, début, fin) du premier effort chiffré, fourchette comprise."""
    match = AMOUNT.search(text)
    if match is None:
        # En natation, « 8x100 » et « 400 souple » se comprennent en mètres.
        bare = re.search(r"(?<![\d.,])(\d{2,4})(?![\d%.,])", text) if sport == Sport.SWIM else None
        if bare is None:
            return None
        return float(bare[1]), None, "m", bare.start(), bare.end()
    value, unit = _amount(match)
    before = re.search(rf"({NUM})\s*['\"]?{RANGE}$", text[: match.start()])
    if before:
        low = _number(before[1])
        if low < value:
            return low, value, unit, before.start(), match.end()
    return value, None, unit, match.start(), match.end()


def _take_rest(text: str, sport: str) -> tuple[str, float, str]:
    """Retire la récupération du texte : (reste, valeur, unité)."""
    pattern = re.compile(rf"(?i)[(,\s]*\b{REST_WORD}\s*[:=]?\s*(?:de\s+)?(?=\d)")
    match = pattern.search(text)
    if match is None:
        return text, 0, "s"
    found = AMOUNT.match(text, match.end())
    if found is None:
        bare = re.compile(r"\d+").match(text, match.end())
        if bare is None:
            return text, 0, "s"
        # « r15 » : des secondes, sauf petite valeur à pied ou à vélo (« r2 » = 2 min).
        value = float(bare[0])
        unit = "min" if value <= 5 and sport != Sport.SWIM else "s"
        end = bare.end()
    else:
        (value, unit), end = _amount(found), found.end()
        if unit == "km":
            value, unit = value * 1000, "m"
    # « R=2' trot » : le mot décrit la récupération, pas l'intensité de l'effort.
    manner = re.match(
        r"(?i)\s*(?:de\s+|en\s+)?(?:trot\w*|souples?|marche\w*|marchant)\b", text[end:]
    )
    end += manner.end() if manner else 0
    before, after = text[: match.start()], text[end:]
    if match[0].lstrip(" ,").startswith("("):
        # Parenthèse ouverte par la récupération : on garde ce qu'elle contenait d'autre.
        after = after.replace(")", "", 1)
    return f"{before} {after}".strip(), value, unit


def _zone(text: str, sport: str, repeat: bool) -> tuple[str, bool]:
    """(intensité, supposée ?)"""
    for pattern, zone in WORDS[sport]:
        if re.search(pattern, text, re.IGNORECASE):
            return zone, False
    if re.search(EASY, text, re.IGNORECASE):
        if sport == Sport.BIKE and re.search(r"(?i)\bef\b|endurance", text):
            return "endurance", False
        return EASY_ZONE[sport], False
    return (REPEAT_ZONE if repeat else PLAIN_ZONE)[sport], True


def _read_part(part: str, sport: str) -> tuple[list[Block], bool]:
    """Les blocs d'une partie. « 1h45 dont 2x20' » en donne deux : le reste, puis le contenu."""
    outer, word, inner = re.sub(r"(?i)\s+dont\s+", "\0", part, count=1).partition("\0")
    if not word or sport == Sport.STRENGTH:
        block, guessed = _block(part, sport)
        return [block], guessed
    whole, _ = _block(outer, sport)
    block, guessed = _block(inner, sport)
    if whole.kind != Kind.EFFORT or whole.unit != "min" or whole.value_max or block.sport:
        return [_text(part)], False
    if block.kind not in (Kind.EFFORT, Kind.REPEAT) or block.value_max or block.reps_max:
        return [_text(part)], False
    left = round(whole.value - block_minutes(block, sport))
    if left <= 0:
        return [_text(part)], False
    return [replace(whole, value=left), block], guessed


def _block(part: str, sport: str) -> tuple[Block, bool]:
    """Le bloc lu, et si son intensité est supposée."""
    block = None
    if sport == Sport.STRENGTH:
        block = _exercise(part)
        return (block, False) if block else (_text(part), False)
    swap = next((s for s in _own_sport(part) if s != sport), "")
    own = swap or sport
    if own == Sport.STRENGTH:
        return _text(part), False
    found = _repeat(part, own) or _effort(part, own)
    if found is None:
        return _text(part), False
    block, guessed = found
    if swap:
        block = replace(block, sport=swap)
    return block, guessed


def _own_sport(part: str) -> list[str]:
    """Sport nommé par le bloc lui-même : c'est ainsi que se lit un enchaînement."""
    named = [
        (Sport.BIKE, r"(?i)\bde v[ée]lo\b|\b[àa] v[ée]lo\b|^v[ée]lo\b"),
        (Sport.RUN, r"(?i)\bde cap\b|^cap\b|course [àa] pied|[àa] pied\b|\bde course\b"),
        (Sport.SWIM, r"(?i)\bde natation\b|\bde nage\b"),
    ]
    return [sport for sport, words in named if re.search(words, part)]


def _text(part: str) -> Block:
    """Le texte tel quel ; s'il annonce une seule durée, elle compte."""
    found = [m for m in AMOUNT.finditer(part)]
    value = 0.0
    if len(found) == 1:
        amount, unit = _amount(found[0])
        value = amount if unit == "min" else 0.0
    return Block(Kind.TEXT, value=value, note=part)


COUNT = rf"(?P<low>\d{{1,2}})(?:{RANGE}(?P<high>\d{{1,2}}))?\s*(?:x|fois)\s*"
SETS = r"(?:(?P<sets>\d{1,2})\s*(?:x\s*\(?|s[ée]ries?\s+(?:de\s+)?\(?)\s*)?"


def _repeat(part: str, sport: str) -> tuple[Block, bool] | None:
    match = re.search(rf"(?i)(?<![\d.,]){SETS}{COUNT}(?=\d)", part)
    if match is None:
        return None
    if match["sets"] and _first_amount(part[match.end() :], sport) is None:
        match = re.search(rf"(?i)(?<![\d.,]){COUNT}(?=\d)", part)
        assert match is not None
    sets = int(match.groupdict().get("sets") or 1)
    body = part[match.end() :]
    set_rest = 0.0
    if sets > 1:
        # Après la parenthèse fermée, la récupération est celle entre les séries.
        inner, closed, outer = body.partition(")")
        if closed and "(" not in inner:
            outer, value, unit = _take_rest(outer, sport)
            set_rest = {"min": value, "s": value / 60}.get(unit, 0.0)
            body = f"{inner} {outer}"
    start = START.search(body)
    if start:
        body = body[: start.start()] + body[start.end() :]
    body, rest, rest_unit = _take_rest(body, sport)
    if sets > 1 and not set_rest:
        body, value, unit = _take_rest(body, sport)
        set_rest = {"min": value, "s": value / 60}.get(unit, 0.0)
    amount = _first_amount(body, sport)
    if amount is None or body[: amount[3]].strip():
        return None
    value, high, unit, _, end = amount
    tail = body[end:]
    # « 30"/30" » : effort / récupération.
    slash = re.match(r"\s*/\s*", tail)
    if slash and not rest:
        found = AMOUNT.match(tail, slash.end())
        if found:
            rest, rest_unit = _amount(found)
            tail = tail[found.end() :]
    if rest_unit == "km":
        rest, rest_unit = rest * 1000, "m"
    around = f"{part[: match.start()]} {tail}"
    zone, guessed = _zone(around, sport, True)
    note = _note(around, sport, zone)
    if AMOUNT.search(note):
        return None
    rest_mode = ""
    if start:
        cycle, cycle_unit = _amount(start)
        if cycle_unit in ("min", "s") and not rest:
            rest, rest_unit, rest_mode = cycle, cycle_unit, "sendoff"
        else:
            note = f"{note}, {start[0].strip(' ,')}".strip(" ,")
    low, top = int(match["low"]), int(match["high"] or 0)
    if low < 1 or low > 60 or top > 60 or sets > 20:
        return None
    return (
        Block(
            Kind.REPEAT,
            zone=zone,
            value=value,
            value_max=high,
            unit=unit,
            reps=low,
            reps_max=top if top > low else None,
            sets=sets,
            rest=rest,
            rest_unit=rest_unit,
            set_rest=set_rest,
            note=note,
            rest_mode=rest_mode,
        ),
        guessed,
    )


def _effort(part: str, sport: str) -> tuple[Block, bool] | None:
    """Un effort continu. Deux efforts chiffrés dans un bloc : on ne devine pas, il reste texte."""
    amount = _first_amount(part, sport)
    if amount is None:
        return None
    value, high, unit, start, end = amount
    if value <= 0 or re.search(rf"(?i)\d\s*(?:x|fois)\s*{NUM}", part):
        return None
    around = f"{part[:start]} {part[end:]}"
    zone, guessed = _zone(around, sport, False)
    note = _note(around, sport, zone)
    if AMOUNT.search(note):
        return None
    return (
        Block(
            Kind.EFFORT,
            zone=zone,
            value=value,
            value_max=high,
            unit=unit,
            note=note,
        ),
        guessed,
    )


def _exercise(part: str) -> Block | None:
    """`Squats 3x15`, `3 x 15 squats`, `Planche : 3 x 45s R=30s`."""
    part, rest, rest_unit = _take_rest(part, Sport.STRENGTH)
    match = re.search(
        rf"(?i){COUNT}(?P<value>{NUM})\s*(?P<unit>'|\"|s\b|sec\b|min\b|reps?\b)?", part
    )
    if match is None:
        return None
    name = f"{part[: match.start()]} {part[match.end() :]}".strip(" :-,.()")
    name = re.sub(r"\s+", " ", re.sub(r"^(?:de|d')\s*", "", name))
    if not name:
        return None
    raw = (match["unit"] or "").lower()
    unit = "s" if raw in ('"', "s", "sec") else "min" if raw in ("'", "min") else "reps"
    low, top = int(match["low"]), int(match["high"] or 0)
    return Block(
        Kind.EXERCISE,
        name=name[:1].upper() + name[1:],
        value=_number(match["value"]),
        unit=unit,
        reps=max(1, low),
        reps_max=top if top > low else None,
        rest=rest,
        rest_unit=rest_unit if rest_unit != "m" else "s",
    )


def _note(text: str, sport: str, zone: str) -> str:
    """Ce que l'intensité retenue ne dit pas déjà : « sur piste », « cadence 60 »."""
    patterns = [pattern for pattern, key in WORDS[sport] if key == zone]
    if zone == "drill":
        patterns = [r"[ée]duc\w*|technique"]
    if zone == "kick":
        patterns = [r"battements?"]
    rest = text
    for pattern in [*patterns, EASY, r"sortie longue|\bsl\b|\blong(?:ue)?\b"]:
        rest = re.sub(pattern, " ", rest, flags=re.IGNORECASE)
    rest = re.sub(
        r"(?i)\b(?:à|a|de|en|au|du|la|le|les|allure|course|natation|v[ée]lo|cap|[àa] pied|nage"
        r"|crawl|fois|avec)\b|\bd'|\(\s*\)|[:=/]",
        " ",
        rest,
    )
    rest = re.sub(r"\(\s*\)", " ", rest)
    if rest.count("(") != rest.count(")"):
        rest = rest.replace("(", " ").replace(")", " ")
    return re.sub(r"\s+", " ", rest).strip(" ,.-'\"")


def _role(blocks: list[Block], sport: str, text: str) -> str:
    """Le type de séance, d'après le sport, la difficulté et la durée."""
    if sport == Sport.STRENGTH:
        return Role.STRENGTH
    if sport == Sport.SWIM:
        return Role.SWIM
    long = re.search(r"(?i)sortie longue|\bsl\b|\blong(?:ue)?\b", text)
    minutes = sum(b.value for b in blocks if b.kind == Kind.EFFORT and b.unit == "min")
    role = Role.RUN_QUALITY if sport == Sport.RUN else Role.BIKE_QUALITY
    level = intensity([b for b in blocks if _valid(b, ROLE_SPORT[role])], role)
    if sport == Sport.RUN:
        if long or minutes >= 90:
            return Role.RUN_LONG
        return Role.RUN_EASY if level == "easy" else Role.RUN_QUALITY
    if long or minutes >= 120:
        return Role.BIKE_LONG
    return Role.BIKE_QUALITY if level == "hard" else Role.BIKE_EASY


def _valid(block: Block, sport: str) -> bool:
    return block.kind == Kind.TEXT or block.zone in ZONES.get(block.sport or sport, {})


def _default_title(draft: Draft, text: str) -> str:
    """Sans titre : le bloc le plus marquant, sinon le début du texte."""
    sport = ROLE_SPORT[draft.role]
    repeats = [b for b in draft.blocks if b.kind == Kind.REPEAT]
    if repeats:
        block = repeats[0]
        zone = ZONES[block.sport or sport][block.zone]
        count = amount_text(block.reps, "reps", block.reps_max)
        sets = f"{block.sets} × " if block.sets > 1 else ""
        amount = amount_text(block.value, block.unit, block.value_max)
        return f"{sets}{count} × {amount} {zone.label}"
    return re.sub(r"\s+", " ", text).strip()[:60]
