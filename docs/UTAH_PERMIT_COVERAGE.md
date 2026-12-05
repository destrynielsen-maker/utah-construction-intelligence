# Utah permit feed coverage review

Reviewed December 5, 2026. The [coverage page](https://destrynielsen-maker.github.io/utah-construction-intelligence/coverage.html) identifies issuing authorities and shows the new-build categories already tracked. County, city and district data can overlap geographically, so these views retain the legal issuer. The page reports current issuance, retained issue history, and planning availability independently. Limited issuance indicates an incomplete reporting period or source scope. Source unavailable indicates a usable individual issuance source has yet to be verified.

| Issuing authority | Issued-permit coverage | Last verified agency issue date at review |
|---|---|---|
| Provo | Live public building permit map. City's linked monthly archive ends April 2023. | December 3, 2026 |
| Orem | Live official monthly and cumulative permit PDFs. Backfilled qualifying 2025 records. | November 30, 2026 |
| Ogden | Limited to readable forms in linked September and October city reports. | October 30, 2026 |
| Logan | Historical individual July–September reports. | September 30, 2026 |
| Saratoga Springs | Limited rolling sample from the city’s Cityworks issuance table. | December 4, 2026 |
| Riverton | Limited individual records from September–November city reports. | November 23, 2026 |
| South Salt Lake | Live individual rows from the city's monthly issued permit reports. | October 30, 2026 |
| Summit County | Public report with historical permits. Export needed for missing periods and richer fields. | October 31, 2026 |
| Salt Lake City | Export needed for current issuance. Accela remains the individual research portal. | GIS archive shows February 21, 2025 |
| Greater Salt Lake Municipal Services District | Limited current Cityworks coverage across the district’s seven service areas. | See the [district Cityworks report](MSD_CITYWORKS_ISSUANCE.md) |

[Provo and Orem verification](OREM_2025_BACKFILL.md) · [Ogden and South Salt Lake examples](SOURCE_NOTES.md) · [Agency export requests](OFFICIAL_EXPORT_REQUESTS.md)

## Greater Salt Lake Municipal Services District

The current [district Cityworks source](MSD_CITYWORKS_ISSUANCE.md) publishes individual Building cases by official issue date. The earlier public BuildingPermits layer returned 15,557 rows with an issue date, supports pagination with a 2,000-row maximum, and returned distinct IDs across two ordered offset queries. The latest reported issuance is June 2, 2022. A narrowed count from January 1, 2025 returned zero. Sample rows verified the public fields and legacy coverage.

| Permit | Reported issue date | Site | Reported stage |
|---|---|---|---|
| 181133 | 2022-06-02 | 4949 S 4380 W, Kearns | Project complete |
| 180747 | 2022-03-23 | 4828 S Joaquin St, Kearns | Certificate pending |
| 210801 | 2022-03-22 | 5201 E Interstate 80, Parleys Canyon | Inspections pending |
| 211147 | 2022-01-03 | 3221 S 8000 W, Magna | Project complete |

[Official layer](https://gis.msd.utah.gov/server/rest/services/Hosted/e360_Data/FeatureServer/4)

The district lists Brighton, Copperton, Emigration Canyon, Kearns, Magna, White City and unincorporated Salt Lake County as its permit service areas. The legacy layer also includes mailing or historical city labels including Alta, Millcreek and Salt Lake City. Those labels cannot establish which authority issues there today. The current Centricity portal requires an account. The export request asks the district to identify the legal issuer on each record. [MSD Building Services](https://www.msd.utah.gov/205/Building-Services) · [Centricity portal guidance](https://msd.utah.gov/418/Application-Portal-Help)

## Salt Lake City

The city's public Accela Building search offers permit-number, address and date filters. Requests from the collection environment received HTTP 403, so completeness and the meaning of the date filter could not be verified. The city portal remains linked for permit-by-permit research. The existing GIS archive surfaced three February 2025 records, all additions or remodels. It also confirms older new construction. Its certificate dates sometimes predate the recorded issue date, reinforcing the need for a post-migration register before treating these rows as current activity.

| Permit | Archived location | Archived work | Archived valuation |
|---|---|---|---:|
| BLD2022-00828 | 136 S 700 E | Type VB twin homes | $529,230 |
| BLD2021-06547 | 1775 S 5200 W | Type IIIB industrial building | $6,535,000 |
| BLD2021-11697 | 2346 E Maywood Dr | Type VB new single-family dwelling | $850,000 |
| BLD2023-01161 | 2215 S 2000 E | Type VB new single-family dwelling | $1,300,000 |

[City research instructions](https://www.slc.gov/buildingservices/how-to-research-building-permits-online/) · [City GIS archive](https://maps.slc.gov/server/rest/services/Accela/Accela_Permits_v2/MapServer/1)

## Summit County

The November 18 edition of the county's report still ends October 31 and gives individual issue dates, permit numbers, work types, parcels and addresses. Examples include 252144 (new detached dwelling at 7521 Golden Bear Loop), 251303 (commercial shell at 8211 Gorgoza Pines Road), and 25477 and 25478 (multifamily or duplex construction on Stone Creek Road). The public register does not supply contractor, valuation, or an individual record URL. The dashboard continues to link to the listing page in the PDF. [County-issued permit register](https://www.summitcountyutah.gov/558/Issued-Building-Permits)

## Ivory-Boyer check

Kem C. Gardner's indexed monthly database references totals through May 2026 and distinguishes dwelling units, non-dwelling construction, and alterations. The dashboard host returned HTTP 403 from the collection environment. Comparable downloadable totals by issuer and month remain outstanding. The [comparison command](AGENCY_PERMIT_REGISTERS.md#ivory-boyer-monthly-cross-check) accepts the official extract when available. [Ivory-Boyer Construction Database](https://gardner.utah.edu/public-policy/housing-construction-real-estate/ivory-boyer-construction-database/)
