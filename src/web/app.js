'use strict';

const $ = (sel) => document.querySelector(sel);
const $$ = (sel) => Array.from(document.querySelectorAll(sel));
const PREFS_KEY = 'ts48-inspector-prefs-v1';
const state = {
  meta: null, source: 'card', result: null, profile: null, markFilter: null, logSeen: 0, polling: null,
  onlyDiffTouched: false, view: 'setup', busyLabel: '',
};

const MARK_CLASS = { '=': 'm-same', '≠': 'm-diff', '−': 'm-missing', '+': 'm-extra', '·': 'm-other', '?': 'm-other', '🔒': 'm-locked', '■': 'm-secret' };
const VERDICT_CLASS = { 'MATCH': 'match', 'DIFFERS': 'differs', 'INCOMPLETE EVIDENCE': 'incomplete' };
const DIFF_MARKS = new Set(['≠', '−', '+']);

function loadPrefs() {
  try { return JSON.parse(localStorage.getItem(PREFS_KEY) || '{}') || {}; } catch (_e) { return {}; }
}

function savePrefs(patch) {
  const next = { ...loadPrefs(), ...patch };
  try { localStorage.setItem(PREFS_KEY, JSON.stringify(next)); } catch (_e) { /* private mode */ }
}

function toast(message) {
  const existing = $('.toast');
  if (existing) existing.remove();
  const node = el('div', { class: 'toast', role: 'status' }, message);
  document.body.append(node);
  setTimeout(() => node.remove(), 1800);
}

async function copyText(text) {
  if (!text) return;
  try {
    await navigator.clipboard.writeText(text);
    toast('Copied');
  } catch (_e) {
    const area = el('textarea', {});
    area.value = text;
    document.body.append(area);
    area.select();
    document.execCommand('copy');
    area.remove();
    toast('Copied');
  }
}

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

function inspectorToken() {
  if (state.meta && state.meta.token) return state.meta.token;
  const meta = document.querySelector('meta[name="inspector-token"]');
  return meta ? meta.getAttribute('content') : '';
}

async function api(path, body, raw) {
  const options = body === undefined ? {} : {
    method: 'POST',
    headers: raw
      ? { 'X-Inspector': inspectorToken(), 'X-Filename': encodeURIComponent(raw) }
      : { 'X-Inspector': inspectorToken(), 'Content-Type': 'application/json' },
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

// ---------------------------------------------------------------- setup
async function init() {
  state.meta = await api('/api/meta');
  const meta = state.meta;
  const env = meta.environment;
  const prefs = loadPrefs();
  $('#env-pills').append(
    el('span', { class: 'pill ro' }, 'Read-only'),
    el('span', { class: 'pill' + (env.pcsc.includes('available') ? ' on' : '') }, env.pcsc.includes('available') ? 'PC/SC ready' : 'No pyscard'),
    el('span', { class: 'pill' + (env.pysim.startsWith('pySim available') ? ' on' : '') }, env.pysim.startsWith('pySim available') ? 'pySim decoder' : 'No pySim'),
    env.demo_scan ? el('span', { class: 'pill on' }, 'Sample ready') : null,
  );

  const iface = $('#interface');
  for (const [kind, label] of Object.entries(meta.interfaces)) iface.append(el('option', { value: kind }, label));
  if (prefs.interface && meta.interfaces[prefs.interface]) iface.value = prefs.interface;
  iface.addEventListener('change', () => { savePrefs({ interface: iface.value }); renderInterfaceOptions(); });
  renderInterfaceOptions();

  const depths = $('#depths');
  Object.entries(meta.depths).forEach(([key, label], index) => {
    const checked = prefs.depth ? prefs.depth === key : index === 0;
    depths.append(el('label', { class: 'radio' }, el('input', { type: 'radio', name: 'depth', value: key, checked }), label));
  });
  depths.addEventListener('change', () => {
    const selected = (document.querySelector('input[name=depth]:checked') || {}).value;
    if (selected) savePrefs({ depth: selected });
  });

  const kind = $('#baseline-kind');
  for (const [key, label] of Object.entries(meta.baseline_kinds)) kind.append(el('option', { value: key }, label));
  if (prefs.baselineKind && meta.baseline_kinds[prefs.baselineKind]) kind.value = prefs.baselineKind;
  kind.addEventListener('change', () => { savePrefs({ baselineKind: kind.value }); renderBaseline(); });
  const variant = $('#variant');
  for (const name of meta.ts48_variants) {
    const label = name === 'auto' ? 'Auto: best fit of the installed variants' : name === 'summary' ? 'Bundled summary of the checked files' : name;
    variant.append(el('option', { value: name }, label));
  }
  if (prefs.variant && meta.ts48_variants.includes(prefs.variant)) variant.value = prefs.variant;
  variant.addEventListener('change', () => savePrefs({ variant: variant.value }));
  $('#variant-hint').textContent = env.ts48_variants.length
    ? `Installed variants: ${env.ts48_variants.join(', ')}`
    : 'Per-variant references are not installed, so the bundled summary is used. A full TS.48 match cannot be claimed from the summary alone. Use "Another package" with the official TS48 v7 SAIP zip, or run build-reference.';
  renderBaseline();

  for (const [fmt, label] of Object.entries(meta.formats)) {
    $('#exports').append(el('button', { type: 'button', disabled: true, 'data-format': fmt, onclick: () => exportReport(fmt) }, label.replace(/ \(.*\)/, '')));
  }
  const legend = $('#legend');
  for (const [mark, meaning] of Object.entries(meta.marks)) legend.append(el('span', {}, el('b', {}, mark), meaning));

  $$('.sidebar .seg[data-source]').forEach((button) => button.addEventListener('click', () => setSource(button.dataset.source)));
  $$('.tab').forEach((button) => button.addEventListener('click', () => setTab(button.dataset.tab)));
  $$('#view-toggle .seg').forEach((button) => button.addEventListener('click', () => setView(button.dataset.view)));
  $('#run').addEventListener('click', run);
  $('#demo').addEventListener('click', runDemo);
  $('#banner-demo')?.addEventListener('click', runDemo);
  if (!meta.demo_available) {
    $('#demo').hidden = true;
    const bannerDemo = $('#banner-demo');
    if (bannerDemo) bannerDemo.hidden = true;
  }
  $('#cancel').addEventListener('click', () => api('/api/cancel', {}));
  $('#recompare').addEventListener('click', recompare);
  $('#save-scan').addEventListener('click', saveScan);
  $('#compare-filter').addEventListener('input', renderCompare);
  $('#only-diff').addEventListener('change', () => {
    state.onlyDiffTouched = true;
    savePrefs({ onlyDiff: $('#only-diff').checked });
    renderCompare();
  });
  if (prefs.onlyDiff) {
    $('#only-diff').checked = true;
    state.onlyDiffTouched = true;
  }
  $('#files-filter').addEventListener('input', renderFiles);
  $('#files-filter-clear').addEventListener('click', () => { $('#files-filter').value = ''; renderFiles(); });
  $('#show-missing').addEventListener('change', renderFiles);
  $('#editable-only').addEventListener('change', renderFiles);
  $('#drawer-close').addEventListener('click', () => { $('#drawer').hidden = true; });
  $('#drawer').addEventListener('click', (event) => { if (event.target.id === 'drawer') $('#drawer').hidden = true; });
  document.addEventListener('keydown', onKey);
  setSource(prefs.source === 'file' ? 'file' : 'card');
  setView(window.matchMedia('(max-width: 980px)').matches ? 'setup' : 'results');
  window.matchMedia('(max-width: 980px)').addEventListener('change', (event) => {
    if (!event.matches) setView('results');
  });
  await setupUsingMenu();
  setupToolsMenu();

  const job = await api('/api/job');
  if (job.state === 'running') startPolling();
  await refreshAll();
}

async function setupUsingMenu() {
  const help = await api('/api/help');
  state.help = help;
  const box = $('#using-topics');
  box.replaceChildren();
  for (const topic of help.topics) {
    box.append(el(
      'button',
      { type: 'button', class: 'using-topic', onclick: () => showHelpTopic(topic.id) },
      el('strong', {}, topic.title),
      el('span', {}, topic.summary),
    ));
  }
  const toggle = $('#using-toggle');
  toggle.addEventListener('click', (event) => {
    event.stopPropagation();
    const open = $('#using-panel').hidden;
    if (open) openUsingMenu();
    else closeUsingMenu();
  });
  document.addEventListener('click', (event) => {
    if (!$('#using-menu').contains(event.target)) closeUsingMenu();
  });
  $('#help-close').addEventListener('click', () => { $('#help-drawer').hidden = true; });
  $('#help-drawer').addEventListener('click', (event) => {
    if (event.target.id === 'help-drawer') $('#help-drawer').hidden = true;
  });
}

function openUsingMenu() {
  closeToolsMenu();
  $('#using-panel').hidden = false;
  $('#using-toggle').setAttribute('aria-expanded', 'true');
}

function closeUsingMenu() {
  $('#using-panel').hidden = true;
  $('#using-toggle').setAttribute('aria-expanded', 'false');
}

function setupToolsMenu() {
  const toggle = $('#tools-toggle');
  toggle.addEventListener('click', (event) => {
    event.stopPropagation();
    if ($('#tools-panel').hidden) openToolsMenu();
    else closeToolsMenu();
  });
  document.addEventListener('click', (event) => {
    if (!$('#tools-menu').contains(event.target)) closeToolsMenu();
  });
  $('#tool-inspect').addEventListener('click', inspectCurrent);
  $('#tool-find').addEventListener('click', findInCurrent);
  $('#tool-copy-verdict').addEventListener('click', copyVerdict);
  $('#tool-self-test').addEventListener('click', runSelfTest);
}

function openToolsMenu() {
  closeUsingMenu();
  $('#tools-panel').hidden = false;
  $('#tools-toggle').setAttribute('aria-expanded', 'true');
}

function closeToolsMenu() {
  $('#tools-panel').hidden = true;
  $('#tools-toggle').setAttribute('aria-expanded', 'false');
}

function showToolResult(title, bodyNodes) {
  closeToolsMenu();
  $('#help-title').textContent = title;
  $('#help-summary').textContent = '';
  $('#help-body').replaceChildren(...bodyNodes);
  $('#help-manual-link').href = '/manual';
  $('#help-manual-link').textContent = 'Open User Manual';
  $('#help-drawer').hidden = false;
}

async function inspectCurrent() {
  try {
    const summary = await api('/api/inspect');
    const lines = [
      `Source: ${summary.source}`,
      `Files: ${summary.file_count}  ${JSON.stringify(summary.status_counts)}`,
      `Complete: ${summary.complete}`,
      '',
      'Critical TS.48 files:',
      ...summary.critical.map((item) => `${item.present ? '✓' : '−'} ${item.name} (${item.status})`),
    ];
    if (summary.applications && summary.applications.length) {
      lines.push('', 'Applications:');
      summary.applications.forEach((app) => lines.push(`${app.name}: ${app.aid || '—'}`));
    }
    showToolResult('Inspect profile', [el('pre', { class: 'help-body' }, lines.join('\n'))]);
  } catch (error) {
    showError(error.message);
    closeToolsMenu();
  }
}

async function findInCurrent() {
  const query = window.prompt('Find files (path, name or file ID contains):');
  if (!query) {
    closeToolsMenu();
    return;
  }
  try {
    const data = await api(`/api/find?q=${encodeURIComponent(query)}`);
    if (!data.hits.length) {
      showToolResult('Find files', [el('p', {}, `No files matched “${query}”.`)]);
      return;
    }
    const list = el('ul');
    data.hits.forEach((row) => list.append(el('li', {}, `${row.Path}  ${row.Name || ''}  ${row.Status || ''}`)));
    showToolResult(`Find: ${query}`, [list]);
  } catch (error) {
    showError(error.message);
    closeToolsMenu();
  }
}

async function copyVerdict() {
  try {
    let text = '';
    if (state.result) {
      text = `${state.result.verdict}\nBaseline: ${state.result.baseline_label || ''}\n${(state.result.reasons || []).join('\n')}`;
    } else if (state.profile) {
      text = `Inventory only: ${state.profile.source} (${(state.profile.files || []).length} files)`;
    } else {
      throw new Error('Read a card or load a file first');
    }
    await navigator.clipboard.writeText(text);
    showToolResult('Copy verdict', [el('p', {}, 'Verdict copied to the clipboard.'), el('pre', { class: 'help-body' }, text)]);
  } catch (error) {
    showError(error.message);
    closeToolsMenu();
  }
}

async function runSelfTest() {
  try {
    const report = await api('/api/self-test');
    const list = el('ul');
    report.results.forEach((item) => {
      list.append(el('li', {}, `${item.ok ? '✓' : '✗'} ${item.name}: ${item.detail}`));
    });
    showToolResult(
      `Self-test ${report.ok ? 'passed' : 'failed'} (${report.passed}/${report.total})`,
      [list],
    );
  } catch (error) {
    showError(error.message);
    closeToolsMenu();
  }
}

function renderHelpMarkdown(text) {
  // Tiny subset for topic bodies: paragraphs and pipe tables.
  const blocks = String(text || '').trim().split(/\n\n+/);
  const nodes = [];
  for (const block of blocks) {
    const lines = block.split('\n').map((line) => line.trim()).filter(Boolean);
    if (lines.length >= 2 && lines.every((line) => line.startsWith('|'))) {
      const rows = lines.filter((line) => !/^\|?\s*[:\-|= ]+\|/.test(line));
      const table = el('table');
      rows.forEach((line, index) => {
        const cells = line.replace(/^\|/, '').replace(/\|$/, '').split('|').map((cell) => cell.trim());
        const tr = el('tr');
        cells.forEach((cell) => tr.append(el(index === 0 ? 'th' : 'td', {}, cell)));
        table.append(tr);
      });
      nodes.push(table);
      continue;
    }
    nodes.push(el('p', {}, block));
  }
  return nodes;
}

function showHelpTopic(topicId) {
  const topic = (state.help && state.help.topics || []).find((item) => item.id === topicId);
  if (!topic) return;
  closeUsingMenu();
  $('#help-title').textContent = topic.title;
  $('#help-summary').textContent = topic.summary;
  $('#help-body').replaceChildren(...renderHelpMarkdown(topic.body));
  const link = $('#help-manual-link');
  link.href = topic.manual_url || '/manual';
  link.textContent = 'Open this section in the User Manual';
  $('#help-drawer').hidden = false;
}

function setSource(source) {
  state.source = source;
  savePrefs({ source });
  $$('.sidebar .seg[data-source]').forEach((button) => button.classList.toggle('active', button.dataset.source === source));
  $('#source-card').hidden = source !== 'card';
  $('#source-file').hidden = source !== 'file';
  $('#run').textContent = source === 'card' ? 'Read card and compare' : 'Open file and compare';
}

function setView(view) {
  state.view = view;
  document.body.classList.toggle('show-setup', view === 'setup');
  document.body.classList.toggle('show-results', view === 'results');
  $$('#view-toggle .seg').forEach((button) => button.classList.toggle('active', button.dataset.view === view));
}

function onKey(event) {
  if (event.key === 'Escape') {
    $('#drawer').hidden = true;
    if ($('#help-drawer')) $('#help-drawer').hidden = true;
    if (typeof closeUsingMenu === 'function') closeUsingMenu();
    if (typeof closeToolsMenu === 'function') closeToolsMenu();
    return;
  }
  if (event.key === 'F1') {
    event.preventDefault();
    if (typeof openUsingMenu === 'function') openUsingMenu();
    return;
  }
  const typing = /^(INPUT|TEXTAREA|SELECT)$/.test((event.target && event.target.tagName) || '');
  if (!typing && event.key === '/') {
    event.preventDefault();
    const active = $$('.panel').find((panel) => !panel.hidden);
    const filter = active && active.querySelector('input[type=search]');
    if (filter) filter.focus();
  }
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
  if (kind === 'virtual') {
    box.append(el('p', { class: 'hint' },
      'Built-in virtual eSIM — no hardware. Answers the same read APDUs as a real card. '
      + 'Test credentials: PIN1=1234, PIN2=5678, ADM=0123456789ABCDEF (ref 0x0A). Never logged or exported.'));
  }
  if (kind === 'simulated') {
    box.append(el('p', { class: 'hint' },
      'Leave the file empty to use the built-in virtual eSIM, or choose a dump/package. '
      + 'The simulated card answers the same read commands as a real card.'));
  }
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
      const pin2Input = $('#pin2');
      const admInput = $('#adm');
      if (pinInput.value) body.pin = pinInput.value;
      if (pin2Input.value) body.pin2 = pin2Input.value;
      if (admInput.value) body.adm = admInput.value;
      body.adm_ref = $('#adm-ref').value || '0x0A';
      pinInput.value = '';
      pin2Input.value = '';
      admInput.value = '';
      const fileInput = document.querySelector('#interface-options [data-opt-file]');
      if (fileInput) {
        body.upload = await upload(fileInput);
        if (!body.upload) body.options.source = 'virtual';
      }
      await api('/api/scan', body);
      afterJobStarted('Reading the card (read-only)…');
    } else {
      const token = await upload($('#source-upload'));
      const path = $('#source-path').value.trim();
      if (!token && !path) throw new Error('Choose a dump or package, or enter its path.');
      await api('/api/load', { upload: token, path, baseline });
      afterJobStarted('Opening the file…');
    }
  } catch (error) {
    showError(error.message);
  }
}

async function runDemo() {
  showError('');
  try {
    const baseline = await baselineSpec();
    await api('/api/demo', { baseline });
    afterJobStarted('Loading the sample profile…');
  } catch (error) {
    showError(error.message);
  }
}

function afterJobStarted(busyLabel) {
  $('#log').textContent = '';
  state.logSeen = 0;
  state.busyLabel = busyLabel || '';
  state.onlyDiffTouched = loadPrefs().onlyDiff ? true : false;
  setView('results');
  setTab('compare');
  startPolling();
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
    const data = await api('/api/export', {
      format,
      differences_only: $('#export-diffs-only') ? $('#export-diffs-only').checked : false,
    });
    const link = el('a', { href: data.url, download: data.name });
    document.body.append(link);
    link.click();
    link.remove();
  } catch (error) {
    showError(error.message);
  }
}

async function saveScan() {
  showError('');
  try {
    const data = await api('/api/save-scan', {});
    const link = el('a', { href: data.url, download: data.name });
    document.body.append(link);
    link.click();
    link.remove();
    toast('Scan saved');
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
      $('#progress-line').textContent = job.log[job.log.length - 1];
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
  if (busy) {
    $('#progress-title').textContent = state.busyLabel
      || (state.source === 'card' ? 'Reading the card (read-only)…' : 'Opening the file…');
  }
  $('#run').disabled = busy;
  if ($('#demo')) $('#demo').disabled = busy;
  const bannerDemo = $('#banner-demo');
  if (bannerDemo) bannerDemo.disabled = busy;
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
  if ($('#save-scan')) $('#save-scan').disabled = !hasProfile;
}

// ---------------------------------------------------------------- rendering
function maybeAutoOnlyDiff(result) {
  if (!result || state.onlyDiffTouched) return;
  const hasDiffs = Object.entries(result.counts || {}).some(([mark, count]) => DIFF_MARKS.has(mark) && count);
  if (hasDiffs) {
    $('#only-diff').checked = true;
    state.onlyDiffTouched = true;
  }
}

function renderResult() {
  const banner = $('#banner');
  const result = state.result;
  const profile = state.profile || {};
  banner.className = 'banner';
  banner.replaceChildren();
  if (!profile.source) {
    banner.classList.add('empty');
    const actions = state.meta && state.meta.demo_available
      ? el('div', { class: 'banner-actions' }, el('button', { type: 'button', class: 'primary', id: 'banner-demo', onclick: runDemo }, 'Try sample profile'))
      : null;
    banner.append(el('div', { class: 'banner-title' }, 'No profile yet'),
      el('div', { class: 'banner-text' }, 'Choose a card interface and select Read card and compare, open a dump, or try the bundled sample (no hardware).'),
      actions);
  } else if (!result) {
    banner.classList.add('inventory');
    const editedNote = profile.edited
      ? ` Offline edits pending (${(profile.edited_keys || []).length}).`
      : '';
    banner.append(el('div', { class: 'banner-title' }, 'Inventory only'),
      el('div', { class: 'banner-text' }, `${profile.source} — no comparison was run.${editedNote}`));
  } else {
    maybeAutoOnlyDiff(result);
    banner.classList.add(VERDICT_CLASS[result.verdict]);
    const diffCount = Object.entries(result.counts || {}).reduce((sum, [mark, count]) => sum + (DIFF_MARKS.has(mark) ? count : 0), 0);
    const summaryLine = result.summary_text
      || ((result.summary || []).map((item) => `${item.label} ${item.count}`).join(', '));
    banner.append(el('div', { class: 'banner-title' }, `${result.verdict_label || result.verdict} · ${result.verdict}`),
      el('div', { class: 'banner-text' }, result.verdict_text),
      el('div', { class: 'small' }, `Profile: ${result.profile} · Baseline: ${result.baseline}` + (diffCount ? ` · ${diffCount} difference mark(s)` : '')),
      summaryLine ? el('div', { class: 'summary-line' }, summaryLine) : null,
      el('ul', {}, result.reasons.map((reason) => el('li', {}, reason))));
    if (result.notes.length) banner.append(el('ul', { class: 'small' }, result.notes.map((note) => el('li', {}, note))));
  }
  const chips = $('#chips');
  chips.replaceChildren();
  if (result) {
    chips.append(el('button', { type: 'button', class: 'chip' + (state.markFilter ? '' : ' active'), onclick: () => { state.markFilter = null; renderResult(); } }, `All ${result.rows.length}`));
    const summary = (result.summary && result.summary.length)
      ? result.summary
      : Object.entries(result.counts || {}).filter(([, count]) => count).map(([mark, count]) => ({
        mark, count, label: (result.summary_labels && result.summary_labels[mark]) || mark, meaning: result.marks[mark],
      }));
    for (const item of summary) {
      chips.append(el('button', { type: 'button', class: 'chip' + (state.markFilter === item.mark ? ' active' : ''),
        title: item.meaning || (result.marks && result.marks[item.mark]) || '',
        onclick: () => { state.markFilter = state.markFilter === item.mark ? null : item.mark; renderResult(); } },
        `${item.mark} ${item.label} ${item.count}`));
    }
  }
  renderCompare();
  renderApps();
}

function renderCompare() {
  const body = $('#compare-table tbody');
  body.replaceChildren();
  const result = state.result;
  $('#compare-empty').hidden = !!(result && result.rows.length);
  if (!result) { $('#fit').hidden = true; return; }
  const text = $('#compare-filter').value.toLowerCase();
  const onlyDiff = $('#only-diff').checked;
  const rows = result.rows.filter((row) => {
    if (state.markFilter && row.mark !== state.markFilter) return false;
    if (onlyDiff && !['≠', '−', '+'].includes(row.mark) && row.status !== 'secret mismatch') return false;
    if (!text) return true;
    return [row.key, row.name, row.details.join(' '), row.status].join(' ').toLowerCase().includes(text);
  });
  for (const row of rows) {
    body.append(el('tr', { class: MARK_CLASS[row.mark] || '', onclick: () => openDiff(row) },
      el('td', { class: 'mark', title: result.marks[row.mark] }, row.mark),
      el('td', { class: 'path' }, row.key, row.critical ? [' ', el('span', { class: 'badge critical' }, 'critical')] : null),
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
      el('thead', {}, el('tr', {}, ['Baseline', 'Differences', 'Same', 'Verdict', 'Fit'].map((h) => el('th', {}, h)))),
      el('tbody', {}, result.variant_fit.map((item) => el('tr', {}, el('td', {}, item.baseline), el('td', {}, item.differences),
        el('td', {}, item.same), el('td', {}, item.verdict),
        el('td', {}, item.fit_label || (item.best ? 'Best fit' : 'Not fit')))))));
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
    body.append(el('tr', { class: classes.join(' '), onclick: () => openFile(row.Path) },
      el('td', { class: 'path' }, row.Path), el('td', {}, row.Name), el('td', {}, row.Structure), el('td', {}, row.Size),
      el('td', { class: `status-${row.Status}` }, row.Status), el('td', { class: 'mono' }, row.SW),
      el('td', { class: 'mono' + (row.Content === '[REDACTED]' ? ' redacted' : '') }, row.Content)));
  }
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

function drawerActions(path, hex) {
  const actions = el('div', { class: 'drawer-actions' },
    el('button', { type: 'button', class: 'ghost', onclick: () => copyText(path) }, 'Copy path'));
  if (hex && hex !== '[REDACTED]') {
    actions.append(el('button', { type: 'button', class: 'ghost', onclick: () => copyText(hex) }, 'Copy hex'));
  }
  return actions;
}

function openDiff(row) {
  $('#drawer-title').textContent = `${row.mark} ${row.name} — ${row.key}`;
  const body = $('#drawer-body');
  const actions = drawerActions(row.key, row.actual_hex || row.expected_hex);
  const fileRow = ((state.profile && state.profile.files) || []).find((item) => item.Path === row.key);
  const canEdit = fileRow && fileRow.Editable && !row.sensitive && ['≠', '·', '='].includes(row.mark);
  if (canEdit || fileRow) {
    actions.append(el('button', {
      type: 'button',
      class: 'ghost',
      onclick: () => openFile(row.key),
    }, canEdit ? 'Edit this file' : 'Show file content'));
  }
  body.replaceChildren(
    actions,
    kv([['Status', row.status], ['Expected', row.expected], ['Actual', row.actual], ['Application', row.application],
      ['Critical TS.48 file', row.critical ? 'yes' : ''], ['Details', row.details.join('; ')]]));
  if (row.sensitive) body.append(el('p', { class: 'redacted' }, 'Secret file: content is never shown. Only match / mismatch / not provided is reported.'));
  if (row.expected_hex || row.actual_hex) {
    const recordSize = row.diff_records.length ? row.record_size : 0;
    body.append(el('h3', {}, 'Expected'), hexView(row.expected_hex, row.diff_bytes, recordSize),
      el('h3', {}, 'Actual'), hexView(row.actual_hex, row.diff_bytes, recordSize));
  }
  if (canEdit) {
    body.append(el('p', { class: 'hint' },
      'Edit offline like the comparison review: open the file, apply hex/records, then Compare again. Nothing is written to the card.'));
  }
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
    const hex = record.content_hex && record.content_hex !== '[REDACTED]'
      ? record.content_hex
      : (Array.isArray(record.records_hex) ? record.records_hex.join('') : '');
    body.replaceChildren(
      drawerActions(key, hex),
      kv([['File ID', record.file_id], ['Application', record.application], ['Structure', record.structure],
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
      body.append(area, statusEl, el('p', { class: 'small' }, 'Export → JSON / Save scan to keep changes. Edits stay in memory until then. Use Compare again after editing.'), apply);
      scheduleValidate();
    }
    $('#drawer').hidden = false;
  } catch (error) {
    showError(error.message);
  }
}

init().catch((error) => showError(`Could not start: ${error.message}`));
