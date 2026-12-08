'use strict';

const $ = (sel) => document.querySelector(sel);
const $$ = (sel) => Array.from(document.querySelectorAll(sel));
const state = { meta: null, source: 'card', result: null, profile: null, markFilter: null, logSeen: 0, polling: null };

const MARK_CLASS = { '=': 'm-same', '≠': 'm-diff', '−': 'm-missing', '+': 'm-extra', '·': 'm-other', '?': 'm-other', '🔒': 'm-locked', '■': 'm-secret' };
const VERDICT_CLASS = { 'MATCH': 'match', 'DIFFERS': 'differs', 'INCOMPLETE EVIDENCE': 'incomplete' };

function el(tag, attrs = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(attrs)) {
    if (key === 'class') node.className = value;
    else if (key.startsWith('on')) node.addEventListener(key.slice(2), value);
    else if (value !== undefined && value !== null && value !== false) node.setAttribute(key, value === true ? '' : value);
  }
  for (const child of children.flat()) {
    if (child === null || child === undefined) continue;
    node.append(child instanceof Node ? child : document.createTextNode(String(child)));
  }
  return node;
}

async function api(path, body, raw) {
  const options = body === undefined ? {} : {
    method: 'POST',
    headers: raw ? { 'X-Inspector': '1', 'X-Filename': encodeURIComponent(raw) } : { 'X-Inspector': '1', 'Content-Type': 'application/json' },
    body: raw ? body : JSON.stringify(body),
  };
  const response = await fetch(path, options);
  const data = await response.json();
  if (!response.ok) throw new Error(data && data.error ? data.error : `HTTP ${response.status}`);
  return data;
}

function showError(message) {
  const box = $('#error');
  box.textContent = message || '';
  box.hidden = !message;
}

function setSessionStatus(text) {
  const node = $('#session-status');
  if (node && text) node.textContent = text;
  const footer = $('#status-message');
  if (footer && text) footer.replaceChildren(el('strong', {}, 'Status'), ' ' + text);
}

function syncLogTail() {
  const full = $('#log');
  const tail = $('#session-log-tail');
  if (!full || !tail) return;
  const lines = (full.textContent || '').trim().split('\n').filter(Boolean);
  tail.textContent = lines.slice(-8).join('\n');
  tail.scrollTop = tail.scrollHeight;
}

function pathCell(path) {
  const depth = (path.match(/\//g) || []).length;
  return el('td', { class: 'path', style: `padding-left:${0.45 + depth * 0.7}rem` }, path);
}

// ---------------------------------------------------------------- setup
async function init() {
  state.meta = await api('/api/meta');
  const meta = state.meta;
  const env = meta.environment;
  $('#env-pills').append(
    el('span', { class: 'pill ro' }, 'READ-ONLY'),
    el('span', { class: 'pill' }, 'SECRETS REDACTED'),
    el('span', { class: 'pill' + (env.pcsc.includes('available') ? ' on' : '') }, env.pcsc.includes('available') ? 'PC/SC ready' : 'No pyscard'),
    el('span', { class: 'pill' + (env.pysim.startsWith('pySim available') ? ' on' : '') }, env.pysim.startsWith('pySim available') ? 'pySim decoder' : 'No pySim'),
  );

  const iface = $('#interface');
  for (const [kind, label] of Object.entries(meta.interfaces)) iface.append(el('option', { value: kind }, label));
  iface.addEventListener('change', renderInterfaceOptions);
  renderInterfaceOptions();

  const depths = $('#depths');
  Object.entries(meta.depths).forEach(([key, label], index) => {
    depths.append(el('label', { class: 'radio' }, el('input', { type: 'radio', name: 'depth', value: key, checked: index === 0 }), label));
  });

  const kind = $('#baseline-kind');
  for (const [key, label] of Object.entries(meta.baseline_kinds)) kind.append(el('option', { value: key }, label));
  kind.addEventListener('change', renderBaseline);
  const variant = $('#variant');
  for (const name of meta.ts48_variants) {
    const label = name === 'auto' ? 'Auto: best fit of the installed variants' : name === 'summary' ? 'Bundled summary of the checked files' : name;
    variant.append(el('option', { value: name }, label));
  }
  $('#variant-hint').textContent = env.ts48_variants.length
    ? `Installed variants: ${env.ts48_variants.join(', ')}`
    : 'Per-variant references are not installed, so the bundled summary is used. A full TS.48 match cannot be claimed from the summary alone. Use "Another package" with the official TS48 v7 SAIP zip, or run build-reference.';
  renderBaseline();

  for (const [fmt, label] of Object.entries(meta.formats)) {
    $('#exports').append(el('button', { type: 'button', disabled: true, 'data-format': fmt, onclick: () => exportReport(fmt) }, label.replace(/ \(.*\)/, '')));
  }
  const legend = $('#legend');
  for (const [mark, meaning] of Object.entries(meta.marks)) legend.append(el('span', {}, el('b', {}, mark), meaning));

  $$('.seg').forEach((button) => button.addEventListener('click', () => setSource(button.dataset.source)));
  $$('.tab').forEach((button) => button.addEventListener('click', () => setTab(button.dataset.tab)));
  $('#run').addEventListener('click', run);
  $('#cancel').addEventListener('click', () => api('/api/cancel', {}));
  $('#recompare').addEventListener('click', recompare);
  $('#compare-filter').addEventListener('input', renderCompare);
  $('#only-diff').addEventListener('change', renderCompare);
  $('#files-filter').addEventListener('input', renderFiles);
  $('#files-filter-clear').addEventListener('click', () => { $('#files-filter').value = ''; renderFiles(); });
  $('#show-missing').addEventListener('change', renderFiles);
  $('#editable-only').addEventListener('change', renderFiles);
  $('#drawer-close').addEventListener('click', () => { $('#drawer').hidden = true; });
  $('#drawer').addEventListener('click', (event) => { if (event.target.id === 'drawer') $('#drawer').hidden = true; });
  document.addEventListener('keydown', (event) => { if (event.key === 'Escape') $('#drawer').hidden = true; });

  const job = await api('/api/job');
  if (job.state === 'running') startPolling();
  await refreshAll();
}

function setSource(source) {
  state.source = source;
  $$('.seg').forEach((button) => button.classList.toggle('active', button.dataset.source === source));
  $('#source-card').hidden = source !== 'card';
  $('#source-file').hidden = source !== 'file';
  $('#run').textContent = source === 'card' ? 'Read card and compare' : 'Open file and compare';
}

function setTab(tab) {
  $$('.tab').forEach((button) => button.classList.toggle('active', button.dataset.tab === tab));
  $$('.panel').forEach((panel) => { panel.hidden = panel.dataset.panel !== tab; });
}

function renderBaseline() {
  const kind = $('#baseline-kind').value;
  $('#baseline-ts48').hidden = kind !== 'ts48';
  $('#baseline-file').hidden = kind !== 'file';
}

function renderInterfaceOptions() {
  const kind = $('#interface').value;
  const box = $('#interface-options');
  box.replaceChildren();
  for (const option of state.meta.interface_options[kind] || []) {
    let input;
    if (option.choices) {
      input = el('select', { 'data-opt': option.name }, option.choices.map((choice) => el('option', { value: choice, selected: choice === option.default }, choice || 'preset')));
    } else if (option.device_list) {
      input = el('select', { 'data-opt': option.name });
      const refresh = el('button', { type: 'button', class: 'small-btn', title: 'Refresh devices', onclick: () => loadDevices(kind, input) }, '↻');
      box.append(el('label', { class: 'field' }, option.label, el('div', { class: 'row' }, input, refresh)));
      loadDevices(kind, input);
      continue;
    } else if (option.file) {
      input = el('input', { type: 'file', 'data-opt-file': option.name, accept: '.json,.txt,.der,.upp,.zip' });
    } else {
      input = el('input', { type: 'text', 'data-opt': option.name, value: option.default || '' });
    }
    box.append(el('label', { class: 'field' }, option.label, input, option.help ? el('span', { class: 'hint' }, option.help) : null));
  }
  if (kind === 'simulated') box.append(el('p', { class: 'hint' }, 'The simulated card answers the same read commands as a real card, using the chosen dump or package.'));
  if (['spi', 'i2c', 'i3c'].includes(kind)) box.append(el('p', { class: 'hint' }, 'Framing presets are starting points. Confirm NAD, length field and checksum against the eUICC or bridge datasheet.'));
}

async function loadDevices(kind, select) {
  select.replaceChildren(el('option', { value: '' }, 'Searching…'));
  try {
    const { devices } = await api(`/api/devices?kind=${encodeURIComponent(kind)}`);
    select.replaceChildren(el('option', { value: '' }, devices.length ? 'First available' : 'None found (connect and refresh)'),
      ...devices.map((name) => el('option', { value: name }, name)));
    if (devices.length) select.value = devices[0];
  } catch (error) {
    select.replaceChildren(el('option', { value: '' }, 'Could not list devices'));
  }
}

// ---------------------------------------------------------------- actions
async function upload(input) {
  const file = input && input.files && input.files[0];
  if (!file) return null;
  const data = await api('/api/upload', await file.arrayBuffer(), file.name);
  return data.upload;
}

async function baselineSpec() {
  const kind = $('#baseline-kind').value;
  if (kind === 'ts48') return { kind, variant: $('#variant').value };
  if (kind === 'file') {
    const token = await upload($('#baseline-upload'));
    const path = $('#baseline-path').value.trim();
    if (!token && !path) throw new Error('Choose the baseline file, or enter its path.');
    return { kind, upload: token, path, member: $('#baseline-member').value.trim() };
  }
  return { kind: 'none' };
}

async function run() {
  showError('');
  try {
    const baseline = await baselineSpec();
    if (state.source === 'card') {
      const kind = $('#interface').value;
      const options = {};
      $$('#interface-options [data-opt]').forEach((input) => { options[input.dataset.opt] = input.value; });
      const body = { kind, options, baseline, depth: (document.querySelector('input[name=depth]:checked') || {}).value || 'catalog', include_euicc: $('#include-euicc').checked };
      const pinInput = $('#pin');
      if (pinInput.value) body.pin = pinInput.value;
      pinInput.value = '';
      const fileInput = document.querySelector('#interface-options [data-opt-file]');
      if (fileInput) {
        body.upload = await upload(fileInput);
        if (!body.upload) throw new Error('Choose the dump or package for the simulated card.');
      }
      await api('/api/scan', body);
    } else {
      const token = await upload($('#source-upload'));
      const path = $('#source-path').value.trim();
      if (!token && !path) throw new Error('Choose a dump or package, or enter its path.');
      await api('/api/load', { upload: token, path, baseline });
    }
    $('#log').textContent = '';
    syncLogTail();
    state.logSeen = 0;
    startPolling();
  } catch (error) {
    showError(error.message);
  }
}

async function recompare() {
  showError('');
  try {
    state.result = await api('/api/compare', { baseline: await baselineSpec() });
    renderResult();
  } catch (error) {
    showError(error.message);
  }
}

async function exportReport(format) {
  showError('');
  try {
    const data = await api('/api/export', { format });
    const link = el('a', { href: data.url, download: data.name });
    document.body.append(link);
    link.click();
    link.remove();
  } catch (error) {
    showError(error.message);
  }
}

function startPolling() {
  setBusy(true);
  clearInterval(state.polling);
  state.polling = setInterval(poll, 400);
}

async function poll() {
  try {
    const job = await api(`/api/job?since=${state.logSeen}`);
    if (job.log.length) {
      $('#log').textContent += job.log.join('\n') + '\n';
      const line = job.log[job.log.length - 1];
      $('#progress-line').textContent = line;
      setSessionStatus(line);
      syncLogTail();
    }
    state.logSeen = job.log_total;
    if (job.state !== 'running') {
      clearInterval(state.polling);
      setBusy(false);
      if (job.state === 'error') showError(job.error);
      await refreshAll();
    }
  } catch (error) {
    clearInterval(state.polling);
    setBusy(false);
    showError(error.message);
  }
}

function setBusy(busy) {
  $('#progress').hidden = !busy;
  const title = state.source === 'card' ? 'Reading the card (read-only)…' : 'Opening the file…';
  $('#progress-title').textContent = title;
  if (busy) setSessionStatus(title);
  $('#run').disabled = busy;
  $('#cancel').hidden = !busy || state.source !== 'card';
}

async function refreshAll() {
  state.profile = await api('/api/profile');
  state.result = await api('/api/result');
  renderResult();
  renderFiles();
  renderEuicc();
  const hasProfile = state.profile && state.profile.source;
  $$('#exports button').forEach((button) => { button.disabled = !hasProfile; });
  $('#recompare').disabled = !hasProfile;
  if (hasProfile) {
    const edited = state.profile.edited ? ` · offline edits (${(state.profile.edited_keys || []).length})` : '';
    setSessionStatus(`Loaded ${state.profile.source}${edited}`);
  }
  syncLogTail();
}

// ---------------------------------------------------------------- rendering
function renderResult() {
  const banner = $('#banner');
  const result = state.result;
  const profile = state.profile || {};
  banner.className = 'banner';
  banner.replaceChildren();
  if (!profile.source) {
    banner.classList.add('empty');
    banner.append(el('div', { class: 'banner-title' }, 'No profile yet'),
      el('div', { class: 'banner-text' }, 'Choose a card interface and select Read card and compare, or open a dump or SAIP package.'));
  } else if (!result) {
    banner.classList.add('inventory');
    const editedNote = profile.edited
      ? ` Offline edits pending (${(profile.edited_keys || []).length}).`
      : '';
    banner.append(el('div', { class: 'banner-title' }, 'Inventory only'),
      el('div', { class: 'banner-text' }, `${profile.source} — no comparison was run.${editedNote}`));
  } else {
    banner.classList.add(VERDICT_CLASS[result.verdict]);
    const reason = (result.reasons && result.reasons[0]) || result.verdict_text || '';
    banner.append(
      el('div', { class: 'banner-row' },
        el('div', { class: 'banner-title' }, result.verdict),
        el('div', { class: 'banner-text' }, reason)),
      el('div', { class: 'small' }, `Profile: ${result.profile} · Baseline: ${result.baseline}`
        + (result.reasons && result.reasons.length > 1 ? ` · ${result.reasons.length} reasons` : '')));
  }
  const chips = $('#chips');
  chips.replaceChildren();
  if (result) {
    chips.append(el('button', { type: 'button', class: 'chip' + (state.markFilter ? '' : ' active'), onclick: () => { state.markFilter = null; renderResult(); } }, `All ${result.rows.length}`));
    for (const [mark, count] of Object.entries(result.counts)) {
      if (!count) continue;
      chips.append(el('button', { type: 'button', class: 'chip' + (state.markFilter === mark ? ' active' : ''), title: result.marks[mark],
        onclick: () => { state.markFilter = state.markFilter === mark ? null : mark; renderResult(); } }, `${mark} ${count}`));
    }
  }
  renderCompare();
  renderApps();
}

function showCompareSelection(row) {
  const box = $('#compare-selection');
  if (!box) return;
  box.replaceChildren(
    el('div', { class: 'selection-head' }, `${row.mark} ${row.name || row.key}`),
    el('div', { class: 'mono small' }, row.key),
    el('div', { class: 'selection-grid' },
      el('span', {}, 'Status'), el('span', {}, row.status || ''),
      el('span', {}, 'Expected'), el('span', {}, row.expected || ''),
      el('span', {}, 'Actual'), el('span', {}, row.actual || ''),
      el('span', {}, 'Details'), el('span', {}, (row.details || []).join('; ') || '—')),
    el('button', { type: 'button', class: 'ghost', onclick: () => openDiff(row) }, 'Open full detail'));
}

function renderCompare() {
  const body = $('#compare-table tbody');
  body.replaceChildren();
  const result = state.result;
  $('#compare-empty').hidden = !!(result && result.rows.length);
  if (!result) {
    $('#fit').hidden = true;
    $('#compare-count').textContent = '';
    return;
  }
  const text = $('#compare-filter').value.toLowerCase();
  const onlyDiff = $('#only-diff').checked;
  const rows = result.rows.filter((row) => {
    if (state.markFilter && row.mark !== state.markFilter) return false;
    if (onlyDiff && !['≠', '−', '+'].includes(row.mark) && row.status !== 'secret mismatch') return false;
    if (!text) return true;
    return [row.key, row.name, row.details.join(' '), row.status].join(' ').toLowerCase().includes(text);
  });
  $('#compare-count').textContent = `Showing ${rows.length} of ${result.rows.length}`;
  for (const row of rows) {
    const path = pathCell(row.key);
    if (row.critical) path.append(' ', el('span', { class: 'badge critical' }, 'critical'));
    body.append(el('tr', {
      class: MARK_CLASS[row.mark] || '',
      onclick: () => { showCompareSelection(row); openDiff(row); },
    },
      el('td', { class: 'mark', title: result.marks[row.mark] }, row.mark),
      path,
      el('td', {}, row.name),
      el('td', {}, row.expected),
      el('td', {}, row.actual),
      el('td', {}, row.details.join('; '))));
  }
  const fit = $('#fit');
  fit.replaceChildren();
  fit.hidden = !result.variant_fit.length;
  if (result.variant_fit.length) {
    fit.append(el('h3', {}, 'Baseline fit'), el('table', {},
      el('thead', {}, el('tr', {}, ['Baseline', 'Differences', 'Same', 'Verdict', ''].map((h) => el('th', {}, h)))),
      el('tbody', {}, result.variant_fit.map((item) => el('tr', {}, el('td', {}, item.baseline), el('td', {}, item.differences),
        el('td', {}, item.same), el('td', {}, item.verdict), el('td', {}, item.best ? 'best fit' : ''))))));
  }
}

function renderFiles() {
  const body = $('#files-table tbody');
  body.replaceChildren();
  const files = (state.profile && state.profile.files) || [];
  const text = $('#files-filter').value.trim().toLowerCase();
  const showMissing = $('#show-missing').checked;
  const editableOnly = $('#editable-only').checked;
  const rows = files.filter((row) => {
    if (!showMissing && row.Status === 'missing') return false;
    if (editableOnly && !row.Editable) return false;
    if (!text) return true;
    const haystack = `${row.Path} ${row.Name} ${row.File_ID || ''} ${row.Application || ''} ${row.Structure || ''}`.toLowerCase();
    return haystack.includes(text);
  });
  $('#files-empty').hidden = rows.length > 0;
  $('#files-count').textContent = files.length ? `Showing ${rows.length} of ${files.length}` : '';
  const banner = $('#files-edit-banner');
  const editedKeys = (state.profile && state.profile.edited_keys) || [];
  if (state.profile && state.profile.edited) {
    const sample = editedKeys.slice(0, 4).join(', ') + (editedKeys.length > 4 ? '…' : '');
    banner.hidden = false;
    banner.textContent = `Offline edits pending (${editedKeys.length} file${editedKeys.length === 1 ? '' : 's'}${sample ? ': ' + sample : ''}). In memory only — export JSON. Not written to the card.`;
  } else {
    banner.hidden = true;
    banner.textContent = '';
  }
  for (const row of rows) {
    const classes = [];
    if (row.Edited) classes.push('row-edited');
    if (row.Content === '[REDACTED]') classes.push('row-secret');
    body.append(el('tr', {
      class: classes.join(' '),
      onclick: () => { showFileSelection(row); openFile(row.Path); },
    },
      pathCell(row.Path), el('td', {}, row.Name), el('td', {}, row.Structure), el('td', {}, row.Size),
      el('td', { class: `status-${row.Status}` }, row.Status), el('td', { class: 'mono' }, row.SW),
      el('td', { class: 'mono' + (row.Content === '[REDACTED]' ? ' redacted' : '') }, row.Content)));
  }
}

function showFileSelection(row) {
  const box = $('#files-selection');
  if (!box) return;
  const preview = row.Content === '[REDACTED]'
    ? el('span', { class: 'redacted' }, '[REDACTED]')
    : el('span', { class: 'mono' }, (row.Content || '').slice(0, 96) + ((row.Content || '').length > 96 ? '…' : ''));
  box.replaceChildren(
    el('div', { class: 'selection-head' }, row.Name || row.Path),
    el('div', { class: 'mono small' }, row.Path),
    el('div', { class: 'selection-grid' },
      el('span', {}, 'Structure'), el('span', {}, row.Structure || ''),
      el('span', {}, 'Size'), el('span', {}, row.Size || ''),
      el('span', {}, 'Status'), el('span', { class: `status-${row.Status}` }, row.Status || ''),
      el('span', {}, 'SW'), el('span', { class: 'mono' }, row.SW || ''),
      el('span', {}, 'Editable'), el('span', {}, row.Editable ? 'yes' : 'no'),
      el('span', {}, 'Content'), preview),
    el('button', { type: 'button', class: 'ghost', onclick: () => openFile(row.Path) }, 'Open full detail / edit'));
}

function renderApps() {
  const body = $('#apps-table tbody');
  body.replaceChildren();
  const issues = $('#app-issues');
  issues.replaceChildren();
  const secrets = $('#secrets');
  secrets.replaceChildren();
  const result = state.result;
  let apps = result ? result.applications : [];
  if (!result && state.profile && state.profile.applications) {
    apps = Object.entries(state.profile.applications).map(([name, app]) => ({ mark: '', application: name, expected_aid: '', actual_aid: app.aid, in_ef_dir: app.in_ef_dir, channel: app.channel, status: app.selected === false ? 'not selectable' : 'present' }));
  }
  for (const app of apps) {
    body.append(el('tr', { class: MARK_CLASS[app.mark] || '' }, el('td', { class: 'mark' }, app.mark), el('td', {}, app.application),
      el('td', { class: 'mono' }, app.expected_aid), el('td', { class: 'mono' }, app.actual_aid), el('td', {}, String(app.in_ef_dir ?? '')),
      el('td', {}, String(app.channel ?? '')), el('td', {}, app.status)));
  }
  const checks = (result && result.rule_checks && result.rule_checks.application_checks) || {};
  for (const [name, check] of Object.entries(checks)) {
    for (const issue of check.issues || []) issues.append(el('li', {}, `${name}: ${issue}`));
    if (check.note) issues.append(el('li', { class: 'small' }, `${name}: ${check.note}`));
  }
  if (result && result.secrets.length) {
    secrets.append(el('h3', {}, 'Secret profile elements (values never shown)'), el('table', {},
      el('thead', {}, el('tr', {}, el('th', {}, 'Mark'), el('th', {}, 'Element'), el('th', {}, 'Result'))),
      el('tbody', {}, result.secrets.map((item) => el('tr', {}, el('td', { class: 'mark' }, '■'), el('td', {}, item.element), el('td', {}, item.status))))));
  }
}

function renderEuicc() {
  const body = $('#euicc-table tbody');
  body.replaceChildren();
  const rows = (state.profile && state.profile.euicc) || [];
  $('#euicc-empty').hidden = rows.length > 0;
  for (const [field, value] of rows) body.append(el('tr', {}, el('td', {}, field), el('td', { class: 'mono' }, value)));
}

// ---------------------------------------------------------------- detail drawer
function hexView(hex, diffs, recordSize) {
  const marked = new Set(diffs || []);
  const box = el('div', { class: 'hex' });
  if (!hex) { box.append(el('span', { class: 'small' }, 'No content')); return box; }
  const bytes = hex.match(/../g) || [];
  bytes.forEach((byte, index) => {
    if (recordSize && index % recordSize === 0) {
      if (index) box.append(el('br'));
      box.append(el('span', { class: 'rec' }, `#${index / recordSize + 1}`));
    }
    box.append(marked.has(index) ? el('span', { class: 'd' }, byte) : byte, ' ');
  });
  return box;
}

function kv(pairs) {
  return el('div', { class: 'kv' }, pairs.filter(([, v]) => v !== undefined && v !== null && v !== '').flatMap(([k, v]) => [el('div', {}, k), el('div', {}, String(v))]));
}

function openDiff(row) {
  $('#drawer-title').textContent = `${row.mark} ${row.name} — ${row.key}`;
  const body = $('#drawer-body');
  body.replaceChildren(kv([['Status', row.status], ['Expected', row.expected], ['Actual', row.actual], ['Application', row.application],
    ['Critical TS.48 file', row.critical ? 'yes' : ''], ['Details', row.details.join('; ')]]));
  if (row.sensitive) body.append(el('p', { class: 'redacted' }, 'Secret file: content is never shown. Only match / mismatch / not provided is reported.'));
  if (row.expected_hex || row.actual_hex) {
    const recordSize = row.diff_records.length ? row.record_size : 0;
    body.append(el('h3', {}, 'Expected'), hexView(row.expected_hex, row.diff_bytes, recordSize),
      el('h3', {}, 'Actual'), hexView(row.actual_hex, row.diff_bytes, recordSize));
  }
  const record = (state.profile && state.profile.files || []).find((item) => item.Path === row.key);
  if (record && !row.expected_hex) body.append(el('button', { type: 'button', class: 'ghost', onclick: () => openFile(row.key) }, 'Show file content'));
  $('#drawer').hidden = false;
}

function editPayload(key, area, mode) {
  const payload = { key };
  if (mode === 'records') {
    payload.records_hex = area.value.split(/\r?\n/).map((line) => line.trim()).filter(Boolean);
  } else {
    payload.content_hex = area.value.trim();
  }
  return payload;
}

async function refreshEditStatus(statusEl, key, area, mode) {
  try {
    const result = await api('/api/file/validate', editPayload(key, area, mode));
    statusEl.className = 'edit-status ' + (result.ok ? 'ok' : 'bad');
    statusEl.textContent = (result.ok ? 'OK — ' : 'Invalid — ') + result.message;
  } catch (error) {
    statusEl.className = 'edit-status bad';
    statusEl.textContent = 'Invalid — ' + error.message;
  }
}

async function openFile(key) {
  try {
    const record = await api(`/api/file?key=${encodeURIComponent(key)}`);
    const edit = record.edit || {};
    $('#drawer-title').textContent = `${record.name || key} — ${key}`;
    const body = $('#drawer-body');
    body.replaceChildren(kv([['File ID', record.file_id], ['Application', record.application], ['Structure', record.structure],
      ['Size', record.length], ['Record size', record.record_size], ['Records', record.num_records], ['Access', record.access_type],
      ['Channel', record.channel], ['Status', record.read_status], ['Status word', record.sw], ['AID', record.aid],
      ['Edited offline', record.edited ? 'yes' : ''], ['Note', record.content_note || record.notes]]));
    if (edit.editable === false) {
      body.append(el('p', { class: edit.mode === 'secret' ? 'redacted' : 'small' }, edit.reason || 'Not editable.'));
    }
    if (edit.mode !== 'secret' && record.records_hex && Array.isArray(record.records_hex)) {
      body.append(el('h3', {}, 'Records'), hexView(record.records_hex.join(''), [], record.record_size || (record.records_hex[0] || '').length / 2));
    } else if (edit.mode !== 'secret' && record.content_hex) {
      body.append(el('h3', {}, 'Content'), hexView(record.content_hex, [], 0));
    }
    if (record.fcp_hex && record.fcp_hex !== '[REDACTED]') body.append(el('h3', {}, 'FCP'), el('div', { class: 'hex' }, record.fcp_hex.match(/../g).join(' ')));
    if (edit.editable) {
      const mode = edit.mode === 'records' ? 'records' : 'transparent';
      body.append(el('h3', {}, 'Edit content (offline — not written to the card)'));
      body.append(el('p', { class: 'small' }, edit.reason || ''));
      const area = el('textarea', {
        rows: '6',
        style: 'width:100%;font-family:ui-monospace,Consolas,monospace;font-size:12px;',
        placeholder: mode === 'records' ? 'One hex record per line' : 'Hex content',
      });
      area.value = mode === 'records'
        ? (record.records_hex || []).join('\n')
        : (record.content_hex || '');
      const statusEl = el('div', { class: 'edit-status' }, '');
      const apply = el('button', { type: 'button' }, 'Apply edit');
      let validateTimer = null;
      const scheduleValidate = () => {
        clearTimeout(validateTimer);
        validateTimer = setTimeout(() => refreshEditStatus(statusEl, key, area, mode), 200);
      };
      area.addEventListener('input', scheduleValidate);
      apply.addEventListener('click', async () => {
        try {
          const result = await api('/api/file/edit', editPayload(key, area, mode));
          state.profile = result.profile;
          state.result = null;
          renderResult();
          renderFiles();
          renderEuicc();
          showError('');
          await openFile(key);
        } catch (error) {
          statusEl.className = 'edit-status bad';
          statusEl.textContent = 'Invalid — ' + error.message;
          showError(error.message);
        }
      });
      body.append(area, statusEl, el('p', { class: 'small' }, 'Export → JSON to keep changes. Edits stay in memory until then.'), apply);
      scheduleValidate();
    }
    $('#drawer').hidden = false;
  } catch (error) {
    showError(error.message);
  }
}

init().catch((error) => showError(`Could not start: ${error.message}`));
