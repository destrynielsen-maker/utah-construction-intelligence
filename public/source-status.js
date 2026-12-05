async function loadSourceStatus() {
  const checked = document.getElementById('sourceChecked');
  const target = document.getElementById('sourceGroups');
  const dateOnly = new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeZone: 'UTC' });
  const dateTime = new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short', timeZone: 'America/Denver' });

  function displayDate(value, includeTime = false) {
    if (!value) return '';
    const date = new Date(includeTime ? value : `${value.slice(0, 10)}T00:00:00Z`);
    return Number.isNaN(date.getTime()) ? '' : (includeTime ? dateTime : dateOnly).format(date);
  }

  function element(tag, text, className) {
    const node = document.createElement(tag);
    if (text) node.textContent = text;
    if (className) node.className = className;
    return node;
  }

  function presentation(source) {
    if (source.technical_status === 'error' || source.status === 'error') {
      return ['blocked', 'Source unavailable', source.cached_records
        ? 'The latest check failed. Earlier records are kept.' : 'The latest check could not reach or read this source.'];
    }
    if (source.issuance_status === 'error') {
      return ['limited', 'Permit collection failed', 'The permit report could not be read. Earlier permits are kept and project activity can still update.'];
    }
    if (source.status === 'no_data') {
      return ['limited', 'No matching activity', 'The source responded. The latest check found no qualifying entries for this source.'];
    }
    if (source.status === 'stale') {
      return source.newest_permit_date
        ? ['limited', 'Permit report delayed', 'The latest official issue date is older than expected. These permits are outside the current feed.']
        : ['limited', 'Older project activity', 'The source responded. Its latest dated project activity is older than expected.'];
    }
    if (['warning', 'degraded'].includes(source.status)) {
      return ['limited', 'Limited coverage', 'The source reported fewer records than expected.'];
    }
    return source.issued_records_seen
      ? ['good', 'Collecting permits', 'The source reports individual building permit issue dates.']
      : ['good', 'Collecting project activity', 'This source tracks planning, development, or construction activity.'];
  }

  function sourceCard(source, level, label, explanation) {
    const card = element('article', '', 'source-card');
    card.dataset.level = level;
    card.dataset.source = source.source;
    const heading = element('h3', source.source);
    heading.append(element('span', label, 'source-badge'));
    const identity = element('div');
    identity.append(heading, element('p', explanation));

    const facts = element('dl', '', 'source-facts');
    const entries = [];
    if (source.newest_permit_date) entries.push(['Latest permit issue', displayDate(source.newest_permit_date)]);
    if (source.last_issuance_success_at) entries.push(['Last successful permit check', displayDate(source.last_issuance_success_at, true)]);
    if (source.last_scheduled_issuance_success_at) entries.push(['Last successful scheduled permit check', displayDate(source.last_scheduled_issuance_success_at, true)]);
    if (source.source_observed_on) entries.push(['Agency export date', displayDate(source.source_observed_on)]);
    if (source.latest_project_date) entries.push(['Latest project or hearing date', displayDate(source.latest_project_date)]);
    if (source.latest_construction_date && source.latest_construction_date !== source.latest_project_date) {
      entries.push(['Latest construction update', displayDate(source.latest_construction_date)]);
    }
    if (source.issued_records_seen || source.newest_permit_date) entries.push(['Current issued leads', (source.current_issued_leads || 0).toLocaleString()]);
    if (source.project_snapshot_date) entries.push(['Project list checked', displayDate(source.project_snapshot_date)]);
    entries.push(['Last source check', displayDate(source.last_attempt_at, true)]);
    if (source.technical_status === 'error') {
      entries.push(['Last successful check', displayDate(source.last_success_at, true)]);
    } else {
      entries.push(['Official entries checked', (source.records_seen || 0).toLocaleString()]);
    }
    for (const [key, value] of entries) {
      const cell = element('div');
      cell.append(element('dt', key), element('dd', value || 'Unavailable'));
      facts.appendChild(cell);
    }

    const actions = element('div', '', 'source-actions');
    if (/^https:\/\//i.test(source.source_url || '')) {
      const link = element('a', 'Official source');
      link.href = source.source_url;
      link.target = '_blank';
      link.rel = 'noopener noreferrer';
      actions.appendChild(link);
    }
    if (source.note) {
      const details = element('details', '', 'source-notes');
      details.append(element('summary', 'Collection details'), element('p', source.note));
      actions.appendChild(details);
    }
    card.append(identity, facts, actions);
    return card;
  }

  try {
    const response = await fetch('data/sources.json', { cache: 'no-cache' });
    if (!response.ok) throw new Error('Source data unavailable');
    const report = await response.json();
    const refreshed = displayDate(report.generated_at, true);
    checked.textContent = refreshed ? `Dashboard refreshed ${refreshed} Mountain Time.` : 'Dashboard refresh time unavailable.';
    const groups = {
      blocked: ['Unavailable', 'The last check failed.', []],
      limited: ['Limited or delayed', 'The source responded with older, fewer, or no matching entries.', []],
      good: ['Working', 'Sources checked successfully for permits or project activity.', []],
    };
    for (const source of [...(report.sources || [])].sort((a, b) => a.source.localeCompare(b.source))) {
      const [level, label, explanation] = presentation(source);
      groups[level][2].push(sourceCard(source, level, label, explanation));
    }
    for (const [level, [title, description, cards]] of Object.entries(groups)) {
      const group = element('details', '', 'source-group');
      group.dataset.level = level;
      group.open = cards.length > 0 && level !== 'good';
      const summary = element('summary', title);
      summary.append(element('span', `${cards.length} sources`, 'group-count'), element('span', description, 'group-description'));
      const list = element('div', '', 'source-list');
      list.append(...(cards.length ? cards : [element('p', 'No sources in this group.', 'muted')]));
      group.append(summary, list);
      target.appendChild(group);
    }
    if (!target.querySelector('details[open]')) target.querySelector('[data-level="good"]').open = true;
  } catch {
    checked.textContent = 'Source status could not be loaded.';
  }
}

loadSourceStatus();
