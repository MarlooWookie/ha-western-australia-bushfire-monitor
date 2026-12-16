(() => {
  const source = document.querySelector('#history-source');
  const load = document.querySelector('#history-load');
  const download = document.querySelector('#history-export');
  const csv = document.querySelector('#history-csv');
  const status = document.querySelector('#history-status');
  const results = document.querySelector('#history-results');
  let loaded;
  const perthDate = new Intl.DateTimeFormat('en-AU', {
    timeZone: 'Australia/Perth', dateStyle: 'medium', timeStyle: 'short'
  });

  load.addEventListener('click', async () => {
    loaded = null;
    csv.disabled = download.disabled = load.disabled = source.disabled = true;
    results.replaceChildren();
    status.textContent = 'Loading snapshots…';
    try {
      const response = await fetch('api/history?' + new URLSearchParams({source: source.value}));
      if (!response.ok) throw new Error('History request failed');
      loaded = await response.json();
      for (const snapshot of loaded.snapshots) {
        const entry = document.createElement('details');
        const label = document.createElement('summary');
        label.textContent = perthDate.format(snapshot.fetched_at * 1000);
        const body = document.createElement('pre');
        body.textContent = JSON.stringify(snapshot.payload, null, 2);
        entry.append(label, body);
        results.append(entry);
      }
      const oldest = loaded.snapshots.at(-1);
      const newest = loaded.snapshots[0];
      status.textContent = newest
        ? `${loaded.snapshots.length} snapshots · ${perthDate.format(oldest.fetched_at * 1000)} to ${perthDate.format(newest.fetched_at * 1000)} (Perth)`
        : 'No snapshots collected for this feed yet.';
      csv.disabled = download.disabled = !newest;
    } catch {
      status.textContent = 'Could not load history. Try again from Open Web UI.';
    } finally {
      load.disabled = source.disabled = false;
    }
  });

  source.addEventListener('change', () => {
    loaded = null;
    csv.disabled = download.disabled = true;
    results.replaceChildren();
    status.textContent = '';
  });

  function saveReport(content, type, extension) {
    const url = URL.createObjectURL(new Blob([content], {type}));
    const link = document.createElement('a');
    link.href = url;
    link.download = `bushfire-${loaded.source}-snapshots.${extension}`;
    link.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  download.addEventListener('click', () => {
    if (loaded) saveReport(JSON.stringify(loaded, null, 2), 'application/json', 'json');
  });

  csv.addEventListener('click', () => {
    if (!loaded?.snapshots.length) return;
    const rows = ['snapshot_id,retrieved_at_utc,record_count'];
    for (const snapshot of loaded.snapshots) {
      const timestamp = new Date(snapshot.fetched_at * 1000).toISOString();
      const records = snapshot.payload.records;
      const count = Array.isArray(records) ? records.length : '';
      rows.push([Number(snapshot.id), timestamp, count].join(','));
    }
    saveReport(rows.join('\r\n') + '\r\n', 'text/csv;charset=utf-8', 'csv');
  });
})();
