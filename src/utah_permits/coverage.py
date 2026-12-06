from __future__ import annotations

import json
from collections import Counter, defaultdict
from pathlib import Path

from .agency_exports import DISTRICT
from .collectors.cache_county import CACHE_COUNTY_REGISTER, CACHE_COUNTY_SERVICE_AREAS
from .collectors.planning_notices import PlanningNoticeCollector
from .models import Permit
from .public_contract import CONTRACT_VERSION, COVERAGE_METADATA_FIELDS, mountain_date


_INVENTORY = json.loads(Path(__file__).with_name("utah_jurisdictions.json").read_text(encoding="utf-8"))
_MSD_SERVICE_AREAS = {
    "Brighton": "Brighton", "Copperton": "Copperton", "Emigration Canyon": "Emigration Canyon",
    "Kearns": "Kearns", "Magna": "Magna", "Magna City": "Magna", "White City": "White City",
}
_MSD_BUILDING = "https://www.msd.utah.gov/205/Building-Services"
_SERVICE_PROVIDER_ROWS = {
    **{name: (DISTRICT, area, _MSD_BUILDING) for name, area in _MSD_SERVICE_AREAS.items()},
    **{name: ("Cache County", name, CACHE_COUNTY_REGISTER) for name in CACHE_COUNTY_SERVICE_AREAS},
}
_EXPORT_GAPS = {
    DISTRICT: (
        "The legacy e360 archive ends June 2, 2022. The district has a separate Cityworks issuance register.",
        "Use the district register for the published period and confirm older or missing records against a dated agency export.",
        _MSD_BUILDING,
    ),
    "Salt Lake City": (
        "Current building issuance is unverified. Accela offers individual lookups, and the public GIS archive ends February 21, 2025.",
        "Verify complete Accela date-range retrieval or validate an official city permit register.",
        "https://www.slc.gov/buildingservices/how-to-research-building-permits-online/",
    ),
    "Summit County": (
        "The county PDF supplies individual permits for the dates observed below. Current coverage depends on newer editions.",
        "Find the next county report or obtain an official export for the missing period.",
        "https://www.summitcountyutah.gov/558/Issued-Building-Permits",
    ),
}
_HISTORICAL_SOURCES = {
    "Logan": (
        "Official July–September 2026 reports support individual historical issuance. "
        "The report's latest issued record is September 30, and the newest retained new-building permit is September 28.",
        "Verify newer linked city editions or request the October onward issued-permit register.",
        "https://www.loganutah.gov/government/departments/community_development/building_department/documents.php",
    ),
}
_UNVERIFIED_LOCAL_ISSUANCE = {
    "Eagle Mountain": (
        "The permit portal denied anonymous collection. The public address map contains no dated permit records.",
        "https://eaglemountain.gov/government/building/",
    ),
    "St. George": (
        "The public development tracker shows departmental releases. The building portal requires an account, and the public permit map has no issue dates or work types.",
        "https://sgcityutah.gov/departments/community_development/building_department.php",
    ),
    "Washington City": (
        "The city requires a CityInspect account. County maps and city project approvals do not establish individual building issuance.",
        "https://washingtonutah.gov/development/building",
    ),
    "Cedar City": (
        "The public monthly report provides totals. The checked state registry sample reports filing dates without official issue dates or a legal issuer.",
        "https://www.cedarcityut.gov/129/Building-Zoning",
    ),
    "Murray": (
        "The building portal requires an account. The public eProcess 360 map supports address and parcel lookup.",
        "https://www.murray.utah.gov/167/Building-Division",
    ),
    "Draper": (
        "The city's linked Open Data portal lists dated individual permits. The hosted check was denied and reuse permission is unconfirmed.",
        "https://draper.onlama.com/Dashboard.aspx?report=BLDPRMTS",
    ),
    "Herriman": (
        "The city publishes dated individual permit reports. Its website terms require written permission for storing and redistributing the material.",
        "https://www.herriman.gov/permit-reports",
    ),
    "West Valley City": (
        "The building permit portal requires an account. The public engineering records cover stormwater permits.",
        "https://www.wvc-ut.gov/government/department_list/community_development/building_inspections/apply_for_a_building_permit.php",
    ),
    "West Jordan": (
        "The official individual reports found are from 2024. Later files from that archive lack individual issue dates, and the current permit portal requires an account.",
        "https://www.westjordan.utah.gov/community-development/building-and-safety/",
    ),
    "Davis County": (
        "The county permit portal denied anonymous collection. Municipal permits belong to their own issuing authorities.",
        "https://www.co.davis.ut.us/ced/planning/building-permits",
    ),
    "Layton": (
        "CityInspect requires an account. The public Development map shows pre-construction dates and project acceptance.",
        "https://www.laytoncity.org/arcgis109/rest/services/PublicWorks/Developments/FeatureServer/0",
    ),
    "Bountiful": (
        "The city's official permit link opens CityInspect account registration. An individual dated register is still needed.",
        "https://www.bountiful.gov/177/Building",
    ),
    "Farmington": (
        "Farmington's city-linked iWorQ portal denied anonymous collection.",
        "https://www.farmington.utah.gov/192/Building-Applications-Forms",
    ),
    "Kaysville": (
        "CityInspect requires an account. The city's public GIS shows development locations and estimated dates.",
        "https://www.kaysville.gov/170/GIS-Mapping",
    ),
    "Syracuse": (
        "The CivicReview page accepts applications. The published council comparison reports aggregate permit counts.",
        "https://www.syracuseut.gov/160/Building",
    ),
    "Clearfield": (
        "CivicReview accepts applications. The checked city GIS catalog has no matching issued-permit layer.",
        "https://clearfield.city/business-development/",
    ),
    "Clinton": (
        "CityInspect requires sign-in. The city's archive has no public issued-permit register.",
        "https://www.clinton.utah.gov/2164/Building",
    ),
    "Centerville": (
        "The city accepts applications by email. Its annual financial report gives aggregate building permit counts.",
        "https://www.centervilleutah.gov/living-here/building-and-renovating/",
    ),
    "North Salt Lake": (
        "CityInspect requires sign-in. The published council report gives an annual total with no individual issue dates.",
        "https://www.nslcity.gov/153/Forms",
    ),
    "West Point": (
        "CityInspect requires sign-in. The published planning packet counts permits by development with no individual issue dates.",
        "https://www.westpointutah.gov/departments/building",
    ),
    "South Weber": (
        "The city emails applicants project-specific status links. Its public packet describes monthly reporting without an issued register.",
        "https://southwebercity.gov/forms/",
    ),
    "Washington County": (
        "Civic Review accepts building applications. Building permit API access requires agency authorization.",
        "https://outpost.washco.utah.gov/community-development/",
    ),
    "Iron County": (
        "The county's CityInspect route requires an account. The state audit identifies an existing monthly MyCity issuance register.",
        "https://www.ironcountyut.gov/building",
    ),
    "Hurricane": (
        "CityInspect requires an account. The public monthly building report provides aggregate permit counts.",
        "https://hurricane.utah.gov/161/Building-Department",
    ),
    "Santa Clara": (
        "The building department links to CityInspect account registration. Public council reports contain aggregate counts.",
        "https://www.santaclarautah.gov/departments/building/",
    ),
    "Ivins": (
        "The building department links to CityInspect account registration. The city's checked public notice describes the permit process.",
        "https://ivinsutah.gov/building-department/",
    ),
    "Utah County": (
        "The county building office serves unincorporated areas. The public-facing community development and assessor permit services require authorization.",
        "https://codev.utahcounty.gov",
    ),
    "Spanish Fork": (
        "The city GIS archive has dated building permits through June 2025, with street addresses on eight dated rows. The current permit portal was unavailable during the anonymous check.",
        "https://www.spanishfork.gov/living-in-our-community/building/building-permits-inspections",
    ),
    "Salem": (
        "The city council report gives totals by work type. The linked Cityworks applicant portal was unavailable during the anonymous check.",
        "https://www.utah.gov/pmn/files/1436953.pdf#page=10",
    ),
    "Santaquin": (
        "The city's building report shows aggregate counts. The linked Citizenserve search was unavailable during the anonymous check.",
        "https://santaquin.gov/1476/Community-Development",
    ),
    "Mapleton": (
        "The city uses MGO Connect accounts for building applications. The checked city maps show zoning and land use.",
        "https://www.mapleton.org/departments/community_development/building/index.php",
    ),
    "Cedar Fort": (
        "The town describes contracted review and inspections. The dated permit register and final issuer arrangement still need verification.",
        "https://www.utah.gov/pmn/sitemap/notice/1075763.html",
    ),
    "Fairfield": (
        "The town identifies its appointed building official and posts application forms. The individual issued-permit register still needs verification.",
        "https://fairfieldtown-ut.gov/departments/building/",
    ),
    "Payson": (
        "The city moved to GovWell on November 2. Its new permit portal requires an account, and the legacy lookup stopped at an access check.",
        "https://www.paysonutah.gov/334/Building-Permits-Inspections",
    ),
    "Park City": (
        "CityInspect requires sign-in. The checked municipal case documents a driveway repair from 2025.",
        "https://www.parkcity.gov/services/building/index.php",
    ),
    "Wasatch County": (
        "The county's CityInspect portal requires sign-in. The public parcel layer contains application geography and creation dates.",
        "https://www.wasatchcounty.gov/212/Building-Permit-Application",
    ),
    "Heber City": (
        "The city's building portal requires sign-in. Public planning records and council totals cover separate reporting scopes.",
        "https://www.heberut.gov/486/Online-Permit-Portal",
    ),
    "Midway": (
        "The city provides aggregate building permit counts and routes applications through CityInspect.",
        "https://www.midwaycityut.gov/live-work/building-permits-inspections/",
    ),
    "Daniel": (
        "The town planner's report lists project and permit status. It gives no official permit numbers or issue dates.",
        "https://www.utah.gov/pmn/files/1509411.pdf#page=4",
    ),
    "Levan": (
        "The town issues building permits. Its council minutes summarize recent permits without official numbers or issue dates.",
        "https://www.utah.gov/pmn/files/1487997.pdf#page=4",
    ),
    "Tooele": (
        "The city permit portal denied anonymous collection. The public maps have private, non-commercial use terms.",
        "https://www.tooelecity.gov/services/community_development/applications___forms.php",
    ),
    "Tooele County": (
        "The county permit portal denied anonymous collection. The checked public GIS covers parcels and unincorporated boundaries.",
        "https://tcgisws.tooeleco.gov/server/rest/services",
    ),
    "Grantsville": (
        "The city permit portal denied anonymous collection. The checked city case describes a driveway deviation.",
        "https://www.grantsvilleut.gov/departments/building/index.php",
    ),
    "Erda": (
        "The city links a CivicReview application. The official sample documents an application fee.",
        "https://erda.gov/business-development/building-permits/",
    ),
    "Lake Point": (
        "The city links a CivicReview application. The public monthly update reports aggregate permit counts.",
        "https://lakepoint.gov/community-development/",
    ),
    "Weber County": (
        "The county uses OpenGov for new applications and Frontier for earlier cases. The public GIS permit layer covers excavation.",
        "https://webercountyutah.gov/inspection/",
    ),
    "Ogden Valley City": (
        "The newly incorporated city routes building applications to CityInspect. An issued register is needed to distinguish city permits from older county cases.",
        "https://ogdenvalley.gov/planning/",
    ),
    "West Haven City": (
        "The city routes building and excavation permits to CityInspect registration.",
        "https://www.westhavenut.gov/departments/community_development/building_department.php",
    ),
    "North Ogden": (
        "The city-linked iWorQ portal denied anonymous collection.",
        "https://www.northogdencity.com/departments/building/index.php",
    ),
    "Roy": (
        "The city's building application instructions lead to CityInspect sign-in.",
        "https://roycity.cityinspect.com/login",
    ),
    "Box Elder County": (
        "The county's Civic Review page accepts applications. County and municipal issuing scopes need verification against a register.",
        "https://www.boxeldercountyut.gov/195/Building-Permits-Inspection",
    ),
    "Brigham City": (
        "The city directs building applications through Connect and distinguishes zoning-only review.",
        "https://www.bcutah.gov/page/building-permits-and-inspections",
    ),
    "Tremonton": (
        "City procurement documents an existing monthly permit report. That issuance register still needs to be obtained.",
        "https://tremontoncity.gov/records-request",
    ),
    "Morgan County": (
        "County scans from 2025 show conflicting dates without field definitions. The county's published reports provide annual totals.",
        "https://www.morgancountyutah.gov/reports",
    ),
    "Morgan": (
        "The city issues permits separately from the county. Its published monthly council sheet provides totals and subdivisions.",
        "https://www.morganutah.gov/AgendaCenter/ViewFile/Agenda/_11172025-34?packet=true#page=6",
    ),
    "Perry": (
        "Perry's public permit map tracks inspections. The map has no original issue date or work type field.",
        "https://www.perrycityut.gov/permits-and-inspections.htm",
    ),
    "Willard": (
        "The city links the county's building application. The legal issuer and issue dates still need to be confirmed in a permit register.",
        "https://www.willardcityut.gov/formsandpermits",
    ),
    "Garland": (
        "The city routes applicants to a CityInspect account. The checked portal requests login for building and excavation permits.",
        "https://www.garlandutah.gov/building-permits/",
    ),
    "Bear River": (
        "The city publishes its application rules. The city and county roles in issued building permits still need verification.",
        "https://www.bearrivercityutah.gov/wp-content/uploads/2025/02/Chapter-1-General-Provisions-and-Procedures.pdf#page=11",
    ),
    "Ogden Valley City": (
        "The city uses CityInspect for new applications. Older permits and inspections may still be in Weber County's system.",
        "https://ogdenvalley.gov/planning/",
    ),
    "Rich County": (
        "The county's building application requires portal access. Obtain county-issued permit rows and verify municipal service boundaries.",
        "https://www.richcounty.gov/building-department/",
    ),
    "Garden City": (
        "The town has its own iWorQ application route. The anonymous check returned an access error.",
        "https://www.gardencityutah.gov/forms",
    ),
    "Sanpete County": (
        "The county uses CityInspect accounts. The approved interlocal template assigns county issuance where adopted and keeps city zoning approvals separate.",
        "https://www.sanpetecountyutah.gov/166/Building-Department",
    ),
    "Ephraim": (
        "The city's permit instructions separate local zoning approval from the building permit issued by Sanpete County.",
        "https://www.ephraim.gov/DocumentCenter/View/523/Commercial-Solar-Packet#page=1",
    ),
    "Manti": (
        "The city posts a zoning approval form. Confirm the county building issuer and adopted service area in the official register.",
        "https://www.manti.gov/media/3476",
    ),
    "Juab County": (
        "The county links its own Civic Review application. A dated register with county-issued permit numbers still needs verification.",
        "https://juabcounty.gov/departments/planning/",
    ),
    "Nephi": (
        "Nephi uses a city-specific Civic Review application. Its issued permits need a separate register from Juab County.",
        "https://www.nephi.utah.gov/713/Building-Permits",
    ),
    "Garfield County": (
        "The county handles applications through a CityInspect account. The county-issued register should identify each covered town and project site.",
        "https://www.garfield.utah.gov/departments/building/",
    ),
    "Boulder": (
        "The town handles project approvals. Its instructions identify Garfield County as the building issuer where a building permit is required.",
        "https://boulder.utah.gov/wp-content/uploads/2023/01/Project-Permit_Rev-3.pdf#page=1",
    ),
    "Kane County": (
        "Kane County's CityInspect portal requires an account. The county and Kanab maintain separate permit portals.",
        "https://www.kane.utah.gov/165/Building",
    ),
    "Kanab": (
        "The city requires its own CityInspect registration. Its checked public archive lists budget and financial reports.",
        "https://kanab.utah.gov/2152/Building-Department",
    ),
    "Vernal": (
        "The city publishes permit numbers and a Date field without an issuance definition. An example in September has an invalid year.",
        "https://www.utah.gov/pmn/files/1518593.pdf#page=19",
    ),
    "Uintah County": (
        "The county publishes aggregate totals. The individual county issuance register remains unverified.",
        "https://www.uintah.gov/175/Building-Division",
    ),
    "Carbon County": (
        "The county issues building permits across Carbon County, including Price. The county portal requires sign-in.",
        "https://www.carbon.utah.gov/department/building/",
    ),
    "Price": (
        "Carbon County issues building permits for Price. The city's separate zoning page describes land-use services.",
        "https://www.priceutah.gov/planning--zoning.html",
    ),
}
_LOOKUP_GAPS = {
    "Lehi": (
        "The city documents individual iWorQ lookups. The application and inspection links returned HTTP 403 from the collection environment.",
        "https://www.lehi-ut.gov/departments/building-and-inspections/",
    ),
    "South Jordan": (
        "CityView verifies permits by number or address. The public locator has no issue-date range search.",
        "https://cityview.southjordanutah.gov/CityViewPortal/Permit/Locator",
    ),
}
_ISSUANCE_SCOPES = {
    "Provo": "Rolling 730-day ArcGIS query",
    "Greater Salt Lake MSD Cityworks": "District Cityworks Building register",
    "Orem": "Latest annual report and matching monthly supplement when available",
    "Ogden": "Readable issued forms from linked City Recorder monthly PDFs intersecting the last 90 days",
    "South Salt Lake": "Three latest city monthly issue reports",
    "Cache County building permits": "Cache County monthly building permit registers",
    "Vineyard issued permits": "Latest Vineyard active building permit report",
    "Springville issued permit reports": "Three closed city monthly permit reports with issue month",
    "Summit County": "Latest county issued-permit PDF",
}
_ISSUANCE_LABELS = {
    "verified_collection": "Issuance source checked",
    "partial": "Limited issuance collection",
    "stale": "Issuance report overdue",
    "failed": "Issuance check failed",
    "historical_snapshot": "Historical issuance only",
    "lookup_only": "Individual permit lookup only",
    "source_unverified": "Issued-permit source unverified",
    "not_researched": "Issued-permit source research pending",
    "district_service": "District-issued building permits",
    "county_service": "County-issued building permits",
}


def normalize_source_health(entry: dict, generated_at: str) -> dict:
    """Expose a stable health schema on both refreshed and older cached entries."""
    source = entry["source"]
    issued = entry.get("issued_records_seen") or 0
    project = entry.get("project_records_seen") or 0
    technical = entry.get("technical_status") or ("error" if entry.get("status") == "error" else "unknown")
    period_start = entry.get("verified_coverage_start")
    period_end = entry.get("verified_coverage_end")
    verified_zero = bool(entry.get("verified_zero_issuance") and period_start and period_end and period_start <= period_end
                         and technical == "ok" and not issued and entry.get("issuance_status") != "error")
    issuance = "ok" if verified_zero else entry.get("issuance_status") or (
        "error" if technical == "error" and entry.get("newest_permit_date") else "ok" if issued else "unavailable"
    )
    issues_permits = bool(
        source in _ISSUANCE_SCOPES or entry.get("source_kind") == "agency_permit_export" or issued
        or entry.get("newest_permit_date") or issuance in {"ok", "error"}
    )
    project_source = bool(
        project or entry.get("latest_project_date") or entry.get("project_snapshot_date") or not issues_permits
    )
    kinds = []
    if issues_permits:
        kinds.append("issued_permits")
    if project_source:
        kinds.append("building_applications" if source == "Provo" else "project_activity")
    attempted = entry.get("last_attempt_at") == generated_at
    last_issuance_success = entry.get("last_issuance_success_at") or (
        entry.get("last_success_at") if issuance == "ok" else None
    )
    defaults = dict.fromkeys((
        "scope_id", "source_kind", "source_observed_on", "source_url", "oldest_permit_date", "newest_permit_date",
        "latest_project_date", "latest_construction_date", "project_snapshot_date", "last_attempt_at",
        "latest_issued_month", "issued_month_records_seen",
        "last_success_at", "last_scheduled_issuance_attempt_at", "last_scheduled_issuance_success_at",
        "days_since_newest_permit", "freshness_threshold_days", "previous_records_seen", "record_count_change_pct",
        "cached_records", "cached_qualifying_records", "review_count", "file_sha256",
        "last_good_scope_id", "last_good_records_seen", "last_good_issued_records_seen", "last_good_accepted_at",
        *COVERAGE_METADATA_FIELDS,
    ))
    scope = entry.get("report_scope") or (
        "Agency permit register" if entry.get("source_kind") == "agency_permit_export" else _ISSUANCE_SCOPES.get(source)
    )
    return {
        **defaults, "issuing_authority": source, "status": "unknown", "freshness_status": "unknown", "volume_status": "unknown",
        "records_seen": 0, "qualifying_records": 0, "current_issued_leads": 0,
        "retained_issued_leads": 0, "records_accepted": 0, "issued_observation_status": "unavailable",
        "cached_data_available": False, "note": "", **entry,
        "technical_status": technical, "issued_records_seen": issued, "project_records_seen": project,
        "issuance_status": issuance, "last_issuance_success_at": last_issuance_success,
        "record_kinds": kinds, "attempted_in_publication": attempted, "verified_zero_issuance": verified_zero,
        "verified_coverage_start": period_start, "verified_coverage_end": period_end, "report_scope": scope,
    }


def _issuance_coverage(name: str, issuance: dict, retained: int, candidate: bool) -> tuple[str, str]:
    if issuance:
        if issuance["technical_status"] == "error" or issuance["issuance_status"] == "error":
            return "failed", "The latest issued-permit check failed. Previously verified records remain available where collected."
        if issuance["issuance_status"] == "incomplete":
            return "partial", "The latest issued-permit check needs reconciliation. Previously verified records remain available where collected."
        if issuance["freshness_status"] == "stale":
            return "stale", "The latest observed issue date is outside this source's freshness window."
        if issuance.get("coverage_is_partial"):
            return "partial", issuance.get("coverage_scope_note") or "Individual issued permits are verified for part of the reporting scope."
        if issuance["verified_zero_issuance"] or (
            issuance["status"] == "healthy" and issuance["issued_records_seen"] and issuance["freshness_status"] == "fresh"
        ):
            return "verified_collection", "Individual issuance has been checked for this source's stated scope."
        if not issuance["issued_records_seen"]:
            return "partial", "The latest check has no individual issued rows to show for the checked source."
        return "partial", "The current set of individual issued permits is only partly verified."
    if name in _MSD_SERVICE_AREAS:
        return "district_service", "The district issues building permits for this area."
    if name in CACHE_COUNTY_SERVICE_AREAS:
        return "county_service", "Cache County issues building permits for this area."
    if name in _EXPORT_GAPS:
        return "historical_snapshot", _EXPORT_GAPS[name][0]
    if name in _LOOKUP_GAPS:
        return "lookup_only", _LOOKUP_GAPS[name][0]
    if name in _UNVERIFIED_LOCAL_ISSUANCE:
        return "source_unverified", _UNVERIFIED_LOCAL_ISSUANCE[name][0]
    if retained:
        return "historical_snapshot", "Retained permits are searchable. Current individual issued-permit collection is unverified."
    if candidate:
        return "source_unverified", "An agency source is identified. Its current individual issued-permit coverage is unverified."
    return "not_researched", "An official source for current individual issued permits has yet to be identified."


def _current_count_status(coverage: str, issuance: dict, current: int) -> str:
    if coverage in {"district_service", "county_service"}:
        return coverage
    if coverage == "failed":
        return "failed_refresh"
    if issuance.get("issuance_status") == "incomplete":
        return "incomplete_refresh"
    if coverage == "stale":
        return "stale"
    if current:
        return "observed"
    if issuance.get("verified_zero_issuance"):
        return "verified_zero"
    if issuance.get("issued_month_records_seen") and issuance["issued_month_records_seen"] == issuance.get("issued_records_seen"):
        return "issue_day_unreported"
    if issuance.get("issued_records_seen"):
        return "no_qualifying_rows"
    if issuance:
        return "no_collected_rows"
    return "unverified"


def _coverage_details(name: str, statuses: list[dict], retained: int, current: int, projects: int) -> dict:
    sources = _INVENTORY["candidate_sources"]
    issuance_sources = [s for s in statuses if "issued_permits" in s["record_kinds"]]
    issuance = max(issuance_sources, key=lambda s: (
        s["technical_status"] == "ok" and s["issuance_status"] == "ok" and s["freshness_status"] == "fresh",
        bool(s["current_issued_leads"]), s["last_issuance_success_at"] or "",
    ), default={})
    project_sources = [s for s in statuses if set(s["record_kinds"]) & {"project_activity", "building_applications"}]
    project_source = next((s for s in project_sources if s["technical_status"] == "ok"), None)
    scope, gap = _issuance_coverage(name, issuance, retained, bool(sources.get(name) or statuses))
    gap_note, next_step, issuance_url = (_EXPORT_GAPS.get(name) or _HISTORICAL_SOURCES.get(name)
                                         or (None, None, None))
    if name in _HISTORICAL_SOURCES and not issuance:
        gap = gap_note
    if not issuance:
        local_gap = _LOOKUP_GAPS.get(name) or _UNVERIFIED_LOCAL_ISSUANCE.get(name)
        if local_gap:
            issuance_url = local_gap[1]
            next_step = "Obtain the agency's date-bounded register with individual permit numbers, issue dates, and work types."
    if scope in {"district_service", "county_service"}:
        provider, _, issuance_url = _SERVICE_PROVIDER_ROWS[name]
        next_step = f"Check {provider}'s service-area records and source freshness."
    if scope == "verified_collection":
        gap = issuance.get("coverage_scope_note") or _INVENTORY["notes"].get(name) or gap
        next_step = None
    elif next_step is None:
        if issuance.get("coverage_next_step") and scope == "partial":
            next_step = issuance["coverage_next_step"]
        elif scope == "failed":
            next_step = "Restore access and validate the next official issued-permit refresh."
        elif scope == "stale":
            next_step = "Verify the next dated official report for the missing period."
        elif issuance:
            next_step = "Reconcile the checked source with an official report for the same dates and permit types."
        elif scope == "lookup_only":
            next_step = "Test bounded retrieval or obtain a dated issued-permit register from the building department."
        else:
            next_step = "Identify the responsible building office and verify an official register with dated individual permits."
    if scope != "verified_collection":
        local_note = _INVENTORY["notes"].get(name) if not gap_note and not issuance_url else None
        supplement = gap_note if gap_note and scope != "historical_snapshot" else local_note
        gap = f"{gap} {supplement}" if supplement else gap
        if project_sources and not issuance:
            gap = f"{gap} The configured source provides planning or project activity."
    checks = {s["technical_status"] for s in statuses}
    technical = next(iter(checks)) if len(checks) == 1 else "partial" if checks else "not_configured"
    acquisition = (
        "verified_collection" if scope == "verified_collection" else
        scope if scope in {"district_service", "county_service"} else
        "export_needed" if (name in _EXPORT_GAPS and (not issuance or name != DISTRICT))
        or (not issuance and (name in _UNVERIFIED_LOCAL_ISSUANCE or name in _LOOKUP_GAPS))
        or any(s["source_kind"] == "agency_permit_export" for s in issuance_sources) else
        scope if scope in {"lookup_only", "not_researched"} else
        "source_unverified" if not issuance else scope
    )
    legacy_status = ("live" if scope == "verified_collection" else "export_needed" if acquisition == "export_needed"
                     else "partial" if statuses or retained else "source_unavailable")
    planning_status = (
        "check_failed" if project_sources and not project_source and any(s["technical_status"] == "error" for s in project_sources)
        else "available" if projects or any(s["project_records_seen"] for s in project_sources)
        else "no_records" if project_source else "not_collected"
    )
    return {
        "coverage_status": legacy_status,
        "source_status": (issuance or project_source or next(iter(statuses), {})).get("status"),
        "issuance_coverage": scope, "issuance_label": _ISSUANCE_LABELS[scope],
        "acquisition_status": acquisition, "technical_status": technical, "planning_status": planning_status,
        "issuance_technical_status": issuance.get("technical_status", "not_configured"),
        "current_count_status": _current_count_status(scope, issuance, current),
        "issuance_source_url": issuance.get("source_url") or issuance_url,
        "planning_source_url": (project_source or next(iter(project_sources), {})).get("source_url"),
        "access_method": "lookup_only" if name in _LOOKUP_GAPS or name == "Salt Lake City" else None,
        "report_scope": issuance.get("report_scope"),
        "observed_issuance_start": issuance.get("oldest_permit_date"),
        "observed_issuance_end": issuance.get("newest_permit_date"),
        "verified_coverage_start": issuance.get("verified_coverage_start"),
        "verified_coverage_end": issuance.get("verified_coverage_end"),
        "last_issuance_success_at": max(filter(None, (s["last_issuance_success_at"] for s in issuance_sources)), default=None),
        "last_success_at": max(filter(None, (s["last_success_at"] for s in statuses)), default=None),
        "gap": gap, "next_step": next_step,
        "source_url": issuance.get("source_url") or issuance_url or (project_source or {}).get("source_url") or sources.get(name),
    }


def known_authorities() -> set[str]:
    return set(_INVENTORY["county"]) | set(_INVENTORY["municipality"]) | _MSD_SERVICE_AREAS.keys() | {DISTRICT}


def canonical_issuer_id(name: str) -> str:
    # MSD Building Services and the municipal directory refer to the same place.
    # Keep the published jurisdiction names and permit keys intact.
    return "UT:" + ("Magna" if name == "Magna City" else name).upper()


def planning_collectors() -> list[PlanningNoticeCollector]:
    return [PlanningNoticeCollector(name, body, _INVENTORY.get("planning_attachments", {}).get(name))
            for name, body in _INVENTORY["planning_bodies"].items()]


def write_coverage(data_dir: Path, source_status: list[dict], permits: list[Permit], projects: list[Permit],
                   current_keys: set[str], generated_at: str, *, retained_keys: set[str] | None = None,
                   applications: list[Permit] | None = None) -> list[dict]:
    health = defaultdict(list)
    for entry in source_status:
        normalized = normalize_source_health(entry, generated_at)
        health[normalized["issuing_authority"]].append(normalized)
    issued = Counter()
    issued_by_type = defaultdict(Counter)
    current_by_type = defaultdict(Counter)
    agency_permit_types = defaultdict(Counter)
    latest = {}
    oldest = {}
    monthly_issued = Counter()
    latest_month = {}
    for permit in permits:
        if permit.has_issue_date and permit.issued_date:
            latest[permit.jurisdiction] = max(latest.get(permit.jurisdiction, ""), permit.issued_date)
            oldest[permit.jurisdiction] = min(oldest.get(permit.jurisdiction, permit.issued_date), permit.issued_date)
        if month := permit.issued_month:
            latest_month[permit.jurisdiction] = max(latest_month.get(permit.jurisdiction, ""), month)
            if permit.qualifies:
                monthly_issued[permit.jurisdiction] += 1
        if permit.has_verified_issuance:
            if permit.permit_type:
                agency_permit_types[permit.jurisdiction][permit.permit_type] += 1
            if permit.qualifies:
                issued[permit.jurisdiction] += 1
                issued_by_type[permit.jurisdiction][permit.classification] += 1
        if permit.key in current_keys:
            current_by_type[permit.jurisdiction][permit.classification] += 1
    current = Counter(p.jurisdiction for p in permits if p.key in current_keys)
    retained = Counter(p.jurisdiction for p in permits if retained_keys and p.key in retained_keys)
    activity = Counter(p.jurisdiction for p in projects)
    application_counts = Counter(p.jurisdiction for p in (applications or ()))
    rows = []
    authorities = {
        "county": set(_INVENTORY["county"]) | {p for p in health if p.endswith(" County")},
        "municipality": set(_INVENTORY["municipality"]) | _MSD_SERVICE_AREAS.keys() |
                        {p for p in health if p != DISTRICT and not p.endswith(" County")},
        "district": {DISTRICT},
    }
    for authority_type, names in authorities.items():
        for name in sorted(names):
            statuses = health[name]
            details = _coverage_details(name, statuses, issued[name], current[name], activity[name])
            service_provider, service_area, _ = _SERVICE_PROVIDER_ROWS.get(name, (None, None, None))
            historical = details["issuance_coverage"] == "historical_snapshot"
            counties = [name] if authority_type == "county" else (
                ["Salt Lake County"] if name == DISTRICT or name in _MSD_SERVICE_AREAS
                else _INVENTORY["municipal_counties"].get(name, [])
            )
            rows.append({
                "name": name, "canonical_issuer_id": canonical_issuer_id(name), "type": authority_type, "counties": counties,
                "service_provider": service_provider,
                "service_area": service_area,
                "issued_records": issued[name], "current_issued": current[name],
                "issued_month_records": monthly_issued[name],
                "latest_issued_month": max(filter(None, [latest_month.get(name), *(s.get("latest_issued_month") for s in statuses)]), default=None),
                "retained_current_issued": retained[name], "planning_records": activity[name],
                "application_records": application_counts[name],
                "issued_by_type": dict(issued_by_type[name]), "current_by_type": dict(current_by_type[name]),
                "observed_permit_types": dict(agency_permit_types[name]),
                "retained_issuance_start": oldest.get(name) if historical else None,
                "retained_issuance_end": latest.get(name) if historical else None,
                "latest_issuance": max(filter(None, [latest.get(name), *(s.get("newest_permit_date") for s in statuses)]), default=None),
                **details,
            })
    (data_dir / "coverage.json").write_text(
        json.dumps({"schema_version": 2, "contract_version": CONTRACT_VERSION, "generated_at": generated_at,
                    "as_of_date": mountain_date(generated_at).isoformat(), "jurisdictions": rows}, indent=2), encoding="utf-8",
    )
    return rows
