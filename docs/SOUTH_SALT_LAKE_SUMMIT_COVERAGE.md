# South Salt Lake and Summit County report checks

Checked December 5, 2026, Mountain Time.

## South Salt Lake

The city's archive and Building Department list October 2026 as their latest dated issue report. Archived November and December links are for 2025. The Cityworks page and the city's guide identify an account-based application and review portal. An anonymous dated issuance register remains unverified. [City archive](https://sslc.gov/Archive.aspx?AMID=44) · [Building Department](https://www.sslc.gov/215/Building-Permits) · [City portal guide](https://sslc.gov/DocumentCenter/View/4484)

| Printed period | Printed total and accepted unique permits | Observed issue dates | Evidence |
|---|---:|---|---|
| August 1–31, 2026 | 25 | August 4–27 | [August report](https://sslc.gov/ArchiveCenter/ViewFile/Item/409) |
| September 1–30, 2026 | 30 | September 1–29 | [September report](https://sslc.gov/ArchiveCenter/ViewFile/Item/414) |
| October 1–31, 2026 | 23 | October 6–30 | [October report](https://sslc.gov/ArchiveCenter/ViewFile/Item/422) |

The three verified PDFs contain 78 unique permit numbers. The collector checks the heading date range, issue dates, number uniqueness, and printed row total before using a report's dates as evidence. In the dashboard's September 6–December 5 window, 34 permits appear in the available reports and one meets the new-building rules. Permit CBP26-414 was issued October 9 for the VA clinic at 3711 South State Street with a reported $41,966,061.11 valuation. The other qualifying permit in the three reports, CBP26-421, was issued September 1 outside the requested window. November 1 through December 5 remains uncovered. [October report](https://sslc.gov/ArchiveCenter/ViewFile/Item/422#page=1) · [VA contractor corroboration](https://www.va.gov/salt-lake-city-health-care/news-releases/va-salt-lake-city-breaks-ground-on-new-south-salt-lake-clinic/)

To reproduce, run `SouthSaltLakeCollector().collect(today=date(2026, 12, 5))` from the installed package and compare the returned `coverage_metadata`, issue dates, and permit IDs to the report table above. A later archive edition can change retrospective availability. The next source check should look for the missing monthly editions or validate a city-issued export. [City records-request instructions](https://sslc.gov/415/GRAMA-Requests)

## Summit County

The county's issued-permit link still resolves to the same 15-page PDF dated November 18. Its SHA-256 is `3e8e820922a60898bfa0dbc4813f4c7161502f65aadfd85542fbb2a1f6a3f1e5`. The latest actual issue date is October 31, for exterior alteration permit 262029. Qualifying examples include January 2 permit 252144 at 7521 Golden Bear Loop and January 12 permit 251303 at 8211 Gorgoza Pines Road. The report leaves contractor, valuation, and direct record URLs unreported. Individual eProcess 360 permit access requires an authorized account. [County-issued report](https://www.summitcountyutah.gov/558/Issued-Building-Permits) · [County portal guide](https://www.summitcountyutah.gov/DocumentCenter/View/7466/EPROCESS-360-Question-and-Answer-Fact-Page?bidId=)

For a reproducible row check, compare `pdftotext -layout report.pdf -` date-and-permit-number rows with `SummitCountyCollector.parse_pdf`. Both returned 1,490 dated rows and 1,489 unique permit numbers. The collector's classifier identified 139 distinct qualifying permits, including 128 single-family, eight commercial, and three multifamily. Permit 26853 appears on June 22 and July 13 for the same address and non-living addition. This ambiguity remains outside new-building counts. Page 2 of the report also lists four addresses under multifamily permit 25477, where the long parcel list overlaps the address column. Use the original PDF row to verify the address list. [Permit 25477 evidence](https://www.summitcountyutah.gov/DocumentCenter/View/21667/2026-Permits-Issued?bidId=#page=2)

The published period remains stale against the county source's 21-day freshness window. A newer official edition or dated county export is still needed. [County report](https://www.summitcountyutah.gov/558/Issued-Building-Permits)
