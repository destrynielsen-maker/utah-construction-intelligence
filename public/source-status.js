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

  function presentation(source, permits) {
    if (source.technical_status === 'error' || source.status === 'error') {
      return ['blocked', 'Latest check failed', source.cached_data_available
        ? 'The latest check failed. Earlier records are kept.' : 'The latest check could not reach or read this source.'];
    }
    if (source.issuance_status === 'error') {
      return ['limited', 'Permit check failed', 'Earlier permits remain searchable. The project source may have a newer successful check.'];
    }
    if (source.verified_zero_issuance) {
      return ['good', 'Verified zero issuance', 'The official source confirmed zero issued permits for the verified period.'];
    }
    if (source.status === 'no_data') {
      return ['limited', 'No collected rows', 'The check returned an empty set for the collection scope.'];
    }
    if (source.status === 'stale') {
      return permits
        ? ['limited', 'Permit report overdue', 'The latest observed issue date is outside the source’s freshness window. Earlier records are kept.']
        : ['limited', 'Older project activity', 'The source responded. Its latest dated project activity is older than expected.'];
    }
    if (['warning', 'degraded'].includes(source.status)) {
      return ['limited', 'Limited collection', 'The number of observed records needs a completeness check.'];
    }
    if (permits && !source.issued_records_seen) {
      return ['limited', 'Issuance unverified', 'The check yielded no individual issued permit rows.'];
    }
    if (permits && source.coverage_is_partial) {
      return ['limited', 'Limited permit coverage', 'The check verified individual permits within the published scope. See the available dates and any missing records below.'];
    }
    return permits
      ? ['good', 'Permit check succeeded', 'The check found dated individual permit records for this collection scope.']
      : ['good', 'Project check succeeded', 'This collection covers planning, development, or construction activity.'];
  }

  function sourceCard(source, permits, attempted, level, label, explanation) {
    const card = element('article', '', 'source-card');
    card.dataset.level = level;
    card.dataset.source = source.source;
    const heading = element('h3', source.source);
    heading.append(element('span', label, 'source-badge'));
    const identity = element('div');
    identity.append(heading, element('p', explanation));

    const facts = element('dl', '', 'source-facts');
    const kindLabels = {
      issued_permits: 'Issued permits', project_activity: 'Planning and project activity', building_applications: 'Building applications',
    };
    const kinds = source.record_kinds || [permits ? 'issued_permits' : 'project_activity'];
    const checks = {ok: 'Succeeded', error: 'Failed'};
    const entries = [
      ['Scope', kinds.map(kind => kindLabels[kind] || kind).join(', ')],
      ['Technical check', checks[source.technical_status] || 'Unverified'],
      ['This publication', attempted ? 'Source checked' : 'Prior check reused'],
    ];
    if (source.report_scope) entries.push(['Collection scope', source.report_scope]);
    if (source.coverage_scope_note) entries.push(['Coverage limitation', source.coverage_scope_note]);
    if (source.requested_coverage_start && source.requested_coverage_end) {
      entries.push(['Issue dates queried', `${displayDate(source.requested_coverage_start)} through ${displayDate(source.requested_coverage_end)}`]);
    }
    if (source.source_review_count) entries.push(['Official rows held for review', source.source_review_count.toLocaleString()]);
    if (source.raw_source_rows != null) entries.push(['Official source rows', source.raw_source_rows.toLocaleString()]);
    if (source.duplicate_or_child_rows) entries.push(['Repeated or linked rows', source.duplicate_or_child_rows.toLocaleString()]);
    if (source.retained_issued_leads) entries.push(['Current records retained from earlier checks', source.retained_issued_leads.toLocaleString()]);
    if (source.last_good_records_seen != null) entries.push(['Rows at last accepted check of this scope', source.last_good_records_seen.toLocaleString()]);
    if (source.verified_coverage_start && source.verified_coverage_end) {
      entries.push(['Verified issue period', `${displayDate(source.verified_coverage_start)} through ${displayDate(source.verified_coverage_end)}`]);
    }
    if (source.newest_permit_date) entries.push(['Latest observed issue date', displayDate(source.newest_permit_date)]);
    if (source.latest_issued_month) entries.push(['Latest verified issue month', source.latest_issued_month]);
    if (source.issued_month_records_seen) entries.push(['Rows with verified issue month', source.issued_month_records_seen.toLocaleString()]);
    if (source.last_issuance_success_at) entries.push(['Last successful permit check', displayDate(source.last_issuance_success_at, true)]);
    if (source.last_scheduled_issuance_success_at) entries.push(['Last successful scheduled permit check', displayDate(source.last_scheduled_issuance_success_at, true)]);
    if (source.source_observed_on) entries.push(['Agency export date', displayDate(source.source_observed_on)]);
    if (source.latest_project_date) entries.push(['Latest project or hearing date', displayDate(source.latest_project_date)]);
    if (source.latest_construction_date && source.latest_construction_date !== source.latest_project_date) {
      entries.push(['Latest construction update', displayDate(source.latest_construction_date)]);
    }
    if (permits) {
      const active = source.current_issued_leads || 0;
      const value = active ? active.toLocaleString() :
        source.technical_status === 'error' || source.issuance_status === 'error' ? 'Latest permit check failed' :
        source.verified_zero_issuance ? 'Zero in the verified period' :
        source.status === 'stale' ? 'Source report overdue' :
        source.issued_month_records_seen && source.issued_month_records_seen === source.issued_records_seen ? 'Issue days unreported' :
        source.issued_records_seen ? 'No rows matched current feed rules' : 'No individual issue rows collected';
      entries.push(['Published current issued records', value]);
    }
    if (source.project_snapshot_date) entries.push(['Project list snapshot', displayDate(source.project_snapshot_date)]);
    entries.push(['Last source check', displayDate(source.last_attempt_at, true)]);
    if (source.technical_status === 'error') {
      entries.push(['Last successful check', displayDate(source.last_success_at, true)]);
      if (source.cached_records) entries.push(['Retained records', source.cached_records.toLocaleString()]);
    } else {
      entries.push(['Rows from the last check', (source.records_seen || 0).toLocaleString()]);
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
      permits: ['Issued-permit sources', []],
      projects: ['Planning and project sources', []],
    };
    for (const source of [...(report.sources || [])].sort((a, b) => a.source.localeCompare(b.source))) {
      const permits = source.record_kinds?.includes('issued_permits') ?? Boolean(source.issued_records_seen || source.newest_permit_date);
      const attempted = source.attempted_in_publication ?? source.last_attempt_at === report.generated_at;
      const [level, label, explanation] = presentation(source, permits);
      groups[permits ? 'permits' : 'projects'][1].push(sourceCard(source, permits, attempted, level, label, explanation));
    }
    for (const [key, [title, cards]] of Object.entries(groups)) {
      const group = element('details', '', 'source-group');
      group.open = key === 'permits';
      const summary = element('summary', title);
      summary.append(element('span', `${cards.length} sources`, 'group-count'));
      const list = element('div', '', 'source-list');
      list.append(...(cards.length ? cards : [element('p', 'No sources in this group.', 'muted')]));
      group.append(summary, list);
      target.appendChild(group);
    }
  } catch {
    checked.textContent = 'Source status could not be loaded.';
  }
}

loadSourceStatus();
