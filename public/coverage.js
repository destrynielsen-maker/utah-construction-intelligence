async function showCoverage() {
  const response = await fetch('data/coverage.json', {cache: 'no-cache'});
  if (!response.ok) throw Error('Coverage unavailable');
  const {jurisdictions} = await response.json();
  const search = document.querySelector('#name');
  const county = document.querySelector('#county');
  const type = document.querySelector('#type');
  const scope = document.querySelector('#scope');
  const statusLabels = {live: 'Live issuance', partial: 'Partial coverage', export_needed: 'Agency export needed', source_unavailable: 'Source unavailable'};
  const typeLabels = {SINGLE_FAMILY: 'single family', MULTIFAMILY: 'multifamily', COMMERCIAL: 'commercial'};
  const labels = [...document.querySelectorAll('thead th')].map(cell => cell.textContent);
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
        default: return !scope.value || row.coverage_status === scope.value;
      }
    });
    document.querySelector('#count').textContent = `${rows.length} of ${jurisdictions.length} jurisdictions`;
    const rendered = rows.map(row => {
      const tr = document.createElement('tr');
      tr.setAttribute('role', 'row');
      const status = statusLabels[row.coverage_status] || (row.current_issued ? 'Live issuance' : 'Partial coverage');
      tr.insertCell().textContent = row.name;
      tr.insertCell().textContent = status;
      for (const [count, path] of [[row.current_issued, './'], [row.planning_records, 'planning.html']]) {
        const cell = tr.insertCell();
        if (count) {
          const link = document.createElement('a');
          const parameters = new URLSearchParams({jurisdiction: row.name});
          if (path === './') parameters.set('scope', 'current');
          link.href = path + '?' + parameters;
          link.textContent = count;
          cell.append(link);
        } else {
          cell.textContent = '0';
        }
      }
      if (row.latest_issuance) {
        const date = document.createElement('small');
        date.textContent = `Latest issue date ${row.latest_issuance}`;
        tr.cells[1].append(date);
      }
      if (row.issued_records) {
        const counts = document.createElement('small');
        const details = Object.entries(row.issued_by_type || {}).map(([kind, count]) => `${count} ${typeLabels[kind] || kind}`);
        counts.textContent = `${row.issued_records} tracked issued permits${details.length ? ' · ' + details.join(', ') : ''}`;
        tr.cells[1].append(counts);
      }
      if (row.gap) {
        const report = document.createElement('small');
        report.textContent = row.gap;
        report.className = 'secondary';
        tr.cells[1].append(report);
      }
      const linkCell = tr.insertCell();
      if (row.source_url?.startsWith('https://')) {
        const link = document.createElement('a');
        link.href = row.source_url;
        link.textContent = row.source_status ? 'Agency source' : 'Source to verify';
        linkCell.append(link);
      }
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
