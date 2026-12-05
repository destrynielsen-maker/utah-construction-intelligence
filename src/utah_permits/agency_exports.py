from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import math
import re
from zipfile import BadZipFile
from dataclasses import dataclass, replace
from datetime import date, datetime
from pathlib import Path
from urllib.parse import urlsplit
from xml.etree.ElementTree import ParseError

from .construction_type import normalize_construction_type
from .models import Permit


DISTRICT = "Greater Salt Lake Municipal Services District"
EXPORT_KIND = "agency_permit_export"
REGISTER_ERRORS = (OSError, ValueError, KeyError, TypeError, BadZipFile, ParseError)
FIELDS = {
    "permit_number", "issued_date", "application_date", "completion_date", "inspection_date",
    "address", "status", "permit_type", "building_use", "work_description", "project_name",
    "contractor", "contractor_role", "issuing_authority", "valuation", "units", "square_footage",
    "record_url", "construction_type",
}
ISSUED = {
    "issued", "permit issued", "permit(s) issued", "active", "inspections", "inspections pending",
    "complete", "completed", "closed", "finaled", "finalized", "project complete", "certificate pending",
    "certificate of occupancy issued", "expired", "void", "cancelled", "canceled", "revoked",
    "withdrawn", "suspended",
}
PROJECT = {
    "applied": "APPLICATION", "application": "APPLICATION", "submitted": "APPLICATION",
    "under review": "PLANNING", "pending": "PLANNING", "approved": "APPROVED",
    "ready to issue": "READY_TO_ISSUE", "ready for issuance": "READY_TO_ISSUE",
}


@dataclass
class AgencyRegister:
    permits: list[Permit]
    review: list[dict]
    sha256: str
    observed_on: str


def _text(value) -> str:
    return "" if value is None else str(value).strip()


def _day(value) -> str | None:
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    value = _text(value)
    if not value:
        return None
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        return date.fromisoformat(value).isoformat()
    return datetime.strptime(value, "%m/%d/%Y").date().isoformat()


def _number(value, *, integer: bool = False):
    cleaned = re.sub(r"[$,]", "", _text(value))
    if not cleaned:
        return None
    result = float(cleaned)
    if not math.isfinite(result) or result < 0 or (integer and not result.is_integer()):
        raise ValueError("invalid numeric field")
    return int(result) if integer else result


def _https(value: str) -> str:
    url = urlsplit(value)
    if url.scheme != "https" or not url.hostname or url.username or url.password or any(c.isspace() for c in value):
        raise ValueError("source and record links must be public HTTPS URLs")
    return value


def register_name(authority: str) -> str:
    return f"{authority} — agency permit export"


def configured_exports(root: Path) -> dict[str, dict]:
    path = root / "data" / "agency-exports.json"
    if not path.exists():
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    exports = {entry["authority"]: entry for entry in data["exports"]}
    if len(exports) != len(data["exports"]):
        raise ValueError("configure one export per issuing authority")
    return exports


def _rows(path: Path, content: bytes, sheet: str | None):
    if path.suffix.lower() == ".csv":
        yield from csv.reader(io.StringIO(content.decode("utf-8-sig"), newline=""))
        return
    if path.suffix.lower() == ".xlsx":
        from openpyxl import load_workbook

        workbook = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
        try:
            if not sheet and len(workbook.worksheets) != 1:
                raise ValueError("select the permit register worksheet explicitly")
            worksheet = workbook[sheet] if sheet else workbook.worksheets[0]
            for row in worksheet.iter_rows():
                yield [
                    str(cell.value).zfill(len(cell.number_format))
                    if isinstance(cell.value, int) and re.fullmatch(r"0+", cell.number_format or "")
                    else cell.value for cell in row
                ]
        finally:
            workbook.close()
        return
    raise ValueError("agency register must be CSV or XLSX")


def _permit(values: dict, authority: str, source_url: str, observed_on: str, issued_only: bool) -> Permit:
    row_authority = _text(values.get("issuing_authority"))
    if row_authority and row_authority.casefold() != authority.casefold():
        raise ValueError("row lists another issuing authority")
    number = _text(values["permit_number"])
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 ._/#-]{0,79}", number):
        raise ValueError("missing or ambiguous official permit number")
    permit_type = _text(values["permit_type"])
    if not permit_type:
        raise ValueError("missing official permit type")
    status = _text(values.get("status"))
    normalized_status = " ".join(status.casefold().split())
    issued = _day(values.get("issued_date"))
    applied = _day(values.get("application_date"))
    completion = _day(values.get("completion_date"))
    inspection = _day(values.get("inspection_date"))
    if any(day and day > observed_on for day in (issued, applied, completion, inspection)):
        raise ValueError("record dates extend past the export observation date")
    if issued and (normalized_status in ISSUED or (issued_only and not normalized_status)):
        activity_date = issued
        stage, semantics = "PERMITTED", "permit_issued_date"
    elif not issued and applied and normalized_status in PROJECT:
        activity_date = applied
        stage, semantics = PROJECT[normalized_status], "application_recorded_date"
    else:
        raise ValueError("issue date and status do not confirm issuance or a dated application")
    if issued and any((applied and applied > issued, completion and completion < issued)):
        raise ValueError("application, issue or completion dates are inconsistent")
    record_url = _text(values.get("record_url"))
    contractor = _text(values.get("contractor"))
    contractor_role = _text(values.get("contractor_role"))
    if contractor_role and not re.search(r"\b(?:contractor|builder|gc)\b", contractor_role, re.I):
        contractor = ""
    return Permit(
        "UT", authority, number, activity_date, permit_type, _text(values["address"]),
        "Official agency permit export", source_url,
        project_name=_text(values.get("project_name")) or None,
        building_use=_text(values.get("building_use")) or None,
        units=_number(values.get("units"), integer=True), valuation=_number(values.get("valuation")),
        contractor=contractor if contractor.casefold() not in {"", "-", "tbd", "unknown", "owner/builder", "homeowner"} else None,
        status=status or None,
        raw={
            "source_kind": EXPORT_KIND, "lead_stage": stage, "date_semantics": semantics,
            "source_observed_on": observed_on, "application_recorded_date": applied,
            "completion_date": completion, "inspection_date": inspection,
            "description": _text(values.get("work_description")) or None,
            "contractor_role": contractor_role if contractor and contractor_role else None,
            "square_footage": _number(values.get("square_footage")),
            "record_url": _https(record_url) if record_url else None,
            "construction_type": _text(values.get("construction_type")) or None,
        },
    )


def read_register(root: Path, config: dict, as_of: date) -> AgencyRegister:
    from .coverage import known_authorities

    authority = config["authority"]
    if authority not in known_authorities():
        raise ValueError("use the issuing authority's canonical coverage name")
    source_url = _https(config["source_url"])
    observed_on = _day(config["observed_on"])
    if not observed_on or observed_on > as_of.isoformat():
        raise ValueError("export observation date is missing or in the future")
    directory = (root / "data" / "agency-exports").resolve()
    path = (directory / config["file"]).resolve()
    if not path.is_relative_to(directory):
        raise ValueError("export file must stay in data/agency-exports")
    content = path.read_bytes()
    if len(content) > 25_000_000:
        raise ValueError("register exceeds 25 MB")
    columns = config["columns"]
    required = {"permit_number", "permit_type", "address", "issued_date"}
    if config.get("issued_only") is not True:
        required.add("status")
    if not required <= columns.keys() <= FIELDS or len(set(columns.values())) != len(columns):
        raise ValueError("configure a distinct export column for each required permit field")
    rows = _rows(path, content, config.get("sheet"))
    header_row = config.get("header_row", 1)
    if type(header_row) is not int or header_row < 1:
        raise ValueError("header_row must be a positive integer")
    for _ in range(header_row - 1):
        next(rows, None)
    headers = [_text(value) for value in next(rows, [])]
    if any(headers.count(header) != 1 for header in columns.values()):
        raise ValueError("a configured column is missing or occurs more than once")
    indices = {field: headers.index(header) for field, header in columns.items()}
    permits = {}
    blocked = set()
    review = []
    for row_number, row in enumerate(rows, header_row + 1):
        if not any(_text(value) for value in row):
            continue
        values = {field: row[index] if index < len(row) else None for field, index in indices.items()}
        try:
            permit = _permit(values, authority, source_url, observed_on, config.get("issued_only") is True)
            prior = permits.setdefault(permit.key, permit)
            if replace(prior, permit_number=permit.permit_number) != permit:
                raise ValueError("conflicting rows for this permit number")
        except ValueError as exc:
            review.append({"row": row_number, "permit_number": _text(values["permit_number"]), "reason": str(exc)})
            blocked.add(f"UT:{authority}:{_text(values['permit_number'])}".upper())
    digest = hashlib.sha256(content).hexdigest()
    return AgencyRegister([p for key, p in permits.items() if key not in blocked], review, digest, observed_on)


def _address_key(address: str) -> str:
    return " ".join(re.findall(r"[A-Z0-9]+", address.upper()))


def _number_key(key: str) -> str:
    authority, number = key.rsplit(":", 1)
    return authority + ":" + re.sub(r"[^A-Z0-9]", "", number)


def merge_register(permits: list[Permit], existing: dict[str, Permit], observed_at: str) -> tuple[list[Permit], list[dict]]:
    published = []
    review = []
    alternate_ids: dict[str, set[str]] = {}
    for key in [*existing, *(p.key for p in permits)]:
        alternate_ids.setdefault(_number_key(key), set()).add(key)
    for permit in permits:
        old = existing.get(permit.key)
        disagreement = len(alternate_ids[_number_key(permit.key)]) > 1
        if old:
            disagreement |= bool(old.has_issue_date and permit.has_issue_date and old.issued_date != permit.issued_date)
            disagreement |= bool(old.address and permit.address and _address_key(old.address) != _address_key(permit.address))
            disagreement |= old.has_issue_date and not permit.has_issue_date
        if disagreement:
            review.append({"permit_number": permit.permit_number, "reason": "existing identity, dates or addresses need review"})
            continue
        if old and old.raw.get("source_kind") != EXPORT_KIND and old.has_issue_date:
            fields = ("contractor", "valuation", "units", "address", "project_name", "building_use", "status")
            updates = {name: getattr(permit, name) for name in fields
                       if getattr(old, name) in (None, "") and getattr(permit, name) is not None}
            evidence = old.raw | {"agency_export_url": permit.source_url}
            for field in ("record_url", "description", "application_recorded_date", "inspection_date",
                          "completion_date", "square_footage"):
                if not evidence.get(field) and permit.raw.get(field):
                    evidence[field] = permit.raw[field]
            if (not evidence.get("contractor_role") and permit.raw.get("contractor_role") and permit.contractor
                    and (not old.contractor or old.contractor.casefold() == permit.contractor.casefold())):
                evidence["contractor_role"] = permit.raw["contractor_role"]
            construction = normalize_construction_type(permit.raw.get("construction_type"))
            if construction and not old.construction_type:
                updates.update(construction_type=construction, construction_type_source_url=permit.source_url)
            existing[old.key] = replace(old, raw=evidence, **updates)
            continue
        if old and old.last_seen_at and old.last_seen_at > observed_at:
            continue
        permit.first_seen_at = (old.first_seen_at if old else None) or observed_at
        permit.last_seen_at = observed_at
        existing[permit.key] = permit
        published.append(permit)
    return published, review


def main() -> None:
    parser = argparse.ArgumentParser(description="Review agency register rows before publication")
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("authority")
    args = parser.parse_args()
    from .storage import load_permits

    config = configured_exports(args.root)[args.authority]
    register = read_register(args.root, config, date.today())
    existing = load_permits(args.root / "data" / "permits.json")
    original_keys = set(existing)
    published, clashes = merge_register(register.permits, existing, datetime.now().astimezone().isoformat())
    print(json.dumps({
        "authority": args.authority, "sha256": register.sha256,
        "accepted_rows": len(register.permits), "issued_rows": sum(p.has_issue_date for p in register.permits),
        "new_ids": sorted(p.key for p in published if p.key not in original_keys),
        "review": register.review + clashes,
    }, indent=2))


if __name__ == "__main__":
    main()
