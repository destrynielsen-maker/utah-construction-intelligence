function downloadRecordCsv(records, fields, filename) {
  const quote = value => {
    const text = String(value ?? '');
    const safe = typeof value !== 'number' && /^(?:\s*[=+\-@]|[\t\r\n])/.test(text) ? "'" + text : text;
    return '"' + safe.replace(/"/g, '""') + '"';
  };
  const rows = records.map(record => fields.map(field => quote(
    field === 'issued_date' && record.record_stage === 'project' ? '' :
      record[field] !== null && typeof record[field] === 'object' ? JSON.stringify(record[field]) : record[field]
  )).join(','));
  const file = new Blob([[fields.join(','), ...rows].join('\r\n') + '\r\n'], {type: 'text/csv;charset=utf-8'});
  const url = URL.createObjectURL(file);
  const link = document.createElement('a');
  link.href = url;
  link.download = filename;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
