/* Keep evidence provenance consistent across all Utah record views. */
function utahAgencyLinkKind(value){
  const safe=RecordView.safeUrl(value);
  if(!safe)return null;
  const url=new URL(safe),uuid='[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}';
  if(/^#\/(?:permit|plan)\//i.test(url.hash))return new RegExp('^#/(?:permit|plan)/'+uuid+'/?$','i').test(url.hash)?'record':null;
  if(/\/PermittingPublic\/PermitLandingPagePublic\/Index\//i.test(url.pathname))return new RegExp('/PermittingPublic/PermitLandingPagePublic/Index/'+uuid+'/?$','i').test(url.pathname)?'record':null;
  if(/\/Permit\/Status\/?$/i.test(url.pathname)&&/^\d+$/.test(url.searchParams.get('permitId')||''))return 'record';
  if(/\/Cap\/CapDetail\.aspx$/i.test(url.pathname)&&['capID1','capID2','capID3','agencyCode'].every(key=>/^[A-Za-z0-9_-]+$/.test(url.searchParams.get(key)||'')))return 'record';
  return 'search';
}
function utahRecordLinks(record) {
  const explicit=[record.official_record_url,record.government_record_url,record.raw?.record_url];
  const agencyKind=utahAgencyLinkKind(record.agency_permit_url);
  const candidates=RecordView.links([
    ...explicit.filter(url=>utahAgencyLinkKind(url)!==null).map(url=>({url,kind:'record'})),
    {url:agencyKind==='record'?record.agency_permit_url:null,kind:'record'},
    {url:record.source_url,kind:'source'},
    {url:agencyKind==='search'?record.agency_permit_url:null,kind:'search',note:'Search using the recorded permit or case number.'}
  ]);
  const rank={record:0,report:1,data:2,dataset:2,source:3,listing:4,search:5};
  return candidates.sort((a,b)=>rank[a.kind]-rank[b.kind]);
}
function utahEvidenceHtml(record) {
  const links=utahRecordLinks(record),primary=links[0];
  const number=esc(record.permit_number||record.raw?.agency_case_number||'Record');
  const official=primary?`<a href="${esc(primary.url)}" target="_blank" rel="noopener noreferrer">${number}</a><small class="muted">${esc(primary.label)}</small>`:`<span>${number}</span><small class="muted">Official link unavailable</small>`;
  return `${official}<a class="record-detail-link" href="permit.html?id=${encodeURIComponent(record.key)}">View full details</a>`;
}
