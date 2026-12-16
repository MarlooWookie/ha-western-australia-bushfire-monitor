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

  function downloadReport(extension) {
    if (!loaded?.snapshots.length) return;
    const query = new URLSearchParams({source: loaded.source});
    for (const snapshot of loaded.snapshots) query.append('id', snapshot.id);
    const link = document.createElement('a');
    link.href = `api/history.${extension}?${query}`;
    link.download = `bushfire-${loaded.source}-snapshots.${extension}`;
    link.click();
  }

  download.addEventListener('click', () => downloadReport('json'));
  csv.addEventListener('click', () => downloadReport('csv'));
})();
