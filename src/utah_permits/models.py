from __future__ import annotations

from dataclasses import asdict, dataclass, field
import re
from typing import Any


_AGENCY_PERMIT_PORTALS = {
    "Provo": "https://www.provo.gov/CityViewPortal",
    "Orem": "https://orem.cityinspect.com/login",
    "Summit County": "https://summit.co.ut.eprocess360.com/login/link/dashboard",
    "Salt Lake City": "https://aca-prod.accela.com/SLCREF/Welcome.aspx",
}


@dataclass
class Permit:
    state: str
    jurisdiction: str
    permit_number: str
    issued_date: str
    permit_type: str
    address: str
    source_name: str
    source_url: str
    project_name: str | None = None
    building_use: str | None = None
    units: int | None = None
    valuation: float | None = None
    contractor: str | None = None
    owner: str | None = None
    developer: str | None = None
    architect: str | None = None
    apn: str | None = None
    area: str | None = None
    status: str | None = None
    classification: str = "OTHER"
    new_construction_confidence: str = "LOW"
    qualifies: bool = False
    score: int = 0
    first_seen_at: str | None = None
    last_seen_at: str | None = None
    raw: dict[str, Any] = field(default_factory=dict)
    construction_type: str | None = None
    construction_type_source_url: str | None = None

    @property
    def key(self) -> str:
        return f"{self.state}:{self.jurisdiction}:{self.permit_number}".upper()

    @property
    def has_issue_date(self) -> bool:
        meaning = self.raw.get("date_semantics")
        if meaning:
            return meaning == "permit_issued_date"
        return self.raw.get("lead_stage") in (None, "PERMITTED")

    @property
    def issued_month(self) -> str | None:
        value = self.raw.get("issued_month")
        if (self.raw.get("date_semantics") == "permit_issued_month" and isinstance(value, str)
                and re.fullmatch(r"[1-9]\d{3}-(?:0[1-9]|1[0-2])", value)):
            return value
        return None

    @property
    def has_verified_issuance(self) -> bool:
        return self.has_issue_date or self.issued_month is not None

    @property
    def agency_permit_url(self) -> str | None:
        return self.raw.get("record_url") or (_AGENCY_PERMIT_PORTALS.get(self.jurisdiction) if self.has_verified_issuance else None)

    @property
    def is_completed(self) -> bool:
        status = (self.status or "").strip().lower()
        return bool(self.raw.get("completion_date") or status in {
            "complete", "completed", "finaled", "finalized", "project complete", "certificate of occupancy issued",
        })

    @property
    def is_inactive(self) -> bool:
        return (self.status or "").strip().lower() in {
            "closed", "void", "cancelled", "canceled", "expired", "withdrawn", "revoked", "suspended",
        }

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["key"] = self.key
        return data

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Permit":
        clean = dict(data)
        clean.pop("key", None)
        allowed = cls.__dataclass_fields__.keys()
        return cls(**{k: v for k, v in clean.items() if k in allowed})
