# Greater Salt Lake Municipal Services District issued building permits

The district publishes a Cityworks layer and a public case dashboard. The dashboard's Permits Issued indicator uses the layer's `date_issued` field. The case application charts use `date_accepted`. The service publishes dates in `America/Denver` and serves Brighton, Copperton, Emigration Canyon, Kearns, Magna, White City and unincorporated Salt Lake County. The district is the issuing authority used for record identity. The layer's `city` field describes the project service area. [District Building Services](https://www.msd.utah.gov/205/Building-Services) · [Public Cityworks dashboard](https://gslmsd.maps.arcgis.com/apps/dashboards/933465b1ebe44d528f8b48a8b91499cc) · [External map data](https://www.arcgis.com/sharing/rest/content/items/a1006f97f3654520a23ec8c489b92104/data?f=pjson) · [Official layer and fields](https://gis.msd.utah.gov/server/rest/services/MSD_Cityworks/FeatureServer/0)

## December 5, 2026 verification

The September 6 through December 5 district Building query returned 479 rows. The issuer count matched pages of 250 and 229 records with no repeated official case numbers. The collector accepted 477 dated building permits. Two `2NDISS` cases had the `OPEN` status code and remain withheld. The newest verified Building issuance was November 24, 2026. Districtwide completeness beyond this layer, including coverage after November 24, remains unverified.

| Project service area | Accepted issued building permits |
|---|---:|
| Magna | 201 |
| Kearns | 149 |
| Unincorporated Salt Lake County | 70 |
| White City | 26 |
| Brighton | 18 |
| Emigration Canyon | 12 |
| Copperton | 1 |

Eighty-five accepted records qualify as new-building opportunities. The issuer labels them Residential Townhome (55), Residential Single Family (27), Residential Multi Family (2) and Commercial New Construction (1). Each qualifying record has `ISSUE` and an issued case status. The report uses the official permit type as the project classification and confirms each opportunity at its individual permit number. A row can represent one unit in a townhome development. The layer has no dwelling-unit count for confirmation.

| Official number | Case status and issue date | Official permit type | Address and service area | District record evidence |
|---|---|---|---|---|
| `TWN26-2156` | `ISSUED`, November 24 | Residential Townhome | 3910 S Fan Mountain Ct, Magna | [District case](https://gis.msd.utah.gov/server/rest/services/MSD_Cityworks/FeatureServer/0/query?where=case_number%3D%27TWN26-2156%27&outFields=case_number%2Ccase_type_desc%2Cdate_issued%2Ccase_status%2Clocation&returnGeometry=false&f=pjson) |
| `SFD26-1975` | `ISSUEDWCOM`, November 12 | Residential Single Family | 6902 W Holly Lake Dr, Unincorporated | [District case](https://gis.msd.utah.gov/server/rest/services/MSD_Cityworks/FeatureServer/0/query?where=case_number%3D%27SFD26-1975%27&outFields=case_number%2Ccase_type_desc%2Cdate_issued%2Ccase_status%2Clocation&returnGeometry=false&f=pjson) |
| `MFD26-1914` | `ISSUED`, November 12 | Residential Multi Family | 6536 W Herring Lake Ln, Unincorporated | [District case](https://gis.msd.utah.gov/server/rest/services/MSD_Cityworks/FeatureServer/0/query?where=case_number%3D%27MFD26-1914%27&outFields=case_number%2Ccase_type_desc%2Cdate_issued%2Ccase_status%2Clocation&returnGeometry=false&f=pjson) |
| `NCC26-1489` | `ISSUED`, September 18 | Commercial New Construction | 7740 W 2100 S, Magna | [District case](https://gis.msd.utah.gov/server/rest/services/MSD_Cityworks/FeatureServer/0/query?where=case_number%3D%27NCC26-1489%27&outFields=case_number%2Ccase_type_desc%2Cdate_issued%2Ccase_status%2Clocation&returnGeometry=false&f=pjson) |

The district uses separate application acceptance, issue and administrative close dates. The collector records these separately. For example, `ADU26-0521` was issued and administratively closed on November 24. Its administrative status supplies no construction completion date. Planning, trade and inspection data have separate scopes. Application-only records, inspections and reviews are outside this issuance query. Contractors and verified roles, valuations, building areas and code construction types are absent from the layer. [Official closed-case example](https://gis.msd.utah.gov/server/rest/services/MSD_Cityworks/FeatureServer/0/query?where=case_number%3D%27ADU26-0521%27&outFields=case_number%2Ccase_type_desc%2Cdate_issued%2Cdate_closed%2Ccase_status&returnGeometry=false&f=pjson) · [District layer schema](https://gis.msd.utah.gov/server/rest/services/MSD_Cityworks/FeatureServer/0)

The district's case JSON is the individual evidence link. The dashboard is the browser view for public case research. One logged-out request for the ArcGIS HTML query result returned HTTP 403, while the published dashboard and the case JSON were available. The newer Centricity application portal uses a login. The separately documented e360 layer remains a legacy source and provides no evidence for newer cases. [Public Cityworks dashboard](https://gslmsd.maps.arcgis.com/apps/dashboards/933465b1ebe44d528f8b48a8b91499cc) · [District portal guidance](https://msd.utah.gov/418/Application-Portal-Help) · [Legacy e360 layer](https://gis.msd.utah.gov/server/rest/services/Hosted/e360_Data/FeatureServer/4)
