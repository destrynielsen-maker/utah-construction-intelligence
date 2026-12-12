const applicationView = document.body.dataset.recordView === 'applications';
const recordView = applicationView ? 'applications' : 'planning';
const recordCountLabel = applicationView ? 'building application records' : 'project records';

const stageLabels = {
  application: 'Application filed',
  application_filed: 'Application filed',
  approved: 'Approved application',
  approved_application: 'Approved application',
  review_approved: 'Review approved',
  correction_required: 'Correction required',
  planning: 'Planning',
  planning_review: 'Planning review',
  ready_to_issue: 'Ready for issuance',
  ready_for_issuance: 'Ready for issuance',
  under_review: 'Under review',
  construction: 'Construction activity',
  unknown: 'Stage unreported',
};
const activityLabels = {
  application_recorded_date: 'Application date',
  application_date: 'Application date',
  application_received: 'Application received',
  source_snapshot_date: 'Source snapshot date',
  active_planning_open_house_posted_date: 'Open house posting date',
  planning_notice_or_hearing_date: 'Planning notice or hearing date',
  planning_commission_meeting_date: 'Planning Commission meeting date',
  planning_commission_meeting_or_hearing_date: 'Planning Commission meeting or hearing date',
  planning_commission_hearing_date: 'Planning Commission hearing date',
  scheduled_planning_hearing_date: 'Scheduled planning hearing date',
  scheduled_public_hearing_date: 'Scheduled public hearing date',
  scheduled_planning_meeting_date: 'Scheduled planning meeting date',
  scheduled_public_meeting_or_hearing_date: 'Scheduled meeting or hearing date',
  scheduled_drc_meeting_date: 'Scheduled Development Review Committee meeting date',
};
const recordTime = new Intl.DateTimeFormat('en-US', {
  dateStyle: 'medium', timeStyle: 'short', timeZone: 'America/Denver',
});
const recordValue = new Intl.NumberFormat('en-US', {style: 'currency', currency: 'USD'});

function labelFor(key, labels) {
  const label = labels[key] ?? key.replaceAll('_', ' ');
  return label.charAt(0).toUpperCase() + label.slice(1);
}

function stageFor(record) {
  if (applicationView && (record.official_status || record.status || '').trim().toLowerCase() === 'returned for correction') {
    return 'correction_required';
  }
  return (record.normalized_stage || record.raw?.lead_stage || 'unknown').trim().toLowerCase().replace(/[-\s]+/g, '_');
}

function activityDay(record) {
  if (Object.hasOwn(record, 'activity_date')) return record.activity_date || '';
  return (applicationView ? record.application_date || record.issued_date : record.issued_date) || '';
}

function activityKind(record) {
  return record.activity_date_type || record.raw?.date_semantics || 'activity_date';
}

function observed(value) {
  if (/^\d{4}-\d{2}-\d{2}$/.test(value)) return value;
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? '' : recordTime.format(date) + ' Mountain Time';
}

function addDetail(cell, text) {
  if (!text) return;
  const detail = document.createElement('small');
  detail.textContent = text;
  cell.append(detail);
}

function addEvidence(cell, href, label) {
  href=RecordView.safeUrl(href);
  if (!href) return;
  const source = document.createElement('a');
  source.href = href;
  source.target='_blank';source.rel='noopener noreferrer';
  source.textContent = label;
  cell.append(source);
}

function showRecord(record, asOfDate, columns) {
  const tr = document.createElement('tr');
  tr.setAttribute('role', 'row');
  const date = tr.insertCell();
  const activityDate = activityDay(record);
  const kind = activityKind(record);
  date.textContent = activityDate || 'Date unreported';
  if (activityDate) addDetail(date, labelFor(kind, activityLabels));
  if (asOfDate && activityDate > asOfDate && /hearing|meeting/.test(kind)) addDetail(date, 'Upcoming');
  tr.insertCell().textContent = record.jurisdiction;

  const title = tr.insertCell();
  const param = new URLSearchParams({id: record.key});
  if (!applicationView) param.set('view', 'planning');
  const details = document.createElement('a');
  details.href = 'permit.html?' + param;
  const number = record.raw?.agency_case_number || record.permit_number;
  details.textContent = applicationView ? number : record.project_name || record.permit_type || number;
  title.append(details);
  addDetail(title,'View full details');
  const caseLabel = record.raw?.agency_case_number ? 'Agency case ' + number : 'Record ID ' + number;
  addDetail(title, applicationView ? record.project_name || record.permit_type : caseLabel);
  addDetail(title, record.raw?.agenda_item);
  if (applicationView && record.valuation != null) {
    addDetail(title, 'Reported valuation ' + recordValue.format(record.valuation));
  }

  const stage = tr.insertCell();
  const stageLabel = labelFor(stageFor(record), stageLabels);
  const officialStatus = record.official_status || record.status;
  stage.textContent = stageLabel;
  if (officialStatus?.toLowerCase() !== stageLabel.toLowerCase()) addDetail(stage, officialStatus);
  tr.insertCell().textContent = record.address || record.apn || record.raw?.approximate_location || 'Site unreported';

  const evidence = tr.insertCell();
  for(const link of utahRecordLinks(record)){
    const source=document.createElement('div');addEvidence(source,link.url,link.label);evidence.append(source);
  }
  const lastSeen = observed(record.last_seen_at || '');
  const observation = observed(record.source_observed_at || '');
  if (observation && observation !== lastSeen) addDetail(evidence, 'Source observation ' + observation);
  if (lastSeen) addDetail(evidence, 'Last seen in collection ' + lastSeen);

  [...tr.cells].forEach((cell, index) => {
    cell.dataset.label = columns[index];
    cell.setAttribute('role', 'cell');
    const content = document.createElement('div');
    content.append(...cell.childNodes);
    cell.append(content);
  });
  return tr;
}

async function showRecordView() {
  const response = await fetch('data/' + recordView + '.json', {cache: 'no-cache'});
  if (!response.ok) throw Error('Record view unavailable');
  const payload = await response.json();
  const records = payload[applicationView ? 'applications' : 'projects'];
  const fields = payload.csv_fields;
  const search = document.querySelector('#project-search');
  const agency = document.querySelector('#project-city');
  const stage = document.querySelector('#project-stage');
  const from = document.querySelector('#project-from');
  const through = document.querySelector('#project-through');
  const download = document.querySelector('#project-export');
  const count = document.querySelector('#count');
  const table = document.querySelector('#projects');
  const columns = [...document.querySelectorAll('thead th')].map(cell => cell.textContent);
  const parameters = new URLSearchParams(location.search);
  const requested = parameters.get('jurisdiction');
  const agencies = new Set(records.map(record => record.jurisdiction));
  if (requested) agencies.add(requested);
  for (const name of [...agencies].sort()) agency.add(new Option(name, name));
  if (requested) agency.value = requested;
  search.value = parameters.get('q') || '';
  const stages = [...new Set(records.map(stageFor))];
  stages.sort((a, b) => labelFor(a, stageLabels).localeCompare(labelFor(b, stageLabels)));
  for (const name of stages) stage.add(new Option(labelFor(name, stageLabels), name));

  let matching = [];
  let pageNumber=1;
  function render(resetPage=true) {
    if(resetPage!==false)pageNumber=1;
    const query = search.value.trim().toLowerCase();
    const minimum = from.value;
    const maximum = through.value;
    through.setCustomValidity(minimum && maximum && minimum > maximum ? 'Choose an end date on or after the start date.' : '');
    matching = records.filter(record => {
      if (agency.value && agency.value !== record.jurisdiction) return false;
      if (stage.value && stage.value !== stageFor(record)) return false;
      const day = activityDay(record);
      if ((minimum || maximum) && (!day || (minimum && day < minimum) || (maximum && day > maximum))) return false;
      const text = [record.key, record.project_name, record.permit_number, record.address, record.apn, record.official_status,
        record.status, record.raw?.agency_case_number, record.raw?.agenda_item, record.raw?.approximate_location].join(' ').toLowerCase();
      return text.includes(query);
    });
    const page=RecordView.pageWindow(matching.length,document.querySelector('#page-size').value,pageNumber);
    pageNumber=page.page;
    document.querySelector('#previous-page').disabled=page.page===1;
    document.querySelector('#next-page').disabled=page.page===page.pages;
    document.querySelector('#page-summary').textContent=`Page ${page.page} of ${page.pages}`;
    const shown=matching.length?`${page.start+1}–${page.end}`:'0';
    count.textContent=`Published: ${records.length} ${recordCountLabel} · Matching: ${matching.length} · Shown: ${shown}`;
    if(minimum && maximum && minimum>maximum)count.textContent+=' · '+through.validationMessage;
    download.disabled = !fields?.length || !matching.length;
    table.replaceChildren(...matching.slice(page.start,page.end).map(record => showRecord(record, payload.as_of_date, columns)));
    if(!matching.length){const row=document.createElement('tr'),cell=row.insertCell();cell.colSpan=columns.length;cell.textContent='No records match these filters.';table.append(row);}
  }
  for (const field of [search, from, through]) field.addEventListener('input', render);
  for (const field of [agency, stage]) field.addEventListener('change', render);
  download.addEventListener('click', () => downloadRecordCsv(matching, fields, 'utah-' + recordView + '-filtered.csv'));
  document.querySelector('#previous-page').addEventListener('click',()=>{pageNumber--;render(false);});
  document.querySelector('#next-page').addEventListener('click',()=>{pageNumber++;render(false);});
  document.querySelector('#page-size').addEventListener('change',()=>render());
  render();
}

showRecordView().catch(() => {
  document.querySelector('#count').textContent = applicationView
    ? 'Building application history could not be loaded.'
    : 'Project activity could not be loaded.';
});
