# Source Notes

The MVP intentionally uses public, official government sources and does not automate logins, solve CAPTCHAs, or bypass access controls.

## Statewide expansion

The shared collector session limits each connection attempt to 12 seconds and retries connection failures once. The individual report download timeouts still govern reads. This bounds delays from unreachable sites and lets the pipeline retain accepted data with a source failure status. The observed December 5 hosted run spent over 16 minutes across repeated connection failures at separate municipal sites. [Hosted run](https://github.com/destrynielsen-maker/utah-construction-intelligence/actions/runs/47615846308)

The coverage page lists the 29 county governments and municipalities in the [Utah Public Notice directory](https://www.utah.gov/pmn/), alongside live collection status. County sources generally cover the county government's own permits or land-use decisions. City issuance is tracked separately.

County filtering uses the [Utah Geospatial Resource Center’s municipal boundaries](https://gis.utah.gov/products/sgid/boundaries/municipal/). Cross-county cities appear under each county shown in the boundary data. Four public-notice entries have no matching current municipal boundary in that dataset and remain listed in the statewide view.

The [Ogden City Recorder archive](https://www.ogdencity.gov/1944/Building-Permits?bidId=) publishes individual monthly permit forms. The collector checks linked editions intersecting the latest 90 days every 48 hours and uses the printed issue date and status, with a page link for every accepted permit. The December 5 check found September and October reports, with November and December unlinked. Readable forms are a subset of the archive. [Ogden edition reconciliation](OGDEN_REPORT_WINDOW.md)

[South Salt Lake](https://sslc.gov/Archive.aspx?AMID=44) publishes individual permit rows in monthly reports. The collector checks the three latest reports daily and reconciles the printed totals and dates. The October report lists the VA clinic at 3711 S State Street (`CBP26-414`, $41,966,061.11). The [Department of Veterans Affairs project announcement](https://www.va.gov/salt-lake-city-health-care/news-releases/va-salt-lake-city-breaks-ground-on-new-south-salt-lake-clinic/) identifies Layton Construction as general contractor.

Official planning agendas are checked daily in jurisdictions where the state directory and recent project records were verified. The planning page keeps hearing dates, case numbers, parcels, street addresses, and explicitly approximate locations as listed. A future hearing is shown as scheduled. Hearing items stay out of issued-permit leads, builder rankings, permit valuation totals, and RSS. A source awaiting usable evidence remains identified as a gap on the coverage page.

### Additional records checked December 5, 2026

- [Cedar City](https://www.utah.gov/pmn/files/1520925.pdf) publishes the site or intersection in its hearing attachment. [Tooele County’s ranch housing staff report](https://www.utah.gov/pmn/files/1521547.pdf) lists case CUP 2026-161 and parcel 06-039-0-0005. [Utah County’s public agenda](https://www.utah.gov/pmn/sitemap/notice/1120879.html) identifies a proposed zoning change by township, range, and section.
- [Washington County](https://www.utah.gov/pmn/sitemap/notice/1128527.html) lists a parcel-specific road realignment hearing. [Davis County](https://www.utah.gov/pmn/sitemap/notice/1109387.html) lists a parcel-specific boundary line case. Both are planning activities.
- Syracuse checks its Planning Commission agenda archive daily and reads the city's Utah Public Notice postings when the archive cannot supply usable records. The November 17 notices agree on three site-specific hearings, including Chick-fil-A at 2972 W 1700 S. The December 1 hearing concerns an existing fuel center revision and yields no qualifying planning record. [City archive](https://www.syracuseut.gov/AgendaCenter/Planning-Commission-3) · [State archive](https://www.utah.gov/pmn/sitemap/publicbody/361.html) · [November 17 notice](https://www.utah.gov/pmn/sitemap/notice/1121385.html) · [December 1 notice](https://www.utah.gov/pmn/sitemap/notice/1125303.html)
- The [Salt Lake City public permit archive](https://maps.slc.gov/server/rest/services/Accela/Accela_Permits_v2/MapServer/1) supplied six individually reviewed 2024 new-building permits for a one-time history import. Their labels show the reported Type VB or Type IIIB and link to the original record. The city's current individual lookup is [Accela](https://www.slc.gov/buildingservices/how-to-research-building-permits-online/). The archive stopped advancing in February 2025 and remains outside current leads and RSS.

## Provo

**Primary source:** Provo City public ArcGIS `DevServ/CurrentProjects/MapServer/1` (Building Permits).

Source directory:
`https://gispublicweb.provo.gov/arcgis/rest/services/DevServ/CurrentProjects/MapServer/1`

The public layer exposes structured fields including:

- Date Issued
- Permit Number
- Name
- Type
- Building Use
- Street Address
- Number of Units
- Total Valuation
- Contractor Name
- Status

Building-use codes are useful for first-pass classification:

- `SFR` — Single Family Residential
- `MFR`, `COT`, `TFR` — Multi Family Residential
- `COM`, `IND`, `INS`, `MED` — Commercial-style categories

The `.gov` MapServer restored access after the `.org` host stopped responding. The collector uses exact permit-number evidence links, captures available date-entered and finalized values, and preserves previously collected permit identifiers.

## Permit portal links

The [Provo CityView portal](https://www.provo.gov/CityViewPortal), [Orem CityInspect](https://orem.cityinspect.com/login), and [Summit County eProcess360](https://summit.co.ut.eprocess360.com/login/link/dashboard) are the agency permit sites. Application detail access depends on the agency and the signed-in account. The issued-permit detail page links to the agency portal first and labels the public GIS response or permit report as evidence. Orem and Summit County report links open to the page that lists the record when available.

## Orem

**Landing page:** `https://orem.gov/buildingsafety/`

Orem publishes a cumulative current-year permit-statistics PDF and monthly permit reports. The cumulative report is preferred because the collector can rediscover the current URL from the Building Safety page instead of hard-coding a month.

Observed columns in the 2026 report:

- Date
- Permit #
- Permit Type
- Builder
- Site Address
- Valuation

The PDF is text-based. The parser uses PDF word coordinates and the stable column bands rather than OCR.

High-confidence MVP new-build types include:

- `Single Family Dwelling`
- `Town Homes`
- `New Commercial Bldg`
- `New Commercial Building`

## Summit County

**Issued permits:** `https://www.summitcountyutah.gov/558/Issued-Building-Permits`

Observed columns:

- Permit Issued
- Permit Number
- Project Type
- Area
- APN
- Address

The report explicitly identifies useful categories including:

- `Residential: Single Family Detached (New Construction) (IRC)`
- `Residential: New Single Family Detached (IRC)`
- `Residential: New Single Family Attached (Duplex) (IRC)`
- `Residential: Multi-Family (Apartments or Condominiums) (IBC)`

Commercial records are less explicit about whether a permit is ground-up. The MVP therefore promotes only structural commercial signals such as shell buildings and parking garages, and marks those as **MEDIUM** new-construction confidence.

The current county PDF uses wider columns than the earlier report. The collector reads the column headings from the PDF and links to the page that lists the permit. The report checked December 2, 2026, had a November 18 update label and individual issue dates through October 31. Summit's issuance feed is marked stale until its issue dates advance.

## Polling behavior

The default GitHub Actions schedule runs every six hours. That cadence is intentionally conservative. Orem and Summit County documents may update less frequently; polling does not imply the underlying government data is real-time.

If a source fails, the pipeline records a source error, keeps historical permits, and continues with other sources.

Source health reports project activity separately from actual permit issue dates. RSS and current builder rankings use permits found in the latest successful collection from sources whose issued dates meet their freshness threshold. Historical, closed, and project records remain available through the dashboard's record-stage filter.

## IBC construction type

Check the official permit record for the International Building Code construction type during source onboarding and permit verification. For priority commercial and multifamily leads, also look for a publicly available building-department plan or code summary when the permit feed omits it. Match the permit number or the exact project, address, and building or phase shown on the document.

Record the explicit type and subtype with its government evidence URL. Use the approved building plans or the issued permit as evidence for an issued lead. A planning packet may describe a proposed design. Keep that designation with the planning record until the building department's approval or permit confirms it. Leave the field unreported when the source omits it, leaves multiple types unresolved, or provides only a work category, occupancy, framing material, or risk category.

The scheduled job checks dedicated construction-type fields and clearly labeled values already present in collected records. Dashboard results, permit details, CSV exports, and RSS can display the value. Permit details show **Not reported** when no value is available.

The Provo GIS layer and the Orem and Summit County permit reports omit this field. Provo's August 26, 2026 [Wymount planning approval](https://www.utah.gov/pmn/files/1482677.pdf) confirms the site plan without an IBC designation. An [older Salt Lake City twin-home permit](https://maps.slc.gov/server/rest/services/Accela/Accela_Permits_v2/MapServer/1/query?where=PermitNumber%3D%27BLD2022-00828%27&outFields=PermitNumber%2CProjectName%2CConstructionType%2CPermitIssuance&returnGeometry=false&f=pjson) explicitly lists V-B. That GIS layer's issue dates end in February 2025.

## Source repairs checked December 3, 2026

- Spanish Fork uses the city's [official Planning Commission notices](https://www.utah.gov/pmn/sitemap/publicbody/6.html). The old City CMS project-list endpoint timed out. The December 2 agenda identifies site-specific development cases at 750 South 2000 East and 1700 West 1900 South.
- [Eagle Mountain](https://www.utah.gov/pmn/sitemap/notice/1126411.html) and [Payson](https://www.utah.gov/pmn/sitemap/notice/1125109.html) use the individual notice descriptions when index titles omit project specifics. Their December 8 and 9 dates are scheduled hearings.
- American Fork's project inventory and public notices refresh independently. The city links to a July 2026 project inventory with 70 collected records across construction, application review, and approval pending pickup. Its latest project activity is June 30, 2026. The listing is checked daily so it can pick up a replacement PDF when the city posts one. If the city listing is unavailable, the collector checks the last known official PDF, and a failed document check retains the previous records and their activity dates. [City inventory listing](https://www.americanfork.gov/1219/Active-and-Pending-Projects)
- American Fork's city and state notices are checked every 12 hours. The state site confirmed the November 18 NBFF and JANFRAN Properties and December 2 Payne Properties hearings. These show planning activity. No individual issued permits are verified by these sources or published to RSS. [November 18 hearing](https://www.utah.gov/pmn/sitemap/notice/1121057.html) · [December 2 hearing](https://www.utah.gov/pmn/sitemap/notice/1124635.html)
- Highland and Fruit Heights capture site-specific hearings or plat reviews. [Highland notice](https://www.utah.gov/pmn/sitemap/notice/1123737.html) · [Fruit Heights notice](https://www.utah.gov/pmn/sitemap/notice/1118095.html)
- [Summit County planning notices](https://www.utah.gov/pmn/sitemap/publicbody/1503.html) provide dated hearings. Its separate permit report still ends October 31 and its live permit portal requires sign-in. [Cedar Hills](https://www.utah.gov/pmn/sitemap/publicbody/434.html) canceled its August through November Planning Commission meetings. The latest project-specific items found remain July 14.
