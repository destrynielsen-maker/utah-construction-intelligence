# Agency permit registers

Use an official existing CSV or XLSX file with a documented issuing authority and publication date. Review the file's public reuse terms and remove any private columns before adding it to the repository. The PDF collectors keep their existing agency links and schedules. The register importer reads approved local files and makes no agency API requests.

1. Save the file under `data/agency-exports/`. Register it under `exports` in `data/agency-exports.json`. Each authority has one active register. Use the agency's exact name from the Utah coverage page.
2. Map each field to the agency's actual header. Include the explicit issue date and status, or set `issued_only` to true if the agency confirms that every row in the file is an issuance. Supply `sheet` for multi-sheet XLSX files. The default `header_row` is 1.
3. Run `PYTHONPATH=src python -m utah_permits.agency_exports "Summit County"` to preview. Review the reported permit numbers and reasons for any rejected rows before committing an export. The import preview does not write permit data.
4. Commit the approved file and manifest together. The standard GitHub Actions collection job will read the file on its next run. Keep the previous version or retrieve it from Git history if a later export is incomplete.

A manifest entry follows this shape. Replace the example file name and column labels with those from the agency's delivery.

```json
{
  "exports": [
    {
      "authority": "Summit County",
      "file": "summit-building-permits.xlsx",
      "sheet": "Permits",
      "source_url": "https://www.summitcountyutah.gov/558/Issued-Building-Permits",
      "observed_on": "2026-12-05",
      "expected_refresh_days": 40,
      "columns": {
        "permit_number": "Permit Number",
        "issued_date": "Issued On",
        "status": "Status",
        "address": "Site Address",
        "permit_type": "Permit Type",
        "work_description": "Work Description",
        "record_url": "Public Record URL"
      }
    }
  ]
}
```

Optional mappings include `application_date`, `completion_date`, `inspection_date`, `building_use`, `project_name`, `contractor`, `contractor_role`, `issuing_authority`, `valuation`, `units`, `square_footage`, and `construction_type`. A contractor value must come from the agency's contractor or builder field. For a combined register, review and split the file by legal issuer before import. Use `issuing_authority` to check row-level issuer names when the file supplies them. Excel dates and ISO or US-format CSV dates are accepted. The collector verifies the observation date against the record dates and keeps the file's last verified observation if the same export is processed again.

Issuer and official permit number define identity. When a file corroborates a live permit, the live record keeps precedence and the file can fill missing fields. Conflicting addresses, issue dates and lookalike numbers are held for review. Applications and approvals are dated separately. Completed and inactive permits remain in history. If the file disappears or goes overdue, the source card reports it and preserves history and the last verified agency issue date.

## Ivory-Boyer monthly cross-check

Use a downloaded [Ivory-Boyer extract](https://gardner.utah.edu/public-policy/housing-construction-real-estate/ivory-boyer-construction-database/) with the same issuing area, issue month, and new-construction category. Convert the selected totals into a CSV with columns `authority,month,category,metric,value`, then run `PYTHONPATH=src python -m utah_permits.ivory_boyer extract.csv`.

Use `SINGLE_FAMILY`, `MULTIFAMILY` or `COMMERCIAL` for category. Match the unit of measure with `authorized_units`, `issued_permits` or `reported_valuation`. The comparator uses only reported individual units and values. A development with 20 apartments on one permit contributes one permit or 20 units depending on the metric. Exclude additions and repairs, and avoid county totals that include separately reporting cities. Differences identify areas to investigate by month, category and issuer. Aggregate totals never create individual records.
