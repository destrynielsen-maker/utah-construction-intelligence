/* Public record presentation only. This module never changes stored records. */
(function (root) {
  'use strict';
  const sensitiveParameter=/^(?:(?:access|id|auth)[_-]?token|token|auth|authorization|api[_-]?key|session(?:[_-]?id)?|sid|signature|sig|x-amz-.+|x-goog-.+)$/i;
  const sensitiveHash=/(?:[?&#])(?:(?:access|id|auth)[_-]?token|token|auth|authorization|api[_-]?key|session(?:[_-]?id)?|sid|signature|sig)=/i;
  function safeUrl(value) {
    if (typeof value !== 'string' || !value.trim() || /[\u0000-\u001f\u007f]/.test(value)) return null;
    try {
      const url = new URL(value);
      if (!['https:', 'http:'].includes(url.protocol) || url.username || url.password) return null;
      if ([...url.searchParams.keys()].some(key => sensitiveParameter.test(key)) || sensitiveHash.test(url.hash)) return null;
      return url.href;
    } catch { return null; }
  }
  function kindFor(url, fallback) {
    const parsed = new URL(url);
    if (/\.pdf$/i.test(parsed.pathname) || /^#page=\d+/i.test(parsed.hash)) return 'report';
    if (/\/(?:MapServer|FeatureServer)(?:\/|$)|\/resource\/|\/wp-json\/|\.(?:json|csv)$/i.test(parsed.pathname)) return fallback === 'dataset' ? 'dataset' : 'data';
    return fallback || 'source';
  }
  function links(candidates) {
    const seen = new Set();
    return candidates.flatMap(candidate => {
      const url = safeUrl(candidate.url);
      if (!url || seen.has(url)) return [];
      seen.add(url);
      const kind = kindFor(url, candidate.kind);
      const labels = {record: 'Official record', report: 'Official report', data: 'Official source data', dataset: 'Official dataset', search: 'Agency search', listing: 'Official listing', source: 'Official source'};
      return [{url, kind, label: labels[kind] || labels.source, note: candidate.note || ''}];
    });
  }
  function appendLinks(host, candidates) {
    for (const link of links(candidates)) {
      const row = document.createElement('div');
      const anchor = document.createElement('a');
      anchor.href = link.url;
      anchor.target = '_blank';
      anchor.rel = 'noopener noreferrer';
      anchor.textContent = link.label;
      row.append(anchor);
      if (link.note) {
        const note = document.createElement('small');
        note.textContent = link.note;
        row.append(note);
      }
      host.append(row);
    }
  }
  function label(key) {
    return String(key).replace(/_/g, ' ').replace(/\b\w/g, char => char.toUpperCase());
  }
  function publicText(value){
    return String(value??'').replace(/https?:\/\/[^\s<>"']+/gi,url=>safeUrl(url)?url:'[Temporary or restricted link omitted]');
  }
  function appendValue(host, value) {
    if (value === null || value === undefined || value === '') { host.textContent = 'Not reported'; return; }
    if (Array.isArray(value)) {
      if (!value.length) { host.textContent = 'None reported'; return; }
      const list = document.createElement('ul');
      for (const item of value) { const li = document.createElement('li'); appendValue(li, item); list.append(li); }
      host.append(list); return;
    }
    if (typeof value === 'object') {
      const list = document.createElement('dl');
      fields(list, Object.entries(value).map(([key, item]) => [label(key), item]));
      if (!Object.keys(value).length) list.textContent = 'Not reported';
      host.append(list); return;
    }
    if (typeof value === 'string' && /^https?:\/\//i.test(value)) {
      const url = safeUrl(value);
      if (!url) { host.textContent = 'Temporary or restricted link omitted; use the official source above.'; return; }
      const anchor = document.createElement('a');
      anchor.href = url; anchor.target = '_blank'; anchor.rel = 'noopener noreferrer'; anchor.textContent = value;
      host.append(anchor); return;
    }
    host.textContent = typeof value === 'boolean' ? (value ? 'Yes' : 'No') : publicText(value);
  }
  function fields(host, entries) {
    for (const [name, value] of entries) {
      const group = document.createElement('div');
      const term = document.createElement('dt'); term.textContent = publicText(name);
      const detail = document.createElement('dd');
      appendValue(detail,sensitiveParameter.test(String(name).replace(/\s/g,'_'))&&value?'[Temporary credential omitted]':value);
      group.append(term, detail); host.append(group);
    }
  }
  function pageWindow(total, size, page) {
    total = Math.max(0, Math.floor(Number(total) || 0));
    size = [25, 50, 100].includes(Number(size)) ? Number(size) : 50;
    const pages = Math.max(1, Math.ceil(total / size));
    page = Math.min(pages, Math.max(1, Math.floor(Number(page) || 1)));
    const start = (page - 1) * size;
    return {page, pages, size, start, end: Math.min(start + size, total), total};
  }
  root.RecordView = {safeUrl, links, appendLinks, fields, appendValue, label, publicText, pageWindow};
})(typeof window !== 'undefined' ? window : globalThis);
