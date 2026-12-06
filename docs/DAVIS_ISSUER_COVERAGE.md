# Davis County building-permit issuer checks

Checked December 5, 2026, Mountain Time. The 8:42 p.m. production snapshot had zero collected issued permits for the six issuers below. Their current issuance remains unverified.

Davis County's Recorder explains that the governing authority for a property issues its building permits. Use the municipal issuer for city-issued records and Davis County Planning and Zoning for county-issued records. The county's inspection referral list includes other building departments, including Farmington, Kaysville, and Syracuse. Record the issuing agency even when a different department performs an inspection. [County Recorder](https://www.co.davis.ut.us/recorder/home) · [County Building Permits](https://www.co.davis.ut.us/ced/planning/building-permits)

| Issuer | Published planning rows | Official paths checked |
|---|---:|---|
| Davis County | 1 | The county's linked iWorQ application and existing-permit search returned HTTP 403. A permit-title search of the county's public ArcGIS feature and map services returned no matches. [Building Permits](https://www.co.davis.ut.us/ced/planning/building-permits) · [iWorQ portal](https://daviscounty.portal.iworq.net/portalhome/daviscounty) |
| Layton | 18 | The building division's CityInspect link opens account registration. The public Public Works developments layer has project permit references and pre-construction dates. Official building-issue dates and issuer coverage remain unverified. [Building Division](https://www.laytoncityutah.gov/LC/cd/buildingdivision) · [Developments layer](https://www.laytoncity.org/arcgis109/rest/services/PublicWorks/Developments/FeatureServer/0) |
| Bountiful | 0 | The building department's CityInspect link opens account registration. The city archive lists financial documents, budgets, and newsletters. An issued-permit register remains unverified. [Building Department](https://www.bountiful.gov/177/Building) · [City archive](https://www.bountiful.gov/Archive.aspx) |
| Farmington | 14 | The city's building applications page links a separate Farmington iWorQ tenant. The tenant returned HTTP 403 and anonymous issuance retrieval remains unverified. [Building Applications and Forms](https://www.farmington.utah.gov/192/Building-Applications-Forms) · [Farmington iWorQ portal](https://farmingtonut.portal.iworq.net/portalhome/farmingtonut) |
| Kaysville | 6 | The CityInspect link opens account registration. The city's public Current Construction Projects GIS has five location features and five area features with project estimates and status. Its latest layer edits are from 2025, and the layer schemas have no issued-permit number or issue-date fields. [Building Permits](https://www.kaysville.gov/182/Building-Permits) · [City GIS index](https://www.kaysville.gov/170/GIS-Mapping) · [Current Projects layers](https://services6.arcgis.com/jNJsTVKNm7P5tVbm/arcgis/rest/services/Current_Projects_view/FeatureServer) |
| Syracuse | 8 | The building department's CivicReview link loads a building application form. The city's Google Earth map describes development projects. Its January 27, 2026 council packet aggregates January–September 2025 permits and identifies no individual rows. [Building Department](https://www.syracuseut.gov/160/Building) · [Project map notice](https://www.syracuseut.gov/m/newsflash/home/detail/389) · [Council packet, page 105](https://www.syracuseut.gov/AgendaCenter/ViewFile/Agenda/_01272026-734#page=105) |

An anonymous Layton query returned 177 features with a nonblank `Permit_Number`. Adams Court (`190606-1`) shows Final Acceptance and a June 6, 2019 pre-construction date. Villas at Harmony Place Phase 8 (`190103-1`) shows Final Acceptance and a January 3, 2019 pre-construction date. These are development milestones. The layer also has GIS creation and edit timestamps, whose meanings differ from permit issuance. [Count query](https://www.laytoncity.org/arcgis109/rest/services/PublicWorks/Developments/FeatureServer/0/query?where=Permit_Number%20IS%20NOT%20NULL%20AND%20Permit_Number%20%3C%3E%20%27%27&returnCountOnly=true&f=json) · [Sample query](https://www.laytoncity.org/arcgis109/rest/services/PublicWorks/Developments/FeatureServer/0/query?where=Permit_Number%20IS%20NOT%20NULL%20AND%20Permit_Number%20%3C%3E%20%27%27&outFields=OBJECTID,NAME,Status,ADDRESS,Permit_Number,PRE_CON_DATE&resultRecordCount=4&returnGeometry=false&f=json)

The Syracuse packet reports 54 home permits and 471 total permits for Kaysville, and 99 home permits and 587 total permits for Syracuse, across January–September 2025. Those aggregate figures describe the stated historical period. Current new-building coverage requires dated individual records from each city. [Council packet, page 105](https://www.syracuseut.gov/AgendaCenter/ViewFile/Agenda/_01272026-734#page=105)

## Additional Davis County cities

The December 5, 2026, 11:23 p.m. Mountain Time production snapshot contained 21 planning records across these six cities and zero collected issued permits. Each city still needs an official register or export to verify individual issuance.

| Issuer | Published planning rows | Official paths checked |
|---|---:|---|
| Clearfield | 5 | The city links a CivicReview application form. An anonymous search of the city's ArcGIS catalog returned zero items with a permit title or building-permits tag. The catalog contains development, subdivision, public notice, and zoning maps. [Community Development](https://clearfield.city/business-development/) · [Public GIS search](https://clearfield.maps.arcgis.com/sharing/rest/search?f=json&q=orgid%3Av0kJH5eNqLU1DwuT%20AND%20%28title%3Apermit%20OR%20title%3Apermits%20OR%20tags%3Abuilding-permits%29) |
| Clinton | 3 | The building division directs applicants to CityInspect. The tenant returned a sign-in page, and the city archive has no issued-permit category. [Building Division](https://www.clinton.utah.gov/2164/Building) · [CityInspect](https://clinton.cityinspect.com/login) · [City archive](https://www.clinton.utah.gov/Archive.aspx) |
| Centerville | 4 | The city accepts electronic application forms by email. Its financial report counts 39 building permits in fiscal 2025 in a category that includes remodels. The report gives aggregate counts. [Building and Renovating](https://www.centervilleutah.gov/living-here/building-and-renovating/) · [Financial report, page 116](https://www.centervilleutah.gov/media/q5kb35tz/acfr-fy2025.pdf#page=116) |
| North Salt Lake | 5 | CityInspect returned a sign-in page. Council minutes report 492 building permits issued in calendar 2025 and give no permit numbers or individual issue dates. [Building Department](https://www.nslcity.gov/153/Forms) · [CityInspect](https://nsl.cityinspect.com/login) · [Council minutes, page 84](https://www.utah.gov/pmn/files/1385341.pdf#page=84) |
| West Point | 4 | CityInspect requires an account. A planning packet reports 457 building permits across 19 developments in aggregate. Its development table gives no individual permit numbers or issue dates. [Building Department](https://www.westpointutah.gov/departments/building) · [CityInspect](https://westpoint.cityinspect.com/login) · [Planning packet, page 23](https://www.westpointutah.gov/AgendaCenter/ViewFile/Agenda/_05142026-407#page=23) |
| South Weber | 0 | The city accepts applications through CivicReview and provides status access through a project-specific link sent by email. An inspection-services proposal discusses monthly reports for the city and includes no issued-permit register. [City forms](https://southwebercity.gov/forms/) · [Council packet, page 185](https://southwebercity.gov/wp-content/uploads/00-CC-2025-06-10-Packet-Updated.pdf#page=185) |

## Draft closed-month request

Use a separate request for each issuing agency. The sample uses November 2026, a closed month at the time of this review. Submission requires separate approval. [Utah permit export request guidance](OFFICIAL_EXPORT_REQUESTS.md)

| Issuer | Official records-request route |
|---|---|
| Davis County | [Clerk's public records instructions](https://www.co.davis.ut.us/clerk/record-requests/public-records) |
| Layton | [City Recorder's records request](https://www.laytoncityutah.gov/LC/Government/RecordRequest) |
| Bountiful | [City directory, Recorder and Records Requests](https://www.bountiful.gov/165/Bountiful-City-Phone-Directory) |
| Farmington | [City Recorder's request instructions](https://www.farmington.utah.gov/187/Request-a-Record) |
| Kaysville | [City records request instructions](https://www.kaysville.gov/421/Government-Records-Access-Management-Act) |
| Syracuse | [City records request instructions](https://syracuseut.gov/257/Government-Records-Access-Management-Act) |
| Clearfield | [City records request portal](https://clearfieldcityut.nextrequest.com/) |
| Clinton | [City records request instructions](https://www.clinton.utah.gov/2255/Records-Request) |
| Centerville | [City records request form](https://forms.centervilleutah.gov/City-Records-Request/Centerville-City-Government-Records-Request) |
| North Salt Lake | [City records request instructions](https://www.nslcity.gov/117/GRAMA-Request-Form) |
| West Point | [City Recorder's records request instructions](https://www.westpointutah.gov/departments/administration/city-recorder/request-for-records) |
| South Weber | [City records request form](https://southwebercity.gov/wp-content/uploads/recordrequestform-1.pdf) |

**Subject — Existing register of building permits issued November 1–30, 2026**

Please provide the existing public building-permit register, export, or monthly issued-permit report for **[issuing agency]** for November 1 through November 30, 2026, inclusive, by official permit issue date. Please identify the jurisdictions or service areas covered by the report. The purpose is to document local construction activity and make public permit information easier to research.

Please include all building work types in the existing report, with official permit number, issuing agency, issue date, site address, permit type and work description, and current official status where publicly available. Please include any public application, inspection or completion dates, contractor and role, valuation, area, dwelling units, and official record URL already present. If the export contains applications or planning rows, retain their original statuses and dates. Please omit personal contact details, private materials, and exempt records.

An existing CSV or Excel export is preferred. A public file link or the report's current format is also useful. Please include any existing field definitions and matching monthly totals by work type so the individual rows can be reconciled. Does your agency publish or distribute this same register on a regular basis? Please include its publication schedule and reuse terms where available. If fees would apply, please send a written estimate for review before beginning billable work.

Reconcile a received file by issuer, permit number, issue period, and work-type totals before publishing records or claiming a verified period. [Agency permit-register import guide](AGENCY_PERMIT_REGISTERS.md)
