from __future__ import annotations

import re

from .models import Permit


_TYPE = re.compile(r"(?:type\s+)?(IV|III|II|I|V)(?:[\s-]*(HT|[ABC]))?", re.I)
_LABEL = re.compile(r"(?:IBC\s+)?(?:construction\s+type|type\s+of\s+construction)\s*[:=]\s*(.+)", re.I)
_SUBTYPES = {"I": {"A", "B"}, "II": {"A", "B"}, "III": {"A", "B"},
             "IV": {"A", "B", "C", "HT"}, "V": {"A", "B"}}
_OFFICIAL_FIELDS = ("construction_type", "ConstructionType", "Construction Type", "Type of Construction")
_OFFICIAL_TEXT = ("description", "agenda_item")


def normalize_construction_type(value: object) -> str | None:
    if not isinstance(value, str):
        return None
    match = _TYPE.fullmatch(value.strip().upper().replace("–", "-").replace("‑", "-"))
    if not match:
        return None
    family, subtype = match.groups()
    if subtype and subtype not in _SUBTYPES[family]:
        return None
    return f"Type {family}{'-' if subtype == 'HT' else ''}{subtype or ''}"


def collect_construction_type(permit: Permit) -> None:
    # Collectors can supply a reviewed value and its document directly. Otherwise
    # use dedicated government fields or a standalone, explicitly labeled entry.
    if permit.construction_type and permit.construction_type_source_url:
        return
    values = {normalize_construction_type(permit.raw.get(key)) for key in _OFFICIAL_FIELDS}
    for text in (permit.permit_type, permit.project_name, *(permit.raw.get(key) for key in _OFFICIAL_TEXT)):
        if not isinstance(text, str):
            continue
        for line in text.splitlines():
            if match := _LABEL.fullmatch(line.strip()):
                values.add(normalize_construction_type(match[1]))
    values.discard(None)
    if len(values) == 1 and permit.source_url:
        permit.construction_type = values.pop()
        permit.construction_type_source_url = permit.source_url
