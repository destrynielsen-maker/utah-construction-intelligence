# Utah public permit data

The public JSON datasets advertise `contract_version` and, where they use a reporting window, `as_of_date`. The reporting day is the calendar date in America/Denver at generation time. For the current issuance view, the interval starts 90 days before that date and includes both endpoints. Browser date filters use the same publication day and preserve official date-only values. Observation and publication timestamps include an offset.

| Dataset | Scope |
|---|---|
| `data/permits.json` and `data/permits.csv` | Searchable construction records, with `record_kind` and `record_stage`. Filter to `building_permit` for issuance history or to `current_collection` for current qualifying permits. Retained records have `retained_issuance` and are excluded by the recent-check filter. |
| `data/applications.json` and `data/applications.csv` | Direct building applications, including older recorded states. `status` is the last reported official status and does not establish current activity. |
| `data/planning.json` and `data/planning.csv` | Planning cases, hearings and reported development activity in the planning view. The legacy JSON `archived_applications` property retains compatible lookups. |
| `data/permit_events.json` and `data/permit_events.csv` | Persisted accepted changes for publicly visible permits and applications. |
| `data/sources.json` and `data/sources.csv` | Collection checks, accepted scope, observation dates, last known good volume, and report limitations. |
| `data/coverage.json` and `data/coverage.csv` | Geographic inventory, source and service-area information, and separately described planning and individual issuance coverage. |
| `data/builders.json` | Rollups for exactly reported contractor names within collected current issuance. The dataset reports named and unreported-contractor populations and retained issuance. |

## Identity, dates, and evidence

`key` and RSS GUIDs use the published issuer and official permit number. `canonical_issuer_id` connects coverage identity with record identity while preserving legacy names and keys. The district service list and city directory refer to Magna and Magna City as the same place. Its building services come from Greater Salt Lake MSD. The district is the legal issuer for its Cityworks records. JSON and CSV record `district_service_area` separately, and coverage includes links to the corresponding district service-area filter. A mailing city or service provider alone does not establish the legal issuer on an individual record.

`official_status` is retained as reported. `normalized_stage` is the source-supported interpretation of that status and official dates. Use `issue_date` for issuance and `activity_date` with `activity_date_type` for events such as an application filing, hearing, or observation of a project list. The legacy JSON `issued_date` property still holds the stored activity value on nonissued rows for older consumers. All record CSVs leave their `issued_date` cells blank for those rows. Both the static files and the dashboard's filtered export use the documented field order.

Reported project valuation, numeric square footage, scope of measurement and separate evidence links are preserved. Inspection is explicitly unknown when the source supplies no fact. The agency portal may be a starting page. The published government record URL identifies a specific record when one was supplied, and the primary source URL may link to a GIS query or report page. Supplemental field evidence identifies its own source and observation date when available.

Events use stable IDs and distinguish an observed transition, observed field update, and explicit corrections where recorded. The official event date is nullable. An initial observation, a historical import, missing fields and a record dropping out of a report do not establish transitions. Filters, scope and publication counts do not measure total statewide production or construction purchasing authority.

[Greater Salt Lake MSD Building Services](https://www.msd.utah.gov/205/Building-Services)

When an official report confirms only the issue month, the permit gets an `issued_month` field such as `2026-11` and its day fields stay blank. These permits are searchable through All records and Current and historical issuance. Day filters, the current lead total and RSS use verified issue days. A later official issue day is accepted under the existing ID if it matches the previously verified month and site. [Springville report evidence](SPRINGVILLE_ISSUED_REPORTS.md)
