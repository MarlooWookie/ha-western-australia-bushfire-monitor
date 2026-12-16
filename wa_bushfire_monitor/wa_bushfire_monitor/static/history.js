(() => {
  const source = document.querySelector('#history-source');
  const load = document.querySelector('#history-load');
  const download = document.querySelector('#history-export');
  const csv = document.querySelector('#history-csv');
  const status = document.querySelector('#history-status');
  const results = document.querySelector('#history-results');
  const explorer = document.querySelector('#history-explorer');
  const snapshotPicker = document.querySelector('#history-snapshot');
  const search = document.querySelector('#history-search');
  const matchCount = document.querySelector('#history-match-count');
  const raw = document.querySelector('#history-raw');
  const more = document.querySelector('#history-more');
  const pageSize = 25;
  let visibleCount = pageSize;
  let loaded;
  const shareStatus = document.querySelector('#history-share-status');
  const exports = [
    {extension: 'json', button: download, label: 'Download JSON'},
    {extension: 'csv', button: csv, label: 'Download CSV report'}
  ];

  function resetShare() {
    shareStatus.textContent = '';
    for (const entry of exports) {
      entry.file = null;
      entry.button.textContent = entry.label;
    }
  }
  const perthDate = new Intl.DateTimeFormat('en-AU', {
    timeZone: 'Australia/Perth', dateStyle: 'medium', timeStyle: 'short'
  });

  function renderRecords() {
    const snapshot = loaded?.snapshots[Number(snapshotPicker.value)];
    if (!snapshot) return;
    const records = snapshot.payload.records;
    const query = search.value.trim().toLowerCase();
    const matches = Array.isArray(records)
      ? records.filter(record => JSON.stringify(record).toLowerCase().includes(query))
      : [];
    const visible = matches.slice(0, visibleCount);
    matchCount.textContent = matches.length
      ? `Showing ${visible.length} of ${matches.length} matching records`
      : query ? 'No records match your search.' : 'No records in this snapshot.';
    results.replaceChildren();
    for (const record of visible) {
      const entry = document.createElement('details');
      const summary = document.createElement('summary');
      summary.textContent = [record?.district || record?.local_government || record?.title || record?.name,
        record?.rating || record?.level || record?.status].filter(Boolean).join(' · ') || 'Record';
      const fields = document.createElement('dl');
      for (const [key, value] of Object.entries(record ?? {})) {
        const label = document.createElement('dt');
        label.textContent = key.replaceAll('_', ' ');
        const detail = document.createElement('dd');
        detail.textContent = value === null ? '—' : typeof value === 'object' ? JSON.stringify(value) : String(value);
        fields.append(label, detail);
      }
      entry.append(summary, fields);
      results.append(entry);
    }
    more.hidden = visible.length >= matches.length;
  }

  function selectSnapshot() {
    const snapshot = loaded?.snapshots[Number(snapshotPicker.value)];
    if (!snapshot) return;
    raw.textContent = JSON.stringify(snapshot.payload, null, 2);
    visibleCount = pageSize;
    renderRecords();
  }

  snapshotPicker.addEventListener('change', selectSnapshot);
  search.addEventListener('input', () => {
    visibleCount = pageSize;
    renderRecords();
  });
  more.addEventListener('click', () => {
    visibleCount += pageSize;
    renderRecords();
  });

  load.addEventListener('click', async () => {
    loaded = null;
    resetShare();
    csv.disabled = download.disabled = load.disabled = source.disabled = true;
    explorer.hidden = true;
    status.textContent = 'Loading snapshots…';
    try {
      const response = await fetch('api/history?' + new URLSearchParams({source: source.value}));
      if (!response.ok) throw new Error('History request failed');
      loaded = await response.json();
      const oldest = loaded.snapshots.at(-1);
      const newest = loaded.snapshots[0];
      status.textContent = newest
        ? `${loaded.snapshots.length} snapshots · ${perthDate.format(oldest.fetched_at * 1000)} to ${perthDate.format(newest.fetched_at * 1000)} (Perth)`
        : 'No snapshots collected for this feed yet.';
      if (newest) {
        snapshotPicker.replaceChildren(...loaded.snapshots.map((snapshot, index) =>
          new Option(`${perthDate.format(snapshot.fetched_at * 1000)} · #${snapshot.id}`, index)));
        search.value = '';
        selectSnapshot();
        explorer.hidden = false;
        await prepareShare(loaded);
        csv.disabled = download.disabled = false;
      }
    } catch {
      status.textContent = 'Could not load history. Try again from Open Web UI.';
    } finally {
      load.disabled = source.disabled = false;
    }
  });

  source.addEventListener('change', () => {
    loaded = null;
    resetShare();
    csv.disabled = download.disabled = true;
    explorer.hidden = true;
    status.textContent = '';
  });

  function reportUrl(batch, extension) {
    const query = new URLSearchParams({source: batch.source});
    for (const snapshot of batch.snapshots) query.append('id', snapshot.id);
    return `api/history.${extension}?${query}`;
  }

  async function prepareShare(batch) {
    if (typeof navigator.share !== 'function' || typeof navigator.canShare !== 'function') return;

    await Promise.all(exports.map(async entry => {
      const {extension, button} = entry;
      try {
        const filename = `bushfire-${batch.source}-snapshots.${extension}`;
        const type = extension === 'json' ? 'application/json' : 'text/csv';
        if (!navigator.canShare({files: [new File([' '], filename, {type})]})) return;
        const response = await fetch(reportUrl(batch, extension));
        if (!response.ok) return;
        const blob = await response.blob();
        const data = {files: [new File([blob], filename, {type})]};
        if (batch !== loaded || !navigator.canShare(data)) return;
        entry.file = data;
        button.textContent = `Share ${extension.toUpperCase()}`;
      } catch {
        // The download links remain available if share preparation fails.
      }
    }));
  }

  function downloadReport(extension) {
    if (!loaded?.snapshots.length) return;
    const link = document.createElement('a');
    link.href = reportUrl(loaded, extension);
    link.download = `bushfire-${loaded.source}-snapshots.${extension}`;
    link.click();
  }

  for (const entry of exports) {
    entry.button.addEventListener('click', async () => {
      if (!entry.file) {
        downloadReport(entry.extension);
        return;
      }
      const batch = loaded;
      shareStatus.textContent = '';
      try {
        await navigator.share(entry.file);
      } catch (error) {
        if (error.name !== 'AbortError' && batch === loaded) {
          entry.file = null;
          entry.button.textContent = entry.label;
          shareStatus.textContent = 'Sharing failed. Tap the download button to save the file.';
        }
      }
    });
  }
})();
