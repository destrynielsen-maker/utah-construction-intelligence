# Riverton issued building permit reports

Riverton City publishes monthly building permit reports in XLSX and PDF. The issued source covers Riverton City. Its scope is separate from the Riverton Planning Commission source. The collector checks the three most recent consecutive closed report months listed by the city. A missing companion file or a mismatch in the report period, groups, totals, numbers or issue dates fails the pull. [Riverton Building Department report index](https://www.rivertonutah.gov/building/permits-report.php)

## December 5, 2026 verification

| Issue month | Raw rows in each city report format | Dated issued permits with established city IDs | Qualifying new buildings |
|---|---:|---:|---:|
| September 2026 | 34 | 32 | 2 single-family |
| October 2026 | 31 | 26 | 1 single-family and 2 multifamily |
| November 2026 | 13 | 5 | 1 single-family and 2 multifamily |

The November reports omit permit numbers entirely. Five November records match October's ID-bearing rows in both editions. The collector requires a unique match on actual issue date, permit group, work description, site address, primary contractor, subdivision, official status and exact valuation. The five recovered city IDs are `19174`, `19145`, `19131`, `19130` and `19157`. The first three qualify as new-building leads. Eight November rows lack a confirmed ID. Both September editions omit the issue date for re-roof permit `18968`. They show June 24, 2026 for mechanical permit `19060`, which falls outside the sampled and corroborated months. All ten stay outside publication. [September PDF](https://www.rivertonutah.gov/departments/building/permit-reports/building-permit-report-september-2026.pdf?t=202610121229510) · [October PDF](https://www.rivertonutah.gov/departments/building/permit-reports/building-permit-report-october-2026.pdf?t=202611301732360) · [November PDF](https://www.rivertonutah.gov/departments/building/permit-reports/building-permit-report-november-2026.pdf?t=202612011141530)

The qualifying issues span September 23 through November 16. Compare the city’s dated and ID-bearing copies for these samples.

| Official permit | Issue date and status | Work and address | Reported primary contractor | Reported valuation | City evidence |
|---|---|---|---|---:|---|
| `19032` | Sep 28, 2026, Issued | SFR, 4408 West Ledger Drive | Edge Construction LLC | $445,496 | [September PDF, page 1](https://www.rivertonutah.gov/departments/building/permit-reports/building-permit-report-september-2026.pdf?t=202610121229510#page=1) |
| `19102` | Oct 26, 2026, Issued | 5-plex townhome, Atwell St. | Edge Construction LLC | $1,293,604 | [October PDF, page 1](https://www.rivertonutah.gov/departments/building/permit-reports/building-permit-report-october-2026.pdf?t=202611301732360#page=1) |
| `19145` | Nov 9, 2026, Issued | SFR, 4373 West Ledger Drive | Edge Construction LLC | $399,863 | [October PDF, page 2](https://www.rivertonutah.gov/departments/building/permit-reports/building-permit-report-october-2026.pdf?t=202611301732360#page=2) · [November PDF, page 1](https://www.rivertonutah.gov/departments/building/permit-reports/building-permit-report-november-2026.pdf?t=202612011141530#page=1) |
| `19174` | Nov 16, 2026, Issued | 5-plex townhome, Atwell St. | Edge Construction LLC | $1,293,604 | [October PDF, page 1](https://www.rivertonutah.gov/departments/building/permit-reports/building-permit-report-october-2026.pdf?t=202611301732360#page=1) · [November PDF, page 1](https://www.rivertonutah.gov/departments/building/permit-reports/building-permit-report-november-2026.pdf?t=202612011141530#page=1) |

The eight qualifiers have explicit SFR or multiplex townhouse descriptions within the corresponding city building group. Trade permits, accessory structures and commercial alterations provide no evidence for this qualification. The supplied report columns leave construction type, application and inspection dates, and verified dwelling-unit counts blank. A lead can link to the page in the official PDF containing its permit number. The record keeps URLs and SHA-256 hashes for the official report versions used.

| City edition | PDF SHA-256 | XLSX SHA-256 |
|---|---|---|
| [September](https://www.rivertonutah.gov/departments/building/permit-reports/building-permit-report-september-2026.xlsx?t=202610121230050) | `dae859e0dea8ad1887fb5ee8f61fef733e2336774c25dd327c5f766f27abeab7` | `ce33a9c1108473f5d9194e9ea1d6e3c2f41b708f31577e91392438fe3a8e03b8` |
| [October](https://www.rivertonutah.gov/departments/building/permit-reports/building-permit-report-october-2026.xlsx?t=202611301732570) | `e734727b214f23faf1b44afa9b0aa44a05dd5e7d4a106916011d0105e288284e` | `34c2b252c951cef043195f51027b48b32a7f1f4b056440d2c326836a1bb63ca8` |
| [November](https://www.rivertonutah.gov/departments/building/permit-reports/building-permit-report-november-2026.xlsx?t=202612011142100) | `d67f30ea500002d06dec380834927708b0c4d4986431cf5c0e75a5e2b5c4943a` | `661b6f30cc212cb12f1c5bd18f6dee0d978fed5d4acfacee1e72c8579d9dc5b7` |

Coverage remains partial until the city publishes or supplies a recurring file with stable permit numbers. Monthly publication lag limits freshness. The reviewed archive also lists older periods, which remain outside this rolling acquisition window. [Riverton report archive](https://www.rivertonutah.gov/building/permits-report.php)
