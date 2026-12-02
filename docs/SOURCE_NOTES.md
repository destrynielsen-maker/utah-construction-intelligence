# Source Notes

The MVP intentionally uses public, official government sources and does not automate logins, solve CAPTCHAs, or bypass access controls.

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
