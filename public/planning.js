async function showPlanning() {
  const response = await fetch('data/planning.json', {cache: 'no-cache'});
  if (!response.ok) throw Error('Project data unavailable');
  const {projects} = await response.json();
  const search = document.querySelector('#project-search');
  const agency = document.querySelector('#project-city');
  const labels = [...document.querySelectorAll('thead th')].map(cell => cell.textContent);
  const today = new Date().toLocaleDateString('en-CA', {timeZone: 'America/Denver'});
  for (const name of [...new Set(projects.map(project => project.jurisdiction))].sort()) {
    agency.add(new Option(name, name));
  }
  const requested = new URLSearchParams(location.search).get('jurisdiction');
  if ([...agency.options].some(option => option.value === requested)) agency.value = requested;
  const render = () => {
    const query = search.value.trim().toLowerCase();
    const matching = projects.filter(project => {
      if (agency.value && agency.value !== project.jurisdiction) return false;
      const text = [project.project_name, project.permit_number, project.address, project.apn,
        project.raw?.agency_case_number, project.raw?.agenda_item].join(' ').toLowerCase();
      return text.includes(query);
    });
    document.querySelector('#count').textContent = `${matching.length} of ${projects.length} project records`;
    const rows = matching.map(project => {
      const tr = document.createElement('tr');
      tr.setAttribute('role', 'row');
      const date = tr.insertCell();
      date.textContent = project.issued_date;
      if (project.issued_date > today) {
        const upcoming = document.createElement('small');
        upcoming.textContent = 'Scheduled';
        date.append(upcoming);
      }
      tr.insertCell().textContent = project.jurisdiction;
      const title = tr.insertCell();
      const details = document.createElement('a');
      details.href = 'permit.html?' + new URLSearchParams({id: project.key, view: 'planning'});
      details.textContent = project.project_name || project.permit_type;
      title.append(details);
      const stage = {
        APPLICATION: 'Application filed',
        APPROVED: 'Approved application',
        READY_TO_ISSUE: 'Ready for issuance',
      }[project.raw?.lead_stage];
      if (stage) {
        const label = document.createElement('small');
        label.textContent = stage;
        title.append(label);
      }
      if (project.raw?.agenda_item) {
        const summary = document.createElement('small');
        summary.textContent = project.raw.agenda_item;
        title.append(summary);
      }
      tr.insertCell().textContent = project.address || project.apn || project.raw?.approximate_location || '';
      const evidence = tr.insertCell();
      if (project.source_url?.startsWith('https://')) {
        const source = document.createElement('a');
        source.href = project.source_url;
        source.textContent = 'Official source';
        evidence.append(source);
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
    document.querySelector('#projects').replaceChildren(...rows);
  };
  search.addEventListener('input', render);
  agency.addEventListener('change', render);
  render();
}
showPlanning().catch(() => { document.querySelector('#count').textContent = 'Project activity could not be loaded.'; });
