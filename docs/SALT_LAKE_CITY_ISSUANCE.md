# Salt Lake City building issuance acquisition

## December 17 planning recovery and issuance boundary

The [state’s City Planning Commission register](https://www.utah.gov/pmn/sitemap/publicbody/1274.html)
lists public meeting agendas. The collector checks the three newest listed agendas daily,
including amendments. This is partial planning coverage. The old open-house page returned
HTTP 403 and is excluded from polling. Accela remains on hold.

The [October 28 agenda](https://www.utah.gov/pmn/sitemap/notice/1116059.html) identifies the
QuikTrip requests and the Intermountain Health hospital work session. The [November 18
agenda](https://www.utah.gov/pmn/sitemap/notice/1120971.html) describes the 21 proposed
condominiums at The Hank and a separate map and plan amendment. The [December 9
agenda](https://www.utah.gov/pmn/sitemap/notice/1126122.html) describes the Smith Entertainment
Group development agreement request. These entries enrich five retained petition groups.
The agenda dates identify scheduled consideration only. No approval, permit issuance, or
construction start is established.

Original project keys, first observations, jobsite descriptions and earlier open-house
evidence are preserved. The six verified historical building records still end on
December 20, 2024. The current City issuance gap requires a separate agency register.

## Coverage and official routes

Salt Lake City Building Services issues building permits within Salt Lake City. A mailing address in Salt Lake City can fall outside that service area. Permit records for South Salt Lake, the Greater Salt Lake Municipal Services District and other separate issuers belong to their issuing authorities.

On December 5, 2026, the city's online permit research instructions and monthly reports index both loaded. Anonymous requests from the collection workspace to both the city-linked Accela landing page and the Accela Building search page returned HTTP 403 with a Cloudflare block response. The check stopped at that response. Query limits, date-filter meanings, pagination and completeness for a closed month remain unverified. The city instructions describe individual searches by address or permit number. [Official research guide](https://www.slc.gov/buildingservices/how-to-research-building-permits-online/) · [Accela landing page](https://aca-prod.accela.com/SLCREF/Welcome.aspx) · [Accela Building search](https://aca-prod.accela.com/SLCREF/Cap/CapHome.aspx?TabName=HOME&module=Building)

The newest listing on the official monthly index during this check was October 2026. The report gives 846 permits across all permit types and projects that account for 59 housing units. The separate building-permit lines show 65 commercial and 161 residential issuances. Those lines include building work beyond new construction, and the report separately lists quick-turnaround and mechanical, electrical and plumbing categories. It supplies no individual permits. Use totals only after aligning definitions, departments, permit types and dates with an official register. [Monthly index](https://www.slc.gov/buildingservices/home/building-services-monthly-reports/) · [October report, page 1](https://www.slcdocs.com/building/October_Report_2026.pdf#page=1)

The city GIS archive's latest known row is residential addition `BLD2023-07278`, issued February 21, 2025. The public query returned zero rows with `PermitIssuance` on or after March 1, 2025, and zero for October 2026. The monthly report's positive counts show that those GIS results reflect a collection gap. The dashboard's six retained qualifying city permits were issued in 2024. The planning page independently tracks city planning notices. **Verified current issued-permit period from Accela or an agency register: none.** [City GIS permit layer](https://maps.slc.gov/server/rest/services/Accela/Accela_Permits_v2/MapServer/1) · [Utah coverage](https://destrynielsen-maker.github.io/utah-construction-intelligence/coverage.html)

## Alternate public sources checked December 5

- Salt Lake City's open-data organization exposes a separate ActivePermitProjects service. Its eight layers describe public right-of-way permit types and roadway projects. The city describes the application as tracking design, construction and permitted work in the public right of way. It does not provide an individual building permit register. [City application description](https://www.arcgis.com/home/item.html?id=67d4fd0c099446ba840aff9a20d683c1) · [City feature layers](https://services.arcgis.com/mMBpeYj0vPFotzbe/arcgis/rest/services/ActivePermitProjects/FeatureServer/layers)
- The city's similarly named AccelaPermit feature service returns parcel, street, address and permit geometry layers. Its permit geometry layers have permit and action fields, without a building issue date. The GeoPlanner Building Permits layer supplies block-level permit counts. [City AccelaPermit layers](https://maps.slc.gov/server/rest/services/Accela/AccelaPermit/FeatureServer/layers) · [City GeoPlanner layers](https://services.arcgis.com/mMBpeYj0vPFotzbe/arcgis/rest/services/Permits_GeoPlanner_Datasets/FeatureServer/layers)
- The city's active building map layer was rechecked using the distinct official issue and application fields. Its newest available issue date remained February 21, 2025 and its November 2026 application query returned zero rows. The city directory links an archival scanned permit search. The city guide directs researchers to this document system for older records. [Active Building Permits layer](https://maps.slc.gov/server/rest/services/Accela/Accela_Permits_v2/MapServer/1) · [City data catalog](https://data.slc.gov/) · [City permit research instructions](https://www.slc.gov/buildingservices/how-to-research-building-permits-online/)

## December 6 verification case

The city's November 17 appeal records identify permit `BLD2026-04007` for Brix on Tenth, petition `PLNAPP2026-00937`. The applicant's November 3 submission says it pulled the permit on July 15, 2026. The City Attorney identifies the same permit and confirms a July 2026 impact-fee assessment. The brief lists 1544 South 900 West, and the meeting record gives approximately 1550 South 900 West. The hearing officer took the fee appeal under advisement. The public packet does not include the issued permit document or establish its official issue date, exact site address, valuation or authorized unit count. Use it as a verification sample for the requested register. [Applicant submission, page 1](https://www.slcdocs.com/Planning/Appeals%20Hearing%20Officer/2026/11.17.2026/PLNAPP2026-00937%20Appellant%20Submittal.pdf#page=1) · [City Attorney brief](https://www.slcdocs.com/Planning/Appeals%20Hearing%20Officer/2026/11.17.2026/PLNAPP2026-00937%20City%20Brief.pdf) · [Official hearing summary, page 1](https://www.slcdocs.com/Planning/Appeals%20Hearing%20Officer/2026/11.17.2026/11.17.2026SOA.pdf#page=1)

The monthly index still listed October 2026 as its latest edition. The separate `AccelaPermits` GIS endpoint reported that its service was stopped, and `accelaMapService2021` lists inspection districts and geographic reference layers. The city data catalog still links its historical permit search to Laserfiche. A recurring official register for current individual building issuance remains unverified. [Monthly reports index](https://www.slc.gov/buildingservices/home/building-services-monthly-reports/) · [Separate GIS endpoint](https://maps.slc.gov/server/rest/services/AccelaPermits/FeatureServer?f=pjson) · [Legacy map layers](https://maps.slc.gov/server/rest/services/accelaMapService2021/MapServer/layers) · [Laserfiche permit history](https://webdme.slcgov.com/BldgPermitHistory/)

## Draft records request for review

**Subject — Salt Lake City Building Services permit issuance register, January 1, 2025 onward**

Please provide the existing electronic Accela Building Services permit issuance register for permits issued by Salt Lake City on or after January 1, 2025 through the latest complete reporting date. Please include existing records for all building permit work types so that categories can be reconciled before filtering for new construction. A CSV or XLSX export is preferred.

For the first sample, please provide the entire closed period from October 1 through October 31, 2026, based on the official permit issue date. Please identify the categories and departments the register includes and excludes. If available, please include the official unfiltered counts by permit type and work scope or describe how the October monthly report counts relate to this export. Please give the extract date and reporting period.

Please provide the following existing public fields where available. Include the official permit number as text, issuing authority, permit type, work type or description, project name, site address, official issue date and permit status, application and inspection dates, completion date, building use and explicitly identified construction type, permit valuation, building area and its measurement scope, authorized dwelling units, reported contractor and role, and a public record-specific link. If an existing permit table has child rows for addresses or units, please identify the parent permit key and whether quantities apply to an individual child or the full permit.

Please include any existing guidance on status values, the difference between application, issue and export dates, cancellation or correction handling, and whether a recurring export or approved public API already exists. Please omit sensitive application materials and private contact information. If any fee or reuse conditions apply, please provide them and a sample of the data before any billable work.

[City public records portal](https://saltlakecityut.justfoia.com/publicportal/home/newrequest)

## Preview the requested format

The proposed CSV contains only a header row. The example manifest lives under documentation and uses a placeholder extract date and official guide link. Preview in a separate folder from production data.

```sh
preview_dir=$(mktemp -d)
mkdir -p "$preview_dir/data/agency-exports"
cp docs/examples/salt-lake-city/agency-exports.example.json "$preview_dir/data/agency-exports.json"
cp docs/examples/salt-lake-city/salt-lake-city-permits.example.csv "$preview_dir/data/agency-exports/"
PYTHONPATH=src python -m utah_permits.agency_exports --root "$preview_dir" "Salt Lake City"
```

The example preview should report zero accepted rows and zero new IDs. For a supplied register, replace the example file, map each field to its actual unambiguous header, and use the actual published or received date and official export link. Preserve numbers as text, align ISO or US-format date-only fields with agency definitions, and quarantine conflicts. Leave unavailable optional columns unmapped. Treat status, official issue date and independently identified building work as separate evidence. Map contractor names only from verified contractor fields. Use a record link only when it opens the specific permit.

Before enabling an export, reconcile October's raw and unique counts by work type and official issue date against agency totals for the same scope. Record exclusions, duplicate or child rows, unresolved conflicts and exact bounds. Verify sample records in the city's official interface or against supporting evidence the city supplies. Preserve existing keys across overlaps. Report historical backfills and the newest verified issued period separately. Then validate in a distinct hosted run before a production publication. [Importer documentation](AGENCY_PERMIT_REGISTERS.md)
