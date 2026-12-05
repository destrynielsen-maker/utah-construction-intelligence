# Saratoga Springs building permit source

Saratoga Springs Building Department issues municipal building permits. The city publishes Cityworks case observations through its ArcGIS organization. The existing planning application collector has a different source and retains its independent record identifiers. [Building Department](https://www.saratogasprings-ut.gov/201/Building) · [Public Building Permits Dashboard](https://ssgis.maps.arcgis.com/apps/dashboards/c83da45d27e84633b28f3145a3bad587)

The building collector reads the public Cityworks table, item `573d52a3d77e4ced9cfdaf5a313c0033`. It requests a rolling 90-day interval including the as-of date, split into calendar-month queries. The first and last query can represent partial months. Each query reconciles the server's count, row inventory length, and complete result. Reconciliation fails if the result is capped, IDs repeat within a page, or the counts disagree. ArcGIS assigns row OIDs per query and did not support object-ID retrieval when tested. The official case number is the permit identifier and remains text. [Public Cityworks table](https://ssgis.maps.arcgis.com/home/item.html?id=573d52a3d77e4ced9cfdaf5a313c0033) · [Query layer](https://utility.arcgis.com/usrsvcs/servers/573d52a3d77e4ced9cfdaf5a313c0033/rest/services/Cityworks/BuildingPermits/MapServer/13)

## Verified collection

On December 5, 2026, the collector retrieved this bounded window. The November counts and multiset of parent and address facts also matched the city's public companion map layer. The two layers share the Cityworks join, so the match verifies retrieval of the published data. Citywide completeness remains unverified. City Council reports count activity in different scopes and do not publish individual case IDs for comparison. [Companion Cityworks layer](https://ssgis.maps.arcgis.com/home/item.html?id=d3c68a53a30e484dbfd90fb28929ede1) · [Building Division report](https://saratogasprings-ut.gov/AgendaCenter/ViewFile/Agenda/_09012026-1195?packet=true#page=24)

| Queried issue-date interval | Raw Cityworks rows | Unique cases | Qualifying issued residential permits |
| --- | ---: | ---: | ---: |
| September 6–30, 2026 | 295 | 140 | 55 |
| October 1–31, 2026 | 226 | 112 | 36 |
| November 1–30, 2026 | 197 | 96 | 35 |
| December 1–5, 2026 | 64 | 27 | 12 |
| **Total** | **782** | **375** | **138** |

The 782 rows included 407 joined repeats or child rows. No observed case had a missing identifier or required quarantine. The 119 single-family and 19 multifamily cases were issued. The other 237 cases included 171 issued cases where the work type or scope did not support a new-building classification, 64 closed cases, and two cancelled cases. The newest source-supported issue date was December 4, 2026.

## Field and evidence rules

- Read `DATE_PERMIT_ISSUE` as the reported date and check it against the UTC calendar date of the ArcGIS `DATE_ISSUED` value. The collector holds missing, contradictory, or out-of-window dates for review. Keep the original case status and code distinct. A code of `CLOSED` can accompany a case status of `CANCELLED`. An issued date and a closed status support inactive history. Establishing a completion date requires separate evidence.
- Group each `CASE_NUMBER` once with the reported Cityworks parent facts. For example, `BD-26-1986` has a December 4 issue date and eight linked address rows plus a parent row. `BD-26-1954` has a November 23 issue date and reports one address at 971 N Boseman Way. Preserve the join's distinct address and unit facts with the permit link. An incomplete address join can omit units, so only assign the permit-level reported count for unambiguous single-family cases.
- Qualify the dedicated `SFR-BLDNG` and `MFR-BLDNG` residential building types when the official work or project label contains no conflicting scope. Unlike base building types, the city separately labels basement, accessory, addition, renovation, and trade permits. Commercial occupancy alone leaves new building scope unverified. For example, `BD-26-1301` has a commercial retail category and identifies tenant work. The public table lacks a verified builder, valuation, and square footage.
- Hold a case if joined entries disagree on its parent facts. Store the published ArcGIS case query as case-specific evidence. The City's Cityworks sign-in page serves applications and payments. [Application portal](https://cityworks.saratogaspringscity.com/publicaccess/login)

## Nearby issuer gaps

- Eagle Mountain's Building Department links to its OpenGov application catalog. The hosted check received HTTP 403. The city's publicly listed OpenGov GIS feature service describes geographic inputs such as addresses, streets, subdivisions, and zoning with no permit table. Individual issue dates and a bulk retrieval period remain unverified. [Building Department](https://eaglemountain.gov/government/building/) · [Public GIS service](https://services1.arcgis.com/OZXOaoaD8hmdOtqR/arcgis/rest/services/Opengov_GIS_Service_Permitting_and_Licensing_Public/FeatureServer)
- Lehi Building and Inspections links to iWorQ for applications and individual inspection status. Both routes returned HTTP 403 from the collection environment. The official GIS organization publishes road encroachment permit data. Individual building issuance and a verified building-permit retrieval period remain open. [Building and Inspections](https://www.lehi-ut.gov/departments/building-and-inspections/) · [Lehi GIS Maps](https://lehi-gis-maps-lehi.hub.arcgis.com/)
