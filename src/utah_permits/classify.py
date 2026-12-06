from __future__ import annotations

import re

from .agency_exports import EXPORT_KIND
from .collectors.cache_county import SOURCE_KIND as CACHE_COUNTY_KIND
from .collectors.draper_issued import SOURCE_KIND as DRAPER_ISSUANCE_KIND
from .collectors.msd_cityworks import SOURCE_KIND as MSD_CITYWORKS_KIND
from .collectors.riverton_issued import SOURCE_KIND as RIVERTON_ISSUED_KIND
from .collectors.saratoga_springs_building import SOURCE_KIND as SARATOGA_BUILDING_KIND
from .collectors.vineyard_issued import SOURCE_KIND as VINEYARD_ISSUANCE_KIND
from .collectors.springville_issued import SOURCE_KIND as SPRINGVILLE_ISSUANCE_KIND
from .models import Permit


MULTIFAMILY_CODES = {"MFR", "COT", "TFR"}
COMMERCIAL_CODES = {"COM", "IND", "INS", "MED"}
SINGLE_FAMILY_CODES = {"SFR"}

_PROVO_NEW_BUILD = re.compile(
    r"\b(?:new (?:construction|build(?:ing)?|commercial|industrial|institutional|residential|"
    r"single[- ]family|multi[- ]?family|apartments?|condominiums?|town[- ]?homes?|townhouses?|"
    r"duplex|triplex|fourplex|house|home|residence|dwelling|shell)|ground[- ]up|"
    r"(?:commercial|building) shell|shell building)\b"
)
_PROVO_OTHER_WORK = re.compile(
    r"\b(?:remodel\w*|renovat\w*|alterations?|additions?|tenants?|repairs?|(?:re[- ]?)?roof(?:ing)?|solar|"
    r"siding|electrical|mechanical|plumbing|signs?|demolition|accessory|retaining|pools?|decks?|racking|"
    r"cell tower|generator|utility|service upgrade|interior finish)\b"
)


def _norm(value: str | None) -> str:
    return re.sub(r"\s+", " ", (value or "").strip()).lower()


def _source_specific_classification(p: Permit) -> tuple[str, bool, str] | None:
    source = _norm(p.jurisdiction)
    permit_type = _norm(p.permit_type)
    building_use = (p.building_use or "").strip().upper()
    if p.raw.get("source_kind") == "official_planning_agenda":
        return "OTHER", False, "HIGH"
    if p.raw.get("source_kind") == CACHE_COUNTY_KIND:
        category = {"single dwelling": "SINGLE_FAMILY", "townhouse": "MULTIFAMILY"}.get(permit_type)
        return category or "OTHER", bool(category and p.has_issue_date), "HIGH"
    if p.raw.get("source_kind") == SARATOGA_BUILDING_KIND:
        case_class = p.raw.get("new_build_classification")
        if p.has_issue_date and case_class in {"SINGLE_FAMILY", "MULTIFAMILY"}:
            return case_class, True, "HIGH"
        return "OTHER", False, "HIGH"
    if p.raw.get("source_kind") == SPRINGVILLE_ISSUANCE_KIND:
        category = p.raw.get("springville_new_building_category")
        if p.has_verified_issuance and category in {"SINGLE_FAMILY", "MULTIFAMILY", "COMMERCIAL"}:
            return category, True, "HIGH"
        return "OTHER", False, "HIGH"
    if p.raw.get("source_kind") == "logan_building_permit_report":
        category = p.raw.get("logan_new_building_category")
        if p.has_issue_date and category in {"SINGLE_FAMILY", "MULTIFAMILY", "COMMERCIAL"}:
            return category, True, "HIGH"
        return "OTHER", False, "HIGH"
    if p.raw.get("source_kind") in {RIVERTON_ISSUED_KIND, MSD_CITYWORKS_KIND, VINEYARD_ISSUANCE_KIND, DRAPER_ISSUANCE_KIND}:
        category = p.raw.get("new_building_category")
        if p.has_issue_date and category in {"SINGLE_FAMILY", "MULTIFAMILY", "COMMERCIAL"}:
            return category, True, "HIGH"
        return "OTHER", False, "HIGH"
    if p.raw.get("source_kind") == EXPORT_KIND:
        if not p.has_issue_date:
            return "OTHER", False, "HIGH"
        work = _norm(" ".join(filter(None, (p.permit_type, p.building_use, p.raw.get("description")))))
        if not re.search(
            r"\b(?:new (?:construction|build(?:ing)?|commercial|industrial|institutional|warehouse|residential|"
            r"single[- ]family|multi[- ]?family|apartments?|condominiums?|town\s?(?:homes?|houses?)|"
            r"duplex|triplex|fourplex|house|home|residence|dwelling|shell)|ground[- ]up|shell building)\b",
            work,
        ):
            return "OTHER", False, "HIGH"
        if re.search(r"\b(?:remodel|renovation|addition|alteration|interior finish|demolition|tenant (?:finish|improvement))\b", work):
            return "OTHER", False, "HIGH"
        if re.search(r"\b(?:multi[- ]?family|apartments?|condominiums?|town\s?(?:homes?|houses?)|duplex|triplex|fourplex)\b", work):
            return "MULTIFAMILY", True, "HIGH"
        if re.search(r"\b(?:single[- ]family|new (?:house|home|residence))\b", work):
            return "SINGLE_FAMILY", True, "HIGH"
        if re.search(r"\b(?:commercial|industrial|warehouse|institutional)\b", work):
            return "COMMERCIAL", True, "HIGH"
        return "OTHER", False, "LOW"

    if source == "ogden":
        if p.raw.get("work_classification") != "New Build" or not p.has_issue_date:
            return "OTHER", False, "HIGH"
        description = _norm(p.raw.get("description"))
        if any(token in description for token in ("apartments", "apartment", "townhome", "duplex", "multi-family")) or re.search(r"\b\d+\s*[- ]\s*plex\b", description):
            return "MULTIFAMILY", True, "HIGH"
        if permit_type == "building commercial":
            return "COMMERCIAL", True, "HIGH"
        if permit_type == "building residential" and re.search(r"\bsingle[- ]family\b|\bnew (?:home|residence|house)\b", description):
            return "SINGLE_FAMILY", True, "HIGH"
        return "OTHER", False, "HIGH"

    if source == "south salt lake":
        description = _norm(p.raw.get("description"))
        if p.raw.get("work_classification") == "New medical clinic":
            return "COMMERCIAL", True, "HIGH"
        if permit_type == "commercial building permit" and re.search(r"\bnew (?:commercial|industrial) building\b", description):
            return "COMMERCIAL", True, "HIGH"
        if permit_type == "residential building permit":
            if re.search(r"\bnew (?:multifamily|multi-family|apartment building|duplex|townhome|townhouse)\b", description):
                return "MULTIFAMILY", True, "HIGH"
            if re.search(r"\bnew (?:single[- ]family (?:home|house|dwelling|residence)|home|residence)\b", description):
                return "SINGLE_FAMILY", True, "HIGH"
        return "OTHER", False, "HIGH"

    if source == "salt lake city" and p.raw.get("source_kind") == "city_permit_archive":
        category = {"new commercial building": "COMMERCIAL", "new multifamily building": "MULTIFAMILY",
                    "new single-family dwelling": "SINGLE_FAMILY"}.get(permit_type)
        return category or "OTHER", bool(category and p.has_issue_date), "HIGH"

    if source in {"lehi", "saratoga springs", "eagle mountain", "spanish fork", "springville", "pleasant grove", "vineyard", "payson", "mapleton", "salem", "santaquin", "highland", "alpine", "cedar hills", "lindon", "draper", "sandy", "south jordan", "herriman", "riverton", "west jordan", "salt lake city", "layton", "farmington", "kaysville", "centerville", "bountiful", "woods cross", "north salt lake", "west bountiful", "fruit heights", "clinton", "syracuse"}:
        # These jurisdictions are currently early-stage planning/development sources only.
        # Keep observations useful in storage/source health without allowing
        # project words such as "commercial" or "new" to inflate issued-permit totals.
        return "OTHER", False, "HIGH"

    if source == "american fork":
        stage = _norm(str(p.raw.get("lead_stage") or ""))
        # American Fork mixes application review, ready-to-issue and construction
        # rows in the same city report. Only work explicitly marked under
        # construction may enter the construction-lead totals.
        if stage != "construction":
            return "OTHER", False, "HIGH"
        if any(term in permit_type for term in ("multifamily", "apartments", "townhomes", "townhome")):
            return "MULTIFAMILY", True, "HIGH"
        if "new residential" in permit_type:
            return "SINGLE_FAMILY", True, "HIGH"
        if "commercial" in permit_type and "new" in permit_type:
            return "COMMERCIAL", True, "HIGH"
        return "OTHER", False, "HIGH"

    if source == "orem":
        if permit_type == "single family dwelling":
            return "SINGLE_FAMILY", True, "HIGH"
        if permit_type == "town homes":
            return "MULTIFAMILY", True, "HIGH"
        if permit_type in {"new commercial bldg", "new commercial building"}:
            return "COMMERCIAL", True, "HIGH"
        return "OTHER", False, "HIGH"

    if source == "summit county":
        if "multi-family" in permit_type or "apartments or condominiums" in permit_type:
            return "MULTIFAMILY", True, "HIGH"
        if "new single family attached" in permit_type or "duplex" in permit_type:
            return "MULTIFAMILY", True, "HIGH"
        if "single family detached (new construction)" in permit_type or "new single family detached" in permit_type:
            return "SINGLE_FAMILY", True, "HIGH"
        if permit_type.startswith("commercial:"):
            structural_signals = (
                "shell",
                "parking garages",
                "places of religious worship",
                "motor fuel-dispensing facilities",
                "agricultural buildings, not accessory",
            )
            if any(signal in permit_type for signal in structural_signals):
                return "COMMERCIAL", True, "MEDIUM"
            return "OTHER", False, "MEDIUM"
        return "OTHER", False, "HIGH"

    if source == "provo":
        p.raw.pop("classification_review", None)
        if not p.has_issue_date:
            return "OTHER", False, "HIGH"
        # The building-use code establishes occupancy. The permit type must
        # independently corroborate a new build before the row qualifies.
        explicit_new = bool(_PROVO_NEW_BUILD.search(permit_type)) or (
            permit_type == "shell" and building_use in COMMERCIAL_CODES
        )
        if _PROVO_OTHER_WORK.search(permit_type):
            if explicit_new:
                p.raw["classification_review"] = "Permit type reports both new-building and other work."
                return "OTHER", False, "LOW"
            return "OTHER", False, "HIGH"
        if building_use in MULTIFAMILY_CODES:
            return "MULTIFAMILY", explicit_new, "HIGH" if explicit_new else "LOW"
        if building_use in SINGLE_FAMILY_CODES:
            return "SINGLE_FAMILY", explicit_new, "HIGH" if explicit_new else "LOW"
        if building_use in COMMERCIAL_CODES:
            return "COMMERCIAL", explicit_new, "HIGH" if explicit_new else "LOW"
        return "OTHER", False, "LOW"

    return None


def classify_permit(p: Permit) -> Permit:
    specific = _source_specific_classification(p)
    if specific:
        p.classification, p.qualifies, p.new_construction_confidence = specific
    else:
        text = _norm(" ".join(filter(None, [p.permit_type, p.building_use, p.project_name])))
        if any(x in text for x in ("multi-family", "multifamily", "apartment", "condominium", "townhome", "town home", "duplex")):
            p.classification = "MULTIFAMILY"
        elif any(x in text for x in ("single family", "single-family")):
            p.classification = "SINGLE_FAMILY"
        elif "commercial" in text:
            p.classification = "COMMERCIAL"
        else:
            p.classification = "OTHER"
        p.qualifies = p.classification != "OTHER" and any(x in text for x in ("new", "shell"))
        p.new_construction_confidence = "MEDIUM" if p.qualifies else "LOW"

    p.score = score_permit(p)
    return p


def score_permit(p: Permit) -> int:
    base = {
        "MULTIFAMILY": 40,
        "COMMERCIAL": 30,
        "SINGLE_FAMILY": 15,
    }.get(p.classification, 0)

    if not p.qualifies:
        return 0

    score = base
    value = p.valuation or 0
    if value >= 25_000_000:
        score += 20
    elif value >= 10_000_000:
        score += 15
    elif value >= 5_000_000:
        score += 10
    elif value >= 1_000_000:
        score += 7
    elif value >= 500_000:
        score += 5

    units = p.units or 0
    if units >= 100:
        score += 20
    elif units >= 50:
        score += 15
    elif units >= 20:
        score += 10
    elif units >= 5:
        score += 5

    if p.contractor and _norm(p.contractor) not in {"tbd", "owner/builder", "owner-builder", "homeowner"}:
        score += 5
    if p.new_construction_confidence == "MEDIUM":
        score -= 3
    return max(score, 0)
