async function showCoverage() {
  const response = await fetch('data/coverage.json', {cache: 'no-cache'});
  if (!response.ok) throw Error('Coverage unavailable');
  const {jurisdictions} = await response.json();
  const search = document.querySelector('#name');
  const county = document.querySelector('#county');
  const type = document.querySelector('#type');
  const scope = document.querySelector('#scope');
  const typeLabels = {SINGLE_FAMILY: 'single family', MULTIFAMILY: 'multifamily', COMMERCIAL: 'commercial'};
  const countLabels = {
    no_qualifying_rows: 'Observed permits did not meet the current feed rules',
    no_collected_rows: 'The source returned no individual permit rows',
    failed_refresh: 'The latest permit check failed',
    incomplete_refresh: 'The latest permit check needs reconciliation',
    stale: 'The latest issue date is outside the freshness window',
    verified_zero: 'Officially verified zero in the stated period',
    issue_day_unreported: 'Official rows report the issue month',
    unverified: 'Current issuance unverified',
  };
  const projectLabels = {
    available: 'Planning or project activity available',
    check_failed: 'Latest project check failed',
    no_records: 'No project rows collected',
    not_collected: 'Planning and activity are outside collection scope',
  };
  const labels = [...document.querySelectorAll('thead th')].map(cell => cell.textContent);
  const timestamp = new Intl.DateTimeFormat('en-US', {
    dateStyle: 'medium', timeStyle: 'short', timeZone: 'America/Denver',
  });
  const issuer = new URLSearchParams(location.search).get('jurisdiction');
  if (issuer) search.value = issuer;

  function detail(cell, text, className) {
    if (!text) return;
    const small = document.createElement('small');
    small.textContent = text;
    if (className) small.className = className;
    cell.append(small);
  }

  function link(cell, name, href) {
    if (!href?.startsWith('https://') && !href?.startsWith('./?') &&
        !href?.startsWith('planning.html?') && !href?.startsWith('applications.html?')) return;
    const anchor = document.createElement('a');
    anchor.href = href;
    anchor.textContent = name;
    cell.append(anchor);
  }

  for (const row of jurisdictions.filter(row => row.type === 'county')) {
    county.add(new Option(row.name, row.name));
  }
  const render = () => {
    const query = search.value.trim().toLowerCase();
    const rows = jurisdictions.filter(row => {
      if ((type.value && type.value !== row.type) || !row.name.toLowerCase().includes(query)) return false;
      if (county.value && !row.counties?.includes(county.value)) return false;
      switch (scope.value) {
        case 'history': return row.issued_records > 0;
        case 'planning': return row.planning_records > 0;
        case 'export_needed': return [row.acquisition_status, row.coverage_status].includes('export_needed');
        default: return !scope.value || row.issuance_coverage === scope.value;
      }
    });
    document.querySelector('#count').textContent = `${rows.length} of ${jurisdictions.length} jurisdiction entries`;
    const rendered = rows.map(row => {
      const tr = document.createElement('tr');
      tr.setAttribute('role', 'row');
      tr.insertCell().textContent = row.name;
      const issuance = tr.insertCell();
      issuance.textContent = row.issuance_label || (row.current_issued ? 'Issuance source checked' : 'Current issuance unverified');
      detail(issuance, row.gap, 'secondary');
      detail(issuance, row.report_scope);
      if (row.verified_coverage_start && row.verified_coverage_end) {
        detail(issuance, `Verified period ${row.verified_coverage_start} through ${row.verified_coverage_end}`);
      } else if (row.observed_issuance_start && row.observed_issuance_end) {
        detail(issuance, `Observed issue dates ${row.observed_issuance_start} through ${row.observed_issuance_end}`);
      } else if (row.retained_issuance_start && row.retained_issuance_end) {
        detail(issuance, `Retained issue dates ${row.retained_issuance_start} through ${row.retained_issuance_end}`);
      } else if (row.latest_issuance) {
        detail(issuance, `Latest retained issue date ${row.latest_issuance}`);
      }
      if (row.latest_issued_month) detail(issuance, `Latest verified issue month ${row.latest_issued_month}`);
      if (row.last_issuance_success_at) {
        detail(issuance, `Last successful permit check ${timestamp.format(new Date(row.last_issuance_success_at))} Mountain Time`);
      }
      detail(issuance, row.next_step, 'secondary');
      const current = tr.insertCell();
      const params = new URLSearchParams({jurisdiction: row.name});
      if (['district_service', 'county_service'].includes(row.issuance_coverage)) {
        const districtParams = new URLSearchParams({jurisdiction: row.service_provider, service_area: row.service_area, scope: 'current'});
        const authority = row.issuance_coverage === 'district_service' ? 'district' : 'county';
        link(current, 'View ' + authority + '-issued permits in this area', './?' + districtParams);
      } else if (row.current_issued) {
        link(current, `${row.current_issued} current issued records`, './?' + params + '&scope=current');
        if (row.retained_current_issued) detail(current, `${row.retained_current_issued} retained from earlier checks`);
        if (['failed_refresh', 'incomplete_refresh', 'stale'].includes(row.current_count_status)) {
          detail(current, countLabels[row.current_count_status]);
        }
      } else {
        current.textContent = countLabels[row.current_count_status] || 'Current issuance unverified';
      }
      if (row.issued_records) {
        const details = Object.entries(row.issued_by_type || {}).map(([kind, count]) => `${count} ${typeLabels[kind] || kind}`);
        const summary = `${row.issued_records} retained issued records${details.length ? ' · ' + details.join(', ') : ''}`;
        if (row.issued_month_records) {
          const entry = document.createElement('p');
          link(entry, summary, './?' + params + '&scope=issued');
          current.append(entry);
          detail(current, `${row.issued_month_records} with verified issue month`);
        } else {
          detail(current, summary);
        }
      }
      const planning = tr.insertCell();
      if (row.planning_records) {
        link(planning, `${row.planning_records} published project records`, 'planning.html?' + params);
        if (row.planning_status === 'check_failed') detail(planning, projectLabels.check_failed);
      } else {
        planning.textContent = row.planning_status === 'available'
          ? 'Project source available. No rows in the published view.'
          : projectLabels[row.planning_status] || 'Project availability unverified';
      }
      if (row.application_records) {
        const entry = document.createElement('p');
        link(entry, `${row.application_records} building applications`, 'applications.html?' + params);
        planning.append(entry);
      }
      const links = tr.insertCell();
      if (row.issuance_source_url) link(links, row.access_method === 'lookup_only' ? 'Agency permit lookup' : 'Building records source', row.issuance_source_url);
      if (row.planning_source_url && row.planning_source_url !== row.issuance_source_url) {
        const item = document.createElement('div');
        link(item, 'Agency project source', row.planning_source_url);
        links.append(item);
      }
      if (!row.issuance_source_url && !row.planning_source_url) link(links, 'Agency source to verify', row.source_url);
      [...tr.cells].forEach((cell, index) => {
        cell.dataset.label = labels[index];
        cell.setAttribute('role', 'cell');
        const content = document.createElement('div');
        content.append(...cell.childNodes);
        cell.append(content);
      });
      return tr;
    });
    document.querySelector('#coverage').replaceChildren(...rendered);
  };
  search.addEventListener('input', render);
  county.addEventListener('change', render);
  type.addEventListener('change', render);
  scope.addEventListener('change', render);
  render();
}
showCoverage().catch(() => { document.querySelector('#count').textContent = 'Coverage could not be loaded.'; });
