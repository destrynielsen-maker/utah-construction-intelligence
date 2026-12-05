# Provo and Orem permit verification

Production on December 5, 2026 at 1:22 p.m. Mountain Time held 647 searchable records and 62 current issued permits. Current issuers were Provo (44), Orem (13), Ogden (4) and South Salt Lake (1). All five RSS files contained 62 total, 37 single-family, 17 multifamily, 8 commercial and 25 higher-scoring entries respectively. The 28 builder rankings are based on current permits with a reported contractor.

## Provo

The city's [Building Division](https://www.provo.gov/200/Building) describes the public map as a weekly source. The linked [valuation report archive](https://www.provo.gov/Archive.aspx?AMID=43) ends in April 2023. It cannot fill gaps since January 2025. The map's explicit issue date controls issuance. A record that shows an application, approval, ready-for-issuance or correction status is held out of the issued feed even when the issue field is populated.

| Permit | Official issue date | Status | Location | Reported valuation |
|---|---|---|---|---:|
| PRNT202602642 | 2026-11-30 | Permit(s) Issued | 2249 W 1130 N | $525,732.24 |
| PRNT202502315 | 2026-11-25 | Permit(s) Issued | 3274 S Sierra Vista Way | $8,549,610.23 |
| PRNT202602432 | 2026-11-23 | Permit(s) Issued | 532 N 100 W, Unit 5 | $304,820.02 |

[Exact official map records](https://gispublicweb.provo.gov/arcgis/rest/services/DevServ/CurrentProjects/MapServer/1/query?where=xxClient_BP_Applications_View_PermitNumber%20IN%20%28%27PRNT202602642%27%2C%27PRNT202502315%27%2C%27PRNT202602432%27%29&outFields=%2A&returnGeometry=false&f=pjson)

## Orem

The city's [2026 year-to-date report](https://orem.gov/wp-content/uploads/2026/12/Building-Permits-2026-Web-Jan-Nov.pdf) and [November report](https://orem.gov/wp-content/uploads/2026/12/Building-Permits-Nov-2026.pdf) overlap on all 97 November numbers. The collector cross-checks date and type by Orem's official permit number. A monthly row can fill a missing number. Conflicting dates and work types are held for review. These reports confirm an issue date. Later inspection and completion status are unavailable in the PDFs.

At the start of a new calendar year, the collector uses the latest annual report still listed by the city. Volume checks compare reports from the same reporting year. Freshness follows the latest official issue date in the report.

The [January–December 2025 city report](https://orem.gov/wp-content/uploads/2026/01/Building-Permits-Jan-Dec-2025.pdf) supplied 28 qualifying historical building permits, 26 single-family and two commercial, with $22,856,640.33 in reported valuation. Three ambiguous permit numbers (25-0146, 25-0239, 25-0273) appeared at different addresses and were left out. Exact repetitions were counted once. The records retain their 2025 issue dates and are outside the current RSS feeds and rankings.

| Permit | Official issue date | Type | Builder | Address | Reported valuation |
|---|---|---|---|---|---:|
| 25-4157 | 2025-12-31 | Single Family Dwelling | Patterson Homes | 1566 N 275 West | $721,549.74 |
| 25-3851 | 2025-12-08 | Single Family Dwelling | Patterson Homes | 1547 N 275 West | $739,930.79 |
| 25-3906 | 2025-12-08 | Single Family Dwelling | Patterson Homes | 375 E 1600 North | $528,352.05 |
| 25-3242 | 2025-12-01 | New Commercial Bldg | Christofferson Commercial | 11 West Center St | $631,087.60 |

[Independent December report](https://orem.gov/wp-content/uploads/2026/01/Building-Permits-Dec-2025.pdf)

Preview the import with `PYTHONPATH=src python -m utah_permits.orem_archive report.pdf`. Use `--save` to stage new records in the internal permit store. The report reviewed for this release has SHA-256 `4c8bbd54b8a075e662548af49f6221393a3e8cb6bbe83f08db01e29096bf382a`.
