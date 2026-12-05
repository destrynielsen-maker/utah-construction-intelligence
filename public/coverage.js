async function showCoverage() {
  const response = await fetch('data/coverage.json', {cache: 'no-cache'});
  if (!response.ok) throw Error('Coverage unavailable');
  const {jurisdictions} = await response.json();
  const search = document.querySelector('#name');
  const type = document.querySelector('#type');
  const scope = document.querySelector('#scope');
  const render = () => {
    const query = search.value.trim().toLowerCase();
    const rows = jurisdictions.filter(row => {
      if ((type.value && type.value !== row.type) || !row.name.toLowerCase().includes(query)) return false;
      switch (scope.value) {
        case 'current': return row.current_issued > 0;
        case 'history': return row.issued_records > 0;
        case 'planning': return row.planning_records > 0;
        case 'gap': return row.current_issued === 0;
        case 'none': return !row.source_status;
        default: return true;
      }
    });
    document.querySelector('#count').textContent = `${rows.length} of ${jurisdictions.length} jurisdictions`;
    const rendered = rows.map(row => {
      const tr = document.createElement('tr');
      const status = row.current_issued ? 'Current issued permits' : row.issued_records ? 'Issued permit history' :
        row.planning_records ? 'Planning activity' : row.source_status ? 'Source monitored' : 'No active source';
      for (const value of [row.name, status, row.current_issued, row.planning_records]) {
        tr.insertCell().textContent = value;
      }
      if (row.latest_issuance) {
        const date = document.createElement('small');
        date.textContent = `Latest issue date ${row.latest_issuance}`;
        tr.cells[1].append(date);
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
      return tr;
    });
    document.querySelector('#coverage').replaceChildren(...rendered);
  };
  search.addEventListener('input', render);
  type.addEventListener('change', render);
  scope.addEventListener('change', render);
  render();
}
showCoverage().catch(() => { document.querySelector('#count').textContent = 'Coverage could not be loaded.'; });
