const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];
const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
const enc = encodeURIComponent;
const J = {'Content-Type': 'application/json'};
const KINDS = ['blob', 'pipeline', 'notebook', 'table', 'cosmos', 'mongo', 'lakehouse', 'eventhub'];

const ICONS = {
  dashboard: '<rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/><rect x="3" y="14" width="7" height="7" rx="1"/><rect x="14" y="14" width="7" height="7" rx="1"/>',
  rg: '<path d="M3 6h6l2 2h10v11H3z"/><path d="M3 10h18"/>',
  blob: '<ellipse cx="12" cy="6" rx="8" ry="3"/><path d="M4 6v12c0 1.7 3.6 3 8 3s8-1.3 8-3V6"/><path d="M4 12c0 1.7 3.6 3 8 3s8-1.3 8-3"/>',
  pipeline: '<rect x="2" y="8" width="6" height="6" rx="1"/><rect x="16" y="3" width="6" height="6" rx="1"/><rect x="16" y="13" width="6" height="6" rx="1"/><path d="M8 11h4V6h4M12 11v6h4"/>',
  notebook: '<rect x="4" y="3" width="16" height="18" rx="2"/><path d="M8 8h8M8 12h8M8 16h5"/>',
  table: '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M3 9h18M3 14h18M9 4v16"/>',
  cosmos: '<circle cx="12" cy="12" r="9"/><ellipse cx="12" cy="12" rx="4" ry="9"/><path d="M3.5 9h17M3.5 15h17"/>',
  mongo: '<path d="M12 2c3 4 6 6.5 6 11a6 6 0 0 1-12 0c0-4.5 3-7 6-11z"/><path d="M12 7v12"/>',
  lakehouse: '<path d="M3 7 12 3l9 4-9 4-9-4z"/><path d="M3 7v10l9 4 9-4V7"/><path d="M12 11v10"/>',
  eventhubs: '<path d="M13 2 4 14h7l-1 8 10-12h-7z"/>',
  monitor: '<path d="M4 19V9M10 19V5M16 19v-7M22 19H2"/>'
};
const icon = k => `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">${ICONS[k] || ''}</svg>`;

let toastTimer;
function toast(msg, kind = 'ok') {
  const t = $('#toast');
  t.textContent = msg;
  t.className = 'toast' + (kind === 'err' ? ' err' : '');
  t.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { t.hidden = true; }, 3200);
}

async function api(u, o) {
  const r = await fetch('/api' + u, o);
  let j = {};
  try { j = await r.json(); } catch (_) { /* empty body */ }
  if (!r.ok) throw new Error(j.detail || ('HTTP ' + r.status));
  return j;
}

const tbl = r => r.cols.length
  ? '<div class="table-wrap"><table><thead><tr>' + r.cols.map(c => `<th>${esc(c)}</th>`).join('') +
    '</tr></thead><tbody>' + r.rows.map(row => '<tr>' + row.map(v => `<td>${esc(v)}</td>`).join('') + '</tr>').join('') +
    '</tbody></table></div>'
  : '<div class="empty">Query completed — no result columns.</div>';

let groups = [], catalogItems = [], selectedRg = null, editingRg = null, currentView = 'dashboard';
let cosmosDbs = [], mongoDbs = [], selectedCosmos = null, selectedMongo = null;
let ehNamespaces = [], selectedEh = null;
let lakehouses = [], selectedLakehouse = null, lhTab = 'files', lhPath = '', selectedLhFile = null, selectedLhTable = null;

function fillGroupSelects(list = groups) {
  ['#bRg', '#pRg', '#nRg', '#cosmosRg', '#mongoRg', '#ehRg', '#lhRg'].forEach(id => {
    const el = $(id);
    if (!el) return;
    el.innerHTML = '<option value="">— none —</option>' +
      list.map(g => `<option value="${esc(g.name)}">${esc(g.name)}</option>`).join('');
  });
}

function runRow(r, detailed = false) {
  const dur = (r.ended - r.started).toFixed(2) + 's';
  return `<div class="run"><div class="run-head"><b>#${r.id} ${esc(r.pipeline)}</b>
    <span class="status ${esc(r.status)}">${esc(r.status)}</span>
    <span class="muted">${esc(r.trigger)}</span><span class="dur">${dur}</span></div>
    ${detailed ? `<pre>${esc(r.log)}</pre>` : ''}</div>`;
}

/* ---------- navigation ---------- */
const loaders = {
  dashboard: loadDash, rg: loadRg, storage: loadStorage,
  factory: loadFactory, databricks: loadNotebooks, sql: loadSql,
  cosmos: loadCosmos, mongo: loadMongo, eventhubs: loadEventHubs, lakehouse: loadLakehouse, monitor: loadMonitor
};
function go(view, updateHash = true) {
  if (!loaders[view]) view = 'dashboard';
  $$('.view').forEach(v => { v.hidden = v.id !== 'view-' + view; });
  $$('.nav').forEach(b => b.classList.toggle('active', b.dataset.view === view));
  const nav = $(`.nav[data-view="${view}"]`);
  $('#crumbView').textContent = nav ? nav.textContent.trim() : view;
  currentView = view;
  if (updateHash && location.hash !== '#' + view) history.replaceState(null, '', '#' + view);
  loaders[view]().catch(e => toast(e.message, 'err'));
  window.scrollTo({ top: 0, behavior: 'instant' });
}

/* ---------- global search ---------- */
const searchTimers = {};
function bindSearch(inputId, boxId) {
  const input = $(inputId), box = $(boxId);
  input.addEventListener('input', () => {
    clearTimeout(searchTimers[inputId]);
    searchTimers[inputId] = setTimeout(() => doSearch(input.value, box), 180);
  });
  input.addEventListener('keydown', e => { if (e.key === 'Escape') box.hidden = true; });
  document.addEventListener('click', e => {
    if (!input.contains(e.target) && !box.contains(e.target)) box.hidden = true;
  });
}
async function doSearch(q, box) {
  if (!q.trim()) { box.hidden = true; return; }
  try {
    const r = await api('/search?q=' + enc(q.trim()));
    if (!r.total) {
      box.innerHTML = '<div class="search-empty">No matches for “' + esc(q.trim()) + '”</div>';
    } else {
      box.innerHTML = r.results.map(x => `<button class="search-item" data-view="${esc(x.view)}" data-ref="${esc(x.ref)}">
        <span class="kind">${esc(x.kind)}</span><b>${esc(x.name)}</b><small>${esc(x.detail)}</small></button>`).join('') +
        `<div class="search-foot">${r.total} result${r.total === 1 ? '' : 's'}</div>`;
      $$('.search-item', box).forEach(b => b.onclick = () => {
        box.hidden = true;
        go(b.dataset.view);
        if (['rg', 'cosmos', 'mongo', 'eventhubs', 'lakehouse'].includes(b.dataset.view)) {
          setTimeout(() => focusRef(b.dataset.view, b.dataset.ref), 60);
        }
      });
    }
    box.hidden = false;
  } catch (e) { toast(e.message, 'err'); }
}

/* ---------- dashboard ---------- */
async function loadDash() {
  const o = await api('/overview');
  $('#stats').innerHTML = [
    ['Resource groups', o.totals.groups], ['Resources', o.totals.resources],
    ['Assigned', o.totals.assigned], ['Unassigned', o.totals.unassigned],
    ['Pipeline runs', o.totals.runs], ['Success rate', o.totals.success_rate + '%']
  ].map(([label, value]) => `<div class="stat"><span class="stat-label">${label}</span><b>${value}</b></div>`).join('');

  $('#serviceCards').innerHTML = o.services.map(s => `<button class="svc-card" data-go="${s.view}">
    <span class="svc-ico ${s.key}">${icon(s.key)}</span><b>${esc(s.name)}</b>
    <p>${esc(s.description)}</p><span class="svc-count">${s.count} ${s.key === 'rg' ? 'groups' : s.key === 'monitor' ? 'runs' : 'items'}</span>
    </button>`).join('');
  $$('.svc-card').forEach(b => b.onclick = () => go(b.dataset.go));

  $('#dashRuns').innerHTML = o.recent_runs.length
    ? o.recent_runs.map(r => runRow(r)).join('')
    : '<div class="empty">No runs yet. Open Data Factory and run the sample pipeline.</div>';
  $('#dashGroups').innerHTML = o.groups.length
    ? o.groups.map(g => `<div class="item-row"><div><b>${esc(g.name)}</b>
        <small>${esc(g.location)} · ${g.count} resources</small></div>
        <button class="ghost" data-openg="${esc(g.name)}">Open</button></div>`).join('')
    : '<div class="empty">No resource groups yet. Create one from the Resource Groups page.</div>';
  $$('#dashGroups [data-openg]').forEach(b => b.onclick = () => { go('rg'); setTimeout(() => selectRg(b.dataset.openg), 60); });
  groups = o.groups;
  fillGroupSelects();
}

/* ---------- resource groups ---------- */
async function loadRg() {
  const [g, c] = await Promise.all([api('/rg'), api('/catalog')]);
  groups = g;
  catalogItems = c;
  $('#rgCount').textContent = g.length + (g.length === 1 ? ' group' : ' groups');
  $('#rgList').innerHTML = g.length ? g.map(x => `<button class="rg-item ${x.name === selectedRg ? 'sel' : ''}" data-rg="${esc(x.name)}">
      <span class="rg-dot"></span><span class="rg-main"><b>${esc(x.name)}</b>
      <small>${esc(x.location)} · ${x.count} resources</small></span><span class="rg-chev">›</span></button>`).join('')
    : '<div class="empty">No groups yet. Create one to get started.</div>';
  $$('#rgList .rg-item').forEach(b => b.onclick = () => selectRg(b.dataset.rg));
  fillGroupSelects();
  if (selectedRg && g.some(x => x.name === selectedRg)) await renderRgDetail(selectedRg);
  else $('#rgDetail').innerHTML = '<div class="empty">Select a resource group to see its resources.</div>';
}

async function selectRg(name) {
  selectedRg = name;
  await loadRg();
}

async function renderRgDetail(name) {
  const g = await api('/rg/' + enc(name));
  const tags = Object.entries(g.tags).map(([k, v]) => `<span class="tag">${esc(k)}=${esc(v)}</span>`).join('') || '<span class="muted">no tags</span>';
  const chips = Object.entries(g.by_kind).filter(([, v]) => v).map(([k, v]) => `<span class="chip">${esc(k)} · ${v}</span>`).join('');
  const kinds = KINDS.map(k => `<option value="${k}" ${k === 'blob' ? 'selected' : ''}>${k}</option>`).join('');
  const rows = g.resources.map(r => {
    const targets = groups.filter(x => x.name !== name).map(x => `<option value="${esc(x.name)}">${esc(x.name)}</option>`).join('');
    return `<tr><td><span class="kind-pill ${esc(r.kind)}">${esc(r.kind)}</span></td>
      <td><a href="#" data-open="${esc(r.view)}">${esc(r.name)}</a></td>
      <td><select data-move data-k="${esc(r.kind)}" data-n="${esc(r.name)}"><option value="">move to…</option>${targets}</select></td>
      <td><button class="icon-btn danger" data-remove data-k="${esc(r.kind)}" data-n="${esc(r.name)}" title="Remove from group">×</button></td></tr>`;
  }).join('');

  $('#rgDetail').innerHTML = `<div class="detail-head"><div>
      <span class="eyebrow">${esc(g.location)}${g.locked ? ' · LOCKED' : ''}</span><h2>${esc(g.name)}</h2>
      <p>${esc(g.description || 'No description')}</p><div class="tags">${tags}${chips}</div></div>
      <div class="detail-actions"><button class="ghost" onclick="exportTpl()">Export JSON</button>
      <button class="ghost" onclick="toggleLock()">${g.locked ? 'Unlock' : 'Lock'}</button>
      <button class="ghost" onclick="editRg()">Edit</button>
      <button class="danger-btn" onclick="deleteRg()">Delete</button></div></div>
    <div class="divider"></div><h3>Resources (${g.count})</h3>
    <div class="table-wrap"><table><thead><tr><th>Type<th>Name<th>Move<th></tr></thead><tbody>
      ${rows || '<tr><td colspan="4" class="muted">No resources assigned yet.</td></tr>'}</tbody></table></div>
    <div class="divider"></div><h3>Assign a resource</h3>
    <div class="form-grid cols-assign">
      <label>Kind<select id="addKind" onchange="fillNames()">${kinds}</select></label>
      <label>Name<input id="addName" list="nameOptions" placeholder="Choose or type a resource name"><datalist id="nameOptions"></datalist></label>
      <label>&nbsp;<button class="primary" onclick="addRes()">Assign</button></label>
    </div>
    <div class="form-actions" style="margin-top:12px"><button class="ghost" onclick="discoverRes()">Auto-assign all unassigned resources</button></div>`;

  $$('#rgDetail [data-remove]').forEach(b => b.onclick = () => removeRes(b.dataset.k, b.dataset.n));
  $$('#rgDetail [data-move]').forEach(s => s.onchange = () => { if (s.value) moveRes(s.dataset.k, s.dataset.n, s.value); });
  $$('#rgDetail [data-open]').forEach(a => a.onclick = e => { e.preventDefault(); go(a.dataset.open); });
  fillNames();
}

function fillNames() {
  const el = $('#addKind'), list = $('#nameOptions');
  if (!el || !list) return;
  list.innerHTML = catalogItems.filter(x => x.kind === el.value && !x.rg)
    .map(x => `<option value="${esc(x.name)}"></option>`).join('');
}

function toggleRgForm(show) {
  $('#rgName').disabled = false;
  $('#rgForm').hidden = !show;
  if (!show) { editingRg = null; return; }
  editingRg = null;
  $('#rgFormTitle').textContent = 'Create resource group';
  $('#rgSaveBtn').textContent = 'Create group';
  $('#rgName').value = ''; $('#rgLoc').value = 'local';
  $('#rgDesc').value = ''; $('#rgTags').value = '';
  $('#rgName').focus();
}

function editRg() {
  const g = groups.find(x => x.name === selectedRg);
  if (!g) return;
  editingRg = selectedRg;
  $('#rgFormTitle').textContent = 'Edit ' + g.name;
  $('#rgSaveBtn').textContent = 'Save changes';
  $('#rgName').value = g.name; $('#rgName').disabled = true;
  $('#rgLoc').value = g.location; $('#rgDesc').value = g.description;
  $('#rgTags').value = Object.entries(g.tags).map(([k, v]) => `${k}=${v}`).join(', ');
  $('#rgForm').hidden = false;
  $('#rgForm').scrollIntoView({ behavior: 'smooth', block: 'center' });
}

function parseTags(value) {
  const out = {};
  String(value || '').split(',').forEach(pair => {
    const i = pair.indexOf('=');
    if (i > 0) out[pair.slice(0, i).trim()] = pair.slice(i + 1).trim();
  });
  return out;
}

async function saveRg() {
  const body = { name: $('#rgName').value.trim(), location: $('#rgLoc').value.trim() || 'local',
    description: $('#rgDesc').value.trim(), tags: parseTags($('#rgTags').value) };
  const url = editingRg ? '/rg/' + enc(editingRg) : '/rg';
  const method = editingRg ? 'PUT' : 'POST';
  try {
    await api(url, { method, headers: J, body: JSON.stringify(body) });
    toast(editingRg ? 'Group updated' : 'Group created');
    selectedRg = body.name;
    $('#rgName').disabled = false;
    toggleRgForm(false);
    await loadRg();
  } catch (e) { toast(e.message, 'err'); }
}

async function toggleLock() {
  try {
    const g = groups.find(x => x.name === selectedRg);
    await api('/rg/' + enc(selectedRg) + '/lock', { method: 'POST', headers: J,
      body: JSON.stringify({ locked: !g.locked }) });
    toast(g.locked ? 'Group unlocked' : 'Group locked');
    await loadRg();
  } catch (e) { toast(e.message, 'err'); }
}

async function exportTpl() {
  try {
    const t = await api('/rg/' + enc(selectedRg) + '/template');
    const url = URL.createObjectURL(new Blob([JSON.stringify(t, null, 2)], { type: 'application/json' }));
    const a = document.createElement('a');
    a.href = url; a.download = selectedRg + '.template.json'; a.click();
    URL.revokeObjectURL(url);
    toast('Template exported');
  } catch (e) { toast(e.message, 'err'); }
}

async function deleteRg() {
  const name = selectedRg;
  if (!name) return;
  const cascade = confirm(`Delete resource group "${name}"?\n\nOK   = delete the group AND the resources inside it.\nCancel = keep the resources, remove only the group.`);
  try {
    await api('/rg/' + enc(name) + (cascade ? '?cascade=true' : ''), { method: 'DELETE' });
    selectedRg = null;
    toast('Resource group deleted');
    await loadRg();
  } catch (e) { toast(e.message, 'err'); }
}

async function addRes() {
  const kind = $('#addKind').value, name = $('#addName').value.trim();
  if (!name) return toast('Choose or type a resource name', 'err');
  try {
    await api('/rg/' + enc(selectedRg) + '/resources', { method: 'POST', headers: J, body: JSON.stringify({ kind, name }) });
    toast('Resource assigned');
    await loadRg();
  } catch (e) { toast(e.message, 'err'); }
}

async function removeRes(kind, name) {
  try {
    await api('/rg/' + enc(selectedRg) + '/resources/' + enc(kind) + '/' + enc(name), { method: 'DELETE' });
    toast('Resource unassigned');
    await loadRg();
  } catch (e) { toast(e.message, 'err'); }
}

async function moveRes(kind, name, target) {
  try {
    await api('/rg/' + enc(target) + '/resources', { method: 'POST', headers: J, body: JSON.stringify({ kind, name }) });
    toast('Moved to ' + target);
    await loadRg();
  } catch (e) { toast(e.message, 'err'); }
}

async function discoverRes() {
  try {
    const r = await api('/rg/' + enc(selectedRg) + '/discover', { method: 'POST', headers: J, body: '{}' });
    toast(r.added.length ? `Assigned ${r.added.length} resources` : 'Nothing new to assign');
    await loadRg();
  } catch (e) { toast(e.message, 'err'); }
}

/* ---------- blob storage ---------- */
async function loadStorage() {
  const [files, g, c] = await Promise.all([api('/blob'), api('/rg'), api('/catalog')]);
  groups = g; catalogItems = c;
  fillGroupSelects();
  $('#blobCount').textContent = files.length + (files.length === 1 ? ' file' : ' files');
  $('#files').innerHTML = files.length
    ? '<div class="table-wrap"><table><thead><tr><th>Path<th>Size<th>Resource group<th></tr></thead><tbody>' +
      files.map(f => {
        const grp = c.find(x => x.kind === 'blob' && x.name === f.path)?.rg;
        return `<tr><td><a href="/api/blob/download?path=${enc(f.path)}">${esc(f.path)}</a></td>
          <td>${f.size} B</td><td>${grp ? esc(grp) : '<span class="muted">unassigned</span>'}</td>
          <td><button class="icon-btn danger" data-del="${esc(f.path)}" title="Delete blob">×</button></td></tr>`;
      }).join('') + '</tbody></table></div>'
    : '<div class="empty">No blobs yet. Upload a file above.</div>';
  $$('#files [data-del]').forEach(b => b.onclick = () => del(b.dataset.del));
}

async function up() {
  const f = $('#file').files[0];
  if (!f) return toast('Choose a file first', 'err');
  const path = $('#bpath').value.trim() || ('raw/' + f.name);
  const rg = $('#bRg').value;
  const fd = new FormData(); fd.append('file', f);
  try {
    await api('/blob?path=' + enc(path) + (rg ? '&rg=' + enc(rg) : ''), { method: 'POST', body: fd });
    toast('File uploaded');
    $('#bpath').value = ''; $('#file').value = '';
    await loadStorage();
  } catch (e) { toast(e.message, 'err'); }
}

async function del(path) {
  if (!confirm('Delete blob "' + path + '"?')) return;
  try { await api('/blob?path=' + enc(path), { method: 'DELETE' }); toast('Blob deleted'); await loadStorage(); }
  catch (e) { toast(e.message, 'err'); }
}

/* ---------- data factory ---------- */
async function loadFactory() {
  const [p, g, c] = await Promise.all([api('/pipelines'), api('/rg'), api('/catalog')]);
  groups = g; catalogItems = c; fillGroupSelects();
  $('#pl').innerHTML = p.length ? p.map(x => {
    const grp = c.find(z => z.kind === 'pipeline' && z.name === x.name)?.rg;
    return `<div class="item-row"><div><b>${esc(x.name)}</b>
      <small>${x.spec.activities.length} activities · ${grp ? esc(grp) : 'unassigned'}</small></div>
      <div class="row-actions"><button class="ghost" data-runpl="${esc(x.name)}">Run</button>
      <button class="ghost" data-editpl="${esc(x.name)}">Edit</button>
      <button class="icon-btn danger" data-delpl="${esc(x.name)}" title="Delete pipeline">×</button></div></div>`;
  }).join('') : '<div class="empty">No pipelines yet.</div>';
  $$('#pl [data-runpl]').forEach(b => b.onclick = () => runPl(b.dataset.runpl));
  $$('#pl [data-editpl]').forEach(b => b.onclick = () => editPl(b.dataset.editpl));
  $$('#pl [data-delpl]').forEach(b => b.onclick = () => delPl(b.dataset.delpl));
}

async function runPl(name) {
  try {
    const r = await api('/pipelines/' + enc(name) + '/run', { method: 'POST' });
    $('#plout').textContent = r.status + '\n' + r.log.join('\n');
    toast(name + ': ' + r.status, r.status === 'Failed' ? 'err' : 'ok');
    await loadFactory();
  } catch (e) { $('#plout').textContent = e.message; toast(e.message, 'err'); }
}
function editPl(name) {
  api('/pipelines').then(p => {
    const found = p.find(x => x.name === name);
    $('#pname').value = name;
    $('#pspec').value = JSON.stringify(found.spec, null, 1);
    const grp = catalogItems.find(x => x.kind === 'pipeline' && x.name === name)?.rg || '';
    $('#pRg').value = grp;
  }).catch(e => toast(e.message, 'err'));
}
async function savePl() {
  const name = $('#pname').value.trim();
  if (!name) return toast('Enter a pipeline name', 'err');
  const rg = $('#pRg').value;
  try {
    await api('/pipelines/' + enc(name) + (rg ? '?rg=' + enc(rg) : ''),
      { method: 'PUT', headers: J, body: $('#pspec').value });
    toast('Pipeline saved');
    await loadFactory();
  } catch (e) { toast(e.message, 'err'); }
}
async function delPl(name) {
  if (!confirm('Delete pipeline "' + name + '"?')) return;
  try { await api('/pipelines/' + enc(name), { method: 'DELETE' }); toast('Pipeline deleted'); await loadFactory(); }
  catch (e) { toast(e.message, 'err'); }
}

/* ---------- databricks ---------- */
async function loadNotebooks() {
  const [p, g, c] = await Promise.all([api('/notebooks'), api('/rg'), api('/catalog')]);
  groups = g; catalogItems = c; fillGroupSelects();
  $('#nb').innerHTML = p.length ? p.map(x => {
    const grp = c.find(z => z.kind === 'notebook' && z.name === x.name)?.rg;
    return `<div class="item-row"><div><b>${esc(x.name)}</b>
      <small>${x.spec.cells.length} cells · ${grp ? esc(grp) : 'unassigned'}</small></div>
      <div class="row-actions"><button class="ghost" data-runnb="${esc(x.name)}">Run</button>
      <button class="ghost" data-editnb="${esc(x.name)}">Edit</button>
      <button class="icon-btn danger" data-delnb="${esc(x.name)}" title="Delete notebook">×</button></div></div>`;
  }).join('') : '<div class="empty">No notebooks yet.</div>';
  $$('#nb [data-runnb]').forEach(b => b.onclick = () => runNb(b.dataset.runnb));
  $$('#nb [data-editnb]').forEach(b => b.onclick = () => editNb(b.dataset.editnb));
  $$('#nb [data-delnb]').forEach(b => b.onclick = () => delNb(b.dataset.delnb));
}

async function runNb(name) {
  try {
    const r = await api('/notebooks/' + enc(name) + '/run', { method: 'POST' });
    $('#nout').textContent = r.output;
  } catch (e) { $('#nout').textContent = e.message; toast(e.message, 'err'); }
}
function editNb(name) {
  api('/notebooks').then(p => {
    const found = p.find(x => x.name === name);
    $('#nname').value = name;
    $('#nspec').value = JSON.stringify(found.spec, null, 1);
    $('#nRg').value = catalogItems.find(x => x.kind === 'notebook' && x.name === name)?.rg || '';
  }).catch(e => toast(e.message, 'err'));
}
async function saveNb() {
  const name = $('#nname').value.trim();
  if (!name) return toast('Enter a notebook name', 'err');
  const rg = $('#nRg').value;
  try {
    await api('/notebooks/' + enc(name) + (rg ? '?rg=' + enc(rg) : ''),
      { method: 'PUT', headers: J, body: $('#nspec').value });
    toast('Notebook saved');
    await loadNotebooks();
  } catch (e) { toast(e.message, 'err'); }
}
async function delNb(name) {
  if (!confirm('Delete notebook "' + name + '"?')) return;
  try { await api('/notebooks/' + enc(name), { method: 'DELETE' }); toast('Notebook deleted'); await loadNotebooks(); }
  catch (e) { toast(e.message, 'err'); }
}

/* ---------- sql lake ---------- */
async function loadSql() {
  const t = await api('/tables');
  $('#tbls').textContent = t.rows.length + (t.rows.length === 1 ? ' table' : ' tables');
  $('#tableList').innerHTML = t.rows.length ? t.rows.map(r => `<div class="item-row">
      <b>${esc(r[0])}</b><button class="icon-btn danger" data-delt="${esc(r[0])}" title="Drop table">×</button></div>`).join('')
    : '<div class="empty">No tables yet. Run the sample pipeline to create some.</div>';
  $$('#tableList [data-delt]').forEach(b => b.onclick = () => dropT(b.dataset.delt));
}

async function runq() {
  try {
    const r = await api('/sql', { method: 'POST', headers: J, body: JSON.stringify({ query: $('#q').value }) });
    $('#qres').innerHTML = tbl(r);
    await loadSql();
  } catch (e) { $('#qres').innerHTML = '<div class="empty">' + esc(e.message) + '</div>'; }
}
async function dropT(name) {
  if (!confirm('Drop table "' + name + '"?')) return;
  try { await api('/tables/' + enc(name), { method: 'DELETE' }); toast('Table dropped'); await loadSql(); }
  catch (e) { toast(e.message, 'err'); }
}

/* ---------- azure cosmos db for nosql ---------- */
function toggleDbForm(kind, show) {
  const form = $('#' + kind + 'DbForm');
  form.hidden = show === false ? true : !form.hidden;
  if (!form.hidden) $('#' + kind + 'DbName').focus();
}

async function createDb(kind) {
  const name = $('#' + kind + 'DbName').value.trim();
  if (!name) return toast('Enter a database name', 'err');
  try {
    await api('/' + kind + '/databases', { method: 'POST', headers: J, body: JSON.stringify({ name }) });
    $('#' + kind + 'DbName').value = '';
    $('#' + kind + 'DbForm').hidden = true;
    toast('Database created');
    await (kind === 'cosmos' ? loadCosmos() : loadMongo());
  } catch (e) { toast(e.message, 'err'); }
}

async function dropDb(kind, name) {
  if (!confirm('Delete ' + kind + ' database "' + name + '" and everything in it?')) return;
  try {
    await api('/' + kind + '/databases/' + enc(name), { method: 'DELETE' });
    if (kind === 'cosmos' && selectedCosmos && selectedCosmos.startsWith(name + '/')) selectedCosmos = null;
    if (kind === 'mongo' && selectedMongo && selectedMongo.startsWith(name + '/')) selectedMongo = null;
    toast('Database deleted');
    await (kind === 'cosmos' ? loadCosmos() : loadMongo());
  } catch (e) { toast(e.message, 'err'); }
}

async function loadCosmos() {
  const [dbs, g, c] = await Promise.all([api('/cosmos/databases'), api('/rg'), api('/catalog')]);
  cosmosDbs = dbs; groups = g; catalogItems = c; fillGroupSelects();
  const trees = await Promise.all(dbs.map(async db =>
    ({ db, containers: await api('/cosmos/' + enc(db.name) + '/containers') })));
  const total = trees.reduce((sum, t) => sum + t.containers.length, 0);
  $('#cosmosTreeCount').textContent = dbs.length + ' databases · ' + total + ' containers';
  $('#cosmosDbSelect').innerHTML = dbs.map(d => `<option value="${esc(d.name)}">${esc(d.name)}</option>`).join('') || '<option value="">— none —</option>';

  $('#cosmosTree').innerHTML = trees.length ? trees.map(({ db, containers }) => `<div class="tree-db">
      <div class="tree-head">${esc(db.name)}<span class="count">${containers.length} containers</span>
        <button class="icon-btn danger" data-dropdb="${esc(db.name)}" title="Delete database">×</button></div>
      ${containers.map(co => `<button class="tree-child ${selectedCosmos === db.name + '/' + co.name ? 'sel' : ''}" data-cosmos="${esc(db.name + '/' + co.name)}">
        ${esc(co.name)}<small>${co.items} items · ${esc(co.partitionKey)}</small></button>`).join('') || '<div class="tree-child muted">No containers</div>'}
    </div>`).join('') : '<div class="empty">No Cosmos databases yet — create one above.</div>';
  $$('#cosmosTree [data-dropdb]').forEach(b => b.onclick = () => dropDb('cosmos', b.dataset.dropdb));
  $$('#cosmosTree [data-cosmos]').forEach(b => b.onclick = () => selectCosmos(b.dataset.cosmos));

  if (selectedCosmos) await renderCosmosItems(selectedCosmos);
  else {
    $('#cosmosItemTitle').textContent = 'Items';
    $('#cosmosItemCount').textContent = '';
    $('#cosmosItems').innerHTML = '<div class="empty">Select a container to browse its items.</div>';
  }
}

async function selectCosmos(ref) {
  selectedCosmos = ref;
  await loadCosmos();
}

async function renderCosmosItems(ref) {
  const [db, container] = ref.split('/');
  const items = await api('/cosmos/' + enc(db) + '/' + enc(container) + '/items');
  $('#cosmosItemTitle').textContent = ref;
  $('#cosmosItemCount').textContent = items.length + ' items';
  $('#cosmosItems').innerHTML = items.length ? items.map(item => `<div class="doc-row">
      <div class="doc-row-head"><b>${esc(item.id)}</b>
        <button class="icon-btn danger" data-delitem="${esc(item.id)}" title="Delete item">×</button></div>
      <code>${esc(JSON.stringify(item))}</code></div>`).join('')
    : '<div class="empty">No items yet — add one below.</div>';
  $$('#cosmosItems [data-delitem]').forEach(b => b.onclick = () => delCosmosItem(b.dataset.delitem));
}

async function createCosmosContainer() {
  const db = $('#cosmosDbSelect').value, name = $('#cosmosContainerName').value.trim();
  if (!db || !name) return toast('Select a database and enter a container name', 'err');
  const pk = $('#cosmosPk').value.trim() || '/id', rg = $('#cosmosRg').value;
  try {
    await api('/cosmos/' + enc(db) + '/containers', { method: 'POST', headers: J,
      body: JSON.stringify({ name, partitionKey: pk }) });
    if (rg) await api('/rg/' + enc(rg) + '/resources', { method: 'POST', headers: J,
      body: JSON.stringify({ kind: 'cosmos', name: db + '/' + name }) });
    selectedCosmos = db + '/' + name;
    $('#cosmosContainerName').value = '';
    toast('Container created');
    await loadCosmos();
  } catch (e) { toast(e.message, 'err'); }
}

async function addCosmosItem() {
  if (!selectedCosmos) return toast('Select a container first', 'err');
  let doc;
  try { doc = JSON.parse($('#cosmosNewItem').value); } catch (e) { return toast('Invalid JSON', 'err'); }
  const [db, container] = selectedCosmos.split('/');
  try {
    await api('/cosmos/' + enc(db) + '/' + enc(container) + '/items',
      { method: 'POST', headers: J, body: JSON.stringify(doc) });
    toast('Item upserted');
    await loadCosmos();
  } catch (e) { toast(e.message, 'err'); }
}

async function delCosmosItem(id) {
  const [db, container] = selectedCosmos.split('/');
  try {
    await api('/cosmos/' + enc(db) + '/' + enc(container) + '/items/' + enc(id), { method: 'DELETE' });
    toast('Item deleted');
    await loadCosmos();
  } catch (e) { toast(e.message, 'err'); }
}

async function runCosmosQuery() {
  if (!selectedCosmos) return toast('Select a container first', 'err');
  const [db, container] = selectedCosmos.split('/');
  try {
    const r = await api('/cosmos/' + enc(db) + '/' + enc(container) + '/query',
      { method: 'POST', headers: J, body: JSON.stringify({ query: $('#cosmosQuery').value }) });
    $('#cosmosResult').innerHTML = tbl(r) + '<div class="muted" style="margin-top:8px">Scanned ' + r.scanned +
      ' items · ' + r.ru + ' RU simulated</div>';
  } catch (e) { $('#cosmosResult').innerHTML = '<div class="empty">' + esc(e.message) + '</div>'; }
}

/* ---------- mongodb ---------- */
async function loadMongo() {
  const [dbs, g, c] = await Promise.all([api('/mongo/databases'), api('/rg'), api('/catalog')]);
  mongoDbs = dbs; groups = g; catalogItems = c; fillGroupSelects();
  const trees = await Promise.all(dbs.map(async db =>
    ({ db, collections: await api('/mongo/' + enc(db.name) + '/collections') })));
  const total = trees.reduce((sum, t) => sum + t.collections.length, 0);
  $('#mongoTreeCount').textContent = dbs.length + ' databases · ' + total + ' collections';
  $('#mongoDbSelect').innerHTML = dbs.map(d => `<option value="${esc(d.name)}">${esc(d.name)}</option>`).join('') || '<option value="">— none —</option>';

  $('#mongoTree').innerHTML = trees.length ? trees.map(({ db, collections }) => `<div class="tree-db">
      <div class="tree-head">${esc(db.name)}<span class="count">${collections.length} collections</span>
        <button class="icon-btn danger" data-dropdb="${esc(db.name)}" title="Delete database">×</button></div>
      ${collections.map(co => `<button class="tree-child ${selectedMongo === db.name + '/' + co.name ? 'sel' : ''}" data-mongo="${esc(db.name + '/' + co.name)}">
        ${esc(co.name)}<small>${co.documents} documents</small></button>`).join('') || '<div class="tree-child muted">No collections</div>'}
    </div>`).join('') : '<div class="empty">No MongoDB databases yet — create one above.</div>';
  $$('#mongoTree [data-dropdb]').forEach(b => b.onclick = () => dropDb('mongo', b.dataset.dropdb));
  $$('#mongoTree [data-mongo]').forEach(b => b.onclick = () => selectMongo(b.dataset.mongo));

  if (selectedMongo) await renderMongoDocs(selectedMongo);
  else {
    $('#mongoDocTitle').textContent = 'Documents';
    $('#mongoDocCount').textContent = '';
    $('#mongoDocs').innerHTML = '<div class="empty">Select a collection to browse documents.</div>';
  }
}

async function selectMongo(ref) {
  selectedMongo = ref;
  await loadMongo();
}

async function renderMongoDocs(ref) {
  const [db, collection] = ref.split('/');
  const docs = await api('/mongo/' + enc(db) + '/' + enc(collection) + '/find',
    { method: 'POST', headers: J, body: JSON.stringify({ filter: {}, limit: 20 }) });
  $('#mongoDocTitle').textContent = ref;
  $('#mongoDocCount').textContent = docs.length + ' documents';
  $('#mongoDocs').innerHTML = docs.length ? docs.map(doc => `<div class="doc-row">
      <div class="doc-row-head"><b>${esc(doc._id)}</b></div><code>${esc(JSON.stringify(doc))}</code></div>`).join('')
    : '<div class="empty">No documents yet — use the operation console to insert some.</div>';
}

async function createMongoCollection() {
  const db = $('#mongoDbSelect').value, name = $('#mongoCollName').value.trim();
  if (!db || !name) return toast('Select a database and enter a collection name', 'err');
  const rg = $('#mongoRg').value;
  try {
    await api('/mongo/' + enc(db) + '/collections', { method: 'POST', headers: J, body: JSON.stringify({ name }) });
    if (rg) await api('/rg/' + enc(rg) + '/resources', { method: 'POST', headers: J,
      body: JSON.stringify({ kind: 'mongo', name: db + '/' + name }) });
    selectedMongo = db + '/' + name;
    $('#mongoCollName').value = '';
    toast('Collection created');
    await loadMongo();
  } catch (e) { toast(e.message, 'err'); }
}

async function runMongoOp() {
  if (!selectedMongo) return toast('Select a collection first', 'err');
  let input;
  try { input = JSON.parse($('#mongoQuery').value || '{}'); } catch (e) { return toast('Invalid JSON', 'err'); }
  const op = $('#mongoOp').value;
  const [db, collection] = selectedMongo.split('/');
  const paths = { find: 'find', aggregate: 'aggregate', count: 'count', insert: 'insert', update: 'update', delete: 'delete' };
  let body;
  if (op === 'find') body = { filter: input.filter || {}, projection: input.projection || null, sort: input.sort || null, limit: input.limit || 0, skip: input.skip || 0 };
  else if (op === 'aggregate') body = { pipeline: Array.isArray(input) ? input : (input.pipeline || []) };
  else if (op === 'count') body = { filter: input.filter || input };
  else if (op === 'insert') body = { documents: input.documents || (Array.isArray(input) ? input : [input]) };
  else if (op === 'update') body = { filter: input.filter || {}, update: input.update || {}, multi: !!input.multi };
  else body = { filter: input.filter || input, many: !!input.many };
  try {
    const r = await api('/mongo/' + enc(db) + '/' + enc(collection) + '/' + paths[op],
      { method: 'POST', headers: J, body: JSON.stringify(body) });
    $('#mongoResult').innerHTML = '<pre class="console">' + esc(JSON.stringify(r, null, 2)) + '</pre>';
    toast(op + ' completed');
    await loadMongo();
  } catch (e) { $('#mongoResult').innerHTML = '<div class="empty">' + esc(e.message) + '</div>'; }
}

/* ---------- event hubs ---------- */
function toggleEhNsForm(show) {
  $('#ehNsForm').hidden = !show;
  if (show) { $('#ehNsName').value = ''; $('#ehNsName').focus(); }
}

async function loadEventHubs() {
  const [nss, g, c] = await Promise.all([api('/eventhubs/namespaces'), api('/rg'), api('/catalog')]);
  ehNamespaces = nss; groups = g; catalogItems = c; fillGroupSelects();
  $('#ehNsSelect').innerHTML = nss.map(n => `<option value="${esc(n.name)}">${esc(n.name)}</option>`).join('') || '<option value="">-- no namespaces --</option>';
  if (!selectedEh) {
    for (const ns of nss) {
      const hubs = await api('/eventhubs/' + enc(ns.name) + '/hubs');
      if (hubs.length) { selectedEh = ns.name + '/' + hubs[0].name; break; }
    }
  }
  const hubCount = nss.reduce((a, n) => a + n.eventhubs, 0);
  $('#ehTreeCount').textContent = nss.length + (nss.length === 1 ? ' namespace, ' : ' namespaces, ') + hubCount + (hubCount === 1 ? ' hub' : ' hubs');

  const blocks = [];
  for (const ns of nss) {
    const hubs = await api('/eventhubs/' + enc(ns.name) + '/hubs');
    const hubRows = hubs.map(h => {
      const ref = ns.name + '/' + h.name;
      const grp = c.find(x => x.kind === 'eventhub' && x.name === ref)?.rg;
      return `<div class="item-row ${selectedEh === ref ? 'sel' : ''}" data-eh="${esc(ref)}" style="cursor:pointer">
        <div><b>${esc(h.name)}</b><small>${h.partitionCount} partitions �� ${h.events} events �� ${grp ? esc(grp) : 'unassigned'}</small></div>
        <div class="row-actions"><button class="icon-btn danger" data-deleh="${esc(ns.name)}" data-delehhub="${esc(h.name)}" title="Delete hub">�-</button></div></div>`;
    }).join('');
    blocks.push(`<div style="margin-bottom:10px">
      <div class="item-row"><div><b>${esc(ns.name)}</b><small>${ns.eventhubs} event hubs</small></div>
      <div class="row-actions"><button class="icon-btn danger" data-delehns="${esc(ns.name)}" title="Delete namespace">�-</button></div></div>
      <div style="padding-left:12px">${hubRows || '<div class="empty">No event hubs yet.</div>'}</div></div>`);
  }
  $('#ehTree').innerHTML = blocks.join('') || '<div class="empty">No namespaces yet. Create one to get started.</div>';

  $$('#ehTree [data-eh]').forEach(el => el.onclick = e => {
    if (e.target.closest('[data-deleh]') || e.target.closest('[data-delehns]')) return;
    selectedEh = el.dataset.eh; loadEventHubs().catch(err => toast(err.message, 'err'));
  });
  $$('#ehTree [data-delehns]').forEach(b => b.onclick = async e => {
    e.stopPropagation();
    if (!confirm('Delete namespace "' + b.dataset.delehns + '" and all its hubs/events?')) return;
    try { await api('/eventhubs/namespaces/' + enc(b.dataset.delehns), { method: 'DELETE' });
      if (selectedEh && selectedEh.startsWith(b.dataset.delehns + '/')) selectedEh = null;
      toast('Namespace deleted'); await loadEventHubs(); } catch (err) { toast(err.message, 'err'); }
  });
  $$('#ehTree [data-deleh]').forEach(b => b.onclick = async e => {
    e.stopPropagation();
    if (!confirm('Delete event hub "' + b.dataset.delehhub + '"?')) return;
    try { await api('/eventhubs/' + enc(b.dataset.deleh) + '/hubs/' + enc(b.dataset.delehhub), { method: 'DELETE' });
      if (selectedEh === b.dataset.deleh + '/' + b.dataset.delehhub) selectedEh = null;
      toast('Event hub deleted'); await loadEventHubs(); } catch (err) { toast(err.message, 'err'); }
  });

  if (selectedEh) await renderEhHub();
  else {
    $('#ehHubTitle').textContent = 'Events';
    $('#ehEventCount').textContent = '';
    $('#ehStats').innerHTML = '';
    $('#ehEvents').innerHTML = '<div class="empty">Select an event hub to see events.</div>';
    $('#ehGroups').innerHTML = '<div class="empty">No event hub selected.</div>';
    $('#ehReceiveGroup').innerHTML = '<option value="$Default">$Default</option>';
    $('#ehReceiveResult').innerHTML = '';
  }
}

async function renderEhHub() {
  const [ns, hub] = selectedEh.split('/');
  $('#ehHubTitle').textContent = ns + ' / ' + hub;
  const [stats, events, groups] = await Promise.all([
    api('/eventhubs/' + enc(ns) + '/' + enc(hub) + '/stats'),
    api('/eventhubs/' + enc(ns) + '/' + enc(hub) + '/events?limit=30'),
    api('/eventhubs/' + enc(ns) + '/' + enc(hub) + '/consumer-groups')
  ]);
  $('#ehEventCount').textContent = stats.totalEvents + (stats.totalEvents === 1 ? ' event' : ' events');
  $('#ehStats').innerHTML = 'Partitions: ' + stats.partitions.map(p =>
    `<span class="chip">p${p.partitionId} �� ${p.eventCount}</span>`).join(' ');

  $('#ehEvents').innerHTML = events.length
    ? '<div class="table-wrap"><table><thead><tr><th>Seq<th>Partition<th>Offset<th>Body<th>Enqueued</th></tr></thead><tbody>' +
      events.map(e => `<tr><td>${e.sequenceNumber}</td><td>${e.partitionId}</td><td>${esc(e.offset)}</td>
        <td><code>${esc(JSON.stringify(e.body))}</code></td>
        <td>${new Date(e.enqueuedTime * 1000).toLocaleString()}</td></tr>`).join('') + '</tbody></table></div>'
    : '<div class="empty">No events yet. Send one below.</div>';

  $('#ehGroups').innerHTML = groups.length ? groups.map(g =>
    `<div class="item-row"><div><b>${esc(g.name)}</b></div>
      <div class="row-actions">${g.name === '$Default' ? '<span class="muted">default</span>' :
        `<button class="icon-btn danger" data-delehgroup="${esc(g.name)}" title="Delete group">�-</button>`}</div></div>`).join('')
    : '<div class="empty">No consumer groups.</div>';
  $('#ehReceiveGroup').innerHTML = groups.map(g => `<option value="${esc(g.name)}">${esc(g.name)}</option>`).join('') || '<option value="$Default">$Default</option>';
  $$('#ehGroups [data-delehgroup]').forEach(b => b.onclick = async () => {
    try { await api('/eventhubs/' + enc(ns) + '/' + enc(hub) + '/consumer-groups/' + enc(b.dataset.delehgroup), { method: 'DELETE' });
      toast('Consumer group deleted'); await renderEhHub(); } catch (err) { toast(err.message, 'err'); }
  });
}

async function createEhNs() {
  const name = $('#ehNsName').value.trim();
  if (!name) return toast('Enter a namespace name', 'err');
  try {
    await api('/eventhubs/namespaces', { method: 'POST', headers: J, body: JSON.stringify({ name }) });
    toggleEhNsForm(false); toast('Namespace created'); await loadEventHubs();
  } catch (e) { toast(e.message, 'err'); }
}

async function createEhHub() {
  const ns = $('#ehNsSelect').value, name = $('#ehHubName').value.trim();
  if (!ns || !name) return toast('Select a namespace and enter a hub name', 'err');
  const partitionCount = parseInt($('#ehPartitions').value || '2', 10);
  const rg = $('#ehRg').value;
  try {
    await api('/eventhubs/' + enc(ns) + '/hubs', { method: 'POST', headers: J, body: JSON.stringify({ name, partitionCount }) });
    if (rg) await api('/rg/' + enc(rg) + '/resources', { method: 'POST', headers: J, body: JSON.stringify({ kind: 'eventhub', name: ns + '/' + name }) });
    selectedEh = ns + '/' + name;
    $('#ehHubName').value = '';
    toast('Event hub created'); await loadEventHubs();
  } catch (e) { toast(e.message, 'err'); }
}

async function sendEhEvents() {
  if (!selectedEh) return toast('Select an event hub first', 'err');
  let body;
  try { body = JSON.parse($('#ehSendBody').value || '{}'); } catch (e) { return toast('Invalid JSON', 'err'); }
  const [ns, hub] = selectedEh.split('/');
  try {
    const r = await api('/eventhubs/' + enc(ns) + '/' + enc(hub) + '/send', { method: 'POST', headers: J, body: JSON.stringify(body) });
    toast(r.accepted + ' event(s) accepted');
    await loadEventHubs();
  } catch (e) { toast(e.message, 'err'); }
}

async function createEhGroup() {
  if (!selectedEh) return toast('Select an event hub first', 'err');
  const name = $('#ehGroupName').value.trim();
  if (!name) return toast('Enter a consumer group name', 'err');
  const [ns, hub] = selectedEh.split('/');
  try {
    await api('/eventhubs/' + enc(ns) + '/' + enc(hub) + '/consumer-groups', { method: 'POST', headers: J, body: JSON.stringify({ name }) });
    $('#ehGroupName').value = '';
    toast('Consumer group created'); await renderEhHub();
  } catch (e) { toast(e.message, 'err'); }
}

async function receiveEhEvents() {
  if (!selectedEh) return toast('Select an event hub first', 'err');
  const [ns, hub] = selectedEh.split('/');
  const body = { consumerGroup: $('#ehReceiveGroup').value || '$Default', maxEvents: parseInt($('#ehMaxEvents').value || '10', 10) };
  try {
    const r = await api('/eventhubs/' + enc(ns) + '/' + enc(hub) + '/receive', { method: 'POST', headers: J, body: JSON.stringify(body) });
    $('#ehReceiveResult').innerHTML = '<pre class="console">' + esc(JSON.stringify(r, null, 2)) + '</pre>';
    toast('Received ' + (r.events ? r.events.length : 0) + ' event(s)');
  } catch (e) { $('#ehReceiveResult').innerHTML = '<div class="empty">' + esc(e.message) + '</div>'; }
}

async function focusRef(view, ref) {
  if (view === 'rg') return selectRg(ref);
  if (view === 'cosmos') { selectedCosmos = ref; return loadCosmos(); }
  if (view === 'mongo') { selectedMongo = ref; return loadMongo(); }
  if (view === 'eventhubs') { selectedEh = ref; return loadEventHubs(); }
  if (view === 'lakehouse') { selectedLakehouse = ref; lhPath = ''; return loadLakehouse(); }
}

/* ---------- lakehouse ---------- */
function lhJoin(path, name) {
  return path ? path.replace(/\/$/, '') + '/' + name : name;
}

async function loadLakehouse() {
  const [lbs, g, c] = await Promise.all([api('/lakehouse'), api('/rg'), api('/catalog')]);
  lakehouses = lbs; groups = g; catalogItems = c; fillGroupSelects();
  if (!selectedLakehouse || !lakehouses.some(x => x.name === selectedLakehouse)) {
    selectedLakehouse = lakehouses.length ? lakehouses[0].name : null;
    lhPath = ''; selectedLhFile = null; selectedLhTable = null;
  }
  $('#lhCrumb').textContent = selectedLakehouse || 'Lakehouse';
  await renderLhExplorer();
  await renderLhPane();
}

async function renderLhExplorer() {
  if (!selectedLakehouse) {
    $('#lhExplorer').innerHTML = '<div class="az-empty" style="padding:20px 8px">No lakehouse selected.</div>';
    return;
  }
  const [files, tables, scs] = await Promise.all([
    api('/lakehouse/' + enc(selectedLakehouse) + '/files?path=' + enc(lhPath)),
    api('/lakehouse/' + enc(selectedLakehouse) + '/tables'),
    api('/lakehouse/' + enc(selectedLakehouse) + '/shortcuts')
  ]);
  const fileRows = files.map(f => `<button class="az-tree-item ${selectedLhFile === f.path ? 'sel' : ''}"
      data-lhfile="${esc(f.path)}" data-kind="${f.type}">
      <span class="az-glyph">${f.type === 'folder' ? '▸' : '·'}</span>${esc(f.name)}
      <small>${f.type === 'folder' ? '' : f.size + ' B'}</small></button>`).join('');
  const tableRows = tables.map(t => `<button class="az-tree-item ${selectedLhTable === t.name ? 'sel' : ''}"
      data-lhtable="${esc(t.name)}"><span class="az-glyph table">▦</span>${esc(t.name)}<small>${t.rows}</small></button>`).join('');
  const scRows = scs.map(s => `<div class="az-tree-item"><span class="az-glyph link">↗</span>${esc(s.name)}</div>`).join('');
  $('#lhExplorer').innerHTML = `<div class="az-explorer-section">
    <div class="az-explorer-title">◈ Lakehouses</div>
    ${lakehouses.map(l => `<button class="az-tree-item az-lh-item ${l.name === selectedLakehouse ? 'sel' : ''}" data-lh="${esc(l.name)}">
      ${esc(l.name)}<small>${l.tables}</small></button>`).join('')}
    <div class="divider"></div><div class="az-explorer-title">⌑ Files</div>
    <button class="az-tree-item" data-lhfolder="" data-kind="folder"><span class="az-glyph">▾</span>root</button>${fileRows}
    <div class="divider"></div><div class="az-explorer-title">▦ Tables</div>${tableRows || '<div class="az-tree-item muted">none</div>'}
    <div class="divider"></div><div class="az-explorer-title">↗ Shortcuts</div>${scRows || '<div class="az-tree-item muted">none</div>'}
  </div>`;
  $$('#lhExplorer [data-lh]').forEach(b => b.onclick = () => { selectedLakehouse = b.dataset.lh; lhPath = ''; selectedLhFile = null; selectedLhTable = null; loadLakehouse(); });
  $$('#lhExplorer [data-lhfolder]').forEach(b => b.onclick = () => {
    if (b.dataset.kind !== 'folder') return;
    lhPath = ''; lhTab = 'files'; renderLhExplorer().then(renderLhPane);
  });
  $$('#lhExplorer [data-lhfile]').forEach(b => b.onclick = () => {
    if (b.dataset.kind === 'folder') { lhPath = b.dataset.lhfile; lhTab = 'files'; }
    else { selectedLhFile = b.dataset.lhfile; lhTab = 'files'; }
    renderLhExplorer().then(renderLhPane);
  });
  $$('#lhExplorer [data-lhtable]').forEach(b => b.onclick = () => {
    selectedLhTable = b.dataset.lhtable; lhTab = 'tables'; renderLhExplorer().then(renderLhPane);
  });
}

async function renderLhPane() {
  $$('.az-tab').forEach(b => b.classList.toggle('selected', b.dataset.lhtab === lhTab));
  renderLhProps();
  if (!selectedLakehouse) {
    $('#lhCommands').innerHTML = ''; $('#lhPath').textContent = '';
    $('#lhPane').innerHTML = '<div class="az-empty">Create a lakehouse to browse files, tables and shortcuts.</div>';
    return;
  }
  const base = '/lakehouse/' + enc(selectedLakehouse);
  const common = `<button class="az-cmd danger" onclick="deleteLh()">Delete lakehouse</button>`;
  const segments = lhPath ? lhPath.split('/') : [];
  const crumbs = '<button onclick="lhOpenPath(\'\')">Files</button>' + segments.map((s, i) =>
    ' / <button onclick="lhOpenPath(\'' + esc(lhJoin(...segments.slice(0, i + 1))) + '\')">' + esc(s) + '</button>').join('');
  $('#lhPath').innerHTML = lhTab === 'files' ? crumbs : (lhTab === 'tables' ? 'Tables' : lhTab === 'shortcuts' ? 'Shortcuts' : 'SQL analytics endpoint');

  if (lhTab === 'files') {
    const entries = await api(base + '/files?path=' + enc(lhPath));
    $('#lhCommands').innerHTML = `<button class="az-cmd primary" onclick="$('#lhUpload').click()">↑ Upload files</button>
      <button class="az-cmd" onclick="lhNewFolder()">＋ New folder</button>
      <button class="az-cmd" onclick="lhLoadTable()">▦ Load to table</button>
      <button class="az-cmd danger" onclick="lhDeleteSelection()">✕ Delete</button>${common}`;
    $('#lhPane').innerHTML = entries.length
      ? `<table class="az-datalist"><thead><tr><th>Name<th>Type<th>Size<th>Modified</tr></thead><tbody>${entries.map(e =>
          `<tr data-lhp="${esc(e.path)}" data-kind="${e.type}" class="${selectedLhFile === e.path ? 'sel' : ''}">
            <td><span class="az-name"><span class="az-glyph">${e.type === 'folder' ? '▸' : '·'}</span>${esc(e.name)}</span></td>
            <td>${e.type}</td><td>${e.type === 'file' ? e.size + ' B' : '—'}</td>
            <td>${e.type === 'file' ? new Date(e.modified * 1000).toLocaleString() : '—'}</td></tr>`).join('')}</tbody></table>`
      : '<div class="az-empty">This folder is empty. Upload files to add data.</div>';
    $$('#lhPane [data-lhp]').forEach(row => row.onclick = () => {
      if (row.dataset.kind === 'folder') { lhPath = row.dataset.lhp; }
      else { selectedLhFile = row.dataset.lhp; }
      renderLhExplorer().then(renderLhPane);
    });
    $('#lhUpload').onchange = async e => { await lhUpload(e.target.files); e.target.value = ''; };
  } else if (lhTab === 'tables') {
    const [tables, schema, preview] = await Promise.all([
      api(base + '/tables'),
      selectedLhTable ? api(base + '/tables/' + enc(selectedLhTable) + '/schema') : Promise.resolve(null),
      selectedLhTable ? api(base + '/tables/' + enc(selectedLhTable) + '/preview?limit=50') : Promise.resolve(null)
    ]);
    $('#lhCommands').innerHTML = `<button class="az-cmd" onclick="renderLhPane()">↻ Refresh</button>
      <button class="az-cmd" onclick="setLhTab('sql')">⌘ Open SQL endpoint</button>
      <button class="az-cmd danger" onclick="lhDropTable()">✕ Delete table</button>${common}`;
    $('#lhPane').innerHTML = `<table class="az-datalist"><thead><tr><th>Name<th>Source file<th>Rows</tr></thead><tbody>
      ${tables.map(t => `<tr data-lht="${esc(t.name)}"><td><span class="az-name"><span class="az-glyph table">▦</span>${esc(t.name)}</span></td>
        <td>${esc(t.source_file || '—')}</td><td>${t.rows}</td></tr>`).join('') || '<tr><td colspan="3" class="muted">No tables yet — load a file from the Files tab.</td></tr>'}
      </tbody></table>${preview ? '<div class="divider"></div><h3>Preview · ' + esc(selectedLhTable) + '</h3>' + tbl(preview) +
        (schema ? '<div class="muted" style="margin-top:8px">' + schema.length + ' columns</div>' : '') : ''}`;
    $$('#lhPane [data-lht]').forEach(row => row.onclick = () => { selectedLhTable = row.dataset.lht; renderLhExplorer().then(renderLhPane); });
  } else if (lhTab === 'shortcuts') {
    const scs = await api(base + '/shortcuts');
    $('#lhCommands').innerHTML = `<button class="az-cmd" onclick="renderLhPane()">↻ Refresh</button>${common}`;
    $('#lhPane').innerHTML = `<div class="az-inline-field"><input id="lhScName" placeholder="shortcut name">
      <input id="lhScTarget" placeholder="blob://raw/sales.csv"><button class="primary" onclick="lhAddShortcut()">Add shortcut</button></div>
      <table class="az-datalist"><thead><tr><th>Name<th>Target<th></tr></thead><tbody>
      ${scs.map(s => `<tr><td><span class="az-name"><span class="az-glyph link">↗</span>${esc(s.name)}</span></td>
        <td>${esc(s.target)}</td><td><button class="icon-btn danger" onclick="lhDropShortcut('${esc(s.name)}')" title="Delete">×</button></td></tr>`).join('')
        || '<tr><td colspan="3" class="muted">No shortcuts yet.</td></tr>'}</tbody></table>`;
  } else {
    $('#lhCommands').innerHTML = `<button class="az-cmd primary" onclick="lhRunQuery()">▶ Run</button>${common}`;
    $('#lhPane').innerHTML = `<textarea id="lhSql" class="sqlbox az-sql">select * from ${esc(selectedLhTable || 'sales_lake')}</textarea>
      <div id="lhSqlResult" style="margin-top:12px"></div>`;
  }
}

function renderLhProps() {
  const l = lakehouses.find(x => x.name === selectedLakehouse);
  $('#lhProps').innerHTML = l ? `<div class="az-props">
    <div class="az-prop"><label>Name</label><div>${esc(l.name)}</div></div>
    <div class="az-prop"><label>Description</label><div>${esc(l.description || '—')}</div></div>
    <div class="az-prop"><label>Location</label><div>${esc(l.location)}</div></div>
    <div class="az-prop"><label>Files</label><div>${l.files}</div></div>
    <div class="az-prop"><label>Tables</label><div>${l.tables}</div></div>
    <div class="az-prop"><label>Shortcuts</label><div>${l.shortcuts}</div></div>
    <div class="az-prop"><label>SQL endpoint</label><div>local · DuckDB</div></div>
    <button class="ghost" style="width:100%" onclick="go('sql')">Open SQL Lake →</button>
  </div>` : '<div class="az-empty" style="padding:20px 8px">No properties.</div>';
}

function toggleLhForm(show) {
  $('#lhForm').hidden = !show;
  if (show) { $('#lhName').value = ''; $('#lhDesc').value = ''; $('#lhName').focus(); }
}

async function createLh() {
  const name = $('#lhName').value.trim();
  if (!name) return toast('Enter a lakehouse name', 'err');
  try {
    const body = { name, description: $('#lhDesc').value.trim(), rg: $('#lhRg').value };
    const l = await api('/lakehouse', { method: 'POST', headers: J, body: JSON.stringify(body) });
    selectedLakehouse = l.name; lhPath = ''; selectedLhFile = null; selectedLhTable = null;
    toggleLhForm(false); toast('Lakehouse created'); await loadLakehouse();
  } catch (e) { toast(e.message, 'err'); }
}

async function deleteLh() {
  if (!selectedLakehouse || !confirm('Delete lakehouse ' + selectedLakehouse + ' and all of its files and tables?')) return;
  try {
    await api('/lakehouse/' + enc(selectedLakehouse), { method: 'DELETE' });
    toast('Lakehouse deleted'); selectedLakehouse = null; await loadLakehouse();
  } catch (e) { toast(e.message, 'err'); }
}

function setLhTab(tab) { lhTab = tab; renderLhPane(); }

function lhOpenPath(path) { lhPath = path; selectedLhFile = null; lhTab = 'files'; renderLhPane(); }

async function lhNewFolder() {
  const name = prompt('Folder name');
  if (!name) return;
  try {
    await api('/lakehouse/' + enc(selectedLakehouse) + '/files/folder', { method: 'POST', headers: J,
      body: JSON.stringify({ path: lhJoin(lhPath, name) }) });
    toast('Folder created'); await renderLhExplorer(); await renderLhPane();
  } catch (e) { toast(e.message, 'err'); }
}

async function lhUpload(files) {
  if (!selectedLakehouse || !files.length) return;
  try {
    for (const file of files) {
      const fd = new FormData(); fd.append('file', file);
      await api('/lakehouse/' + enc(selectedLakehouse) + '/files/upload?path=' + enc(lhJoin(lhPath, file.name)),
        { method: 'POST', body: fd });
    }
    toast(files.length + ' file(s) uploaded'); await renderLhExplorer(); await renderLhPane();
  } catch (e) { toast(e.message, 'err'); }
}

async function lhLoadTable() {
  const source = selectedLhFile || prompt('Source file path inside Files');
  if (!source) return toast('Select a file first', 'err');
  const table = prompt('Table name', source.split('/').pop().replace(/\.[^.]+$/, '').replace(/[^A-Za-z0-9_-]/g, '_'));
  if (!table) return;
  try {
    await api('/lakehouse/' + enc(selectedLakehouse) + '/tables', { method: 'POST', headers: J,
      body: JSON.stringify({ name: table, sourceFile: source }) });
    selectedLhTable = table; lhTab = 'tables'; toast('Table loaded'); await loadLakehouse();
  } catch (e) { toast(e.message, 'err'); }
}

async function lhDeleteSelection() {
  if (!selectedLhFile) return toast('Select a file or folder first', 'err');
  if (!confirm('Delete ' + selectedLhFile + '?')) return;
  try {
    await api('/lakehouse/' + enc(selectedLakehouse) + '/files?path=' + enc(selectedLhFile), { method: 'DELETE' });
    selectedLhFile = null; toast('Deleted'); await loadLakehouse();
  } catch (e) { toast(e.message, 'err'); }
}

async function lhDropTable() {
  if (!selectedLhTable) return toast('Select a table first', 'err');
  if (!confirm('Delete table ' + selectedLhTable + '?')) return;
  try {
    await api('/lakehouse/' + enc(selectedLakehouse) + '/tables/' + enc(selectedLhTable), { method: 'DELETE' });
    selectedLhTable = null; toast('Table deleted'); await loadLakehouse();
  } catch (e) { toast(e.message, 'err'); }
}

async function lhAddShortcut() {
  const name = $('#lhScName').value.trim(), target = $('#lhScTarget').value.trim();
  if (!name || !target) return toast('Enter a name and target', 'err');
  try {
    await api('/lakehouse/' + enc(selectedLakehouse) + '/shortcuts', { method: 'POST', headers: J,
      body: JSON.stringify({ name, target }) });
    toast('Shortcut added'); await renderLhExplorer(); await renderLhPane();
  } catch (e) { toast(e.message, 'err'); }
}

async function lhDropShortcut(name) {
  try {
    await api('/lakehouse/' + enc(selectedLakehouse) + '/shortcuts/' + enc(name), { method: 'DELETE' });
    toast('Shortcut removed'); await renderLhExplorer(); await renderLhPane();
  } catch (e) { toast(e.message, 'err'); }
}

async function lhRunQuery() {
  try {
    const r = await api('/lakehouse/' + enc(selectedLakehouse) + '/query', { method: 'POST', headers: J,
      body: JSON.stringify({ query: $('#lhSql').value }) });
    $('#lhSqlResult').innerHTML = tbl(r) + '<div class="muted" style="margin-top:8px">' + r.rows.length + ' rows</div>';
  } catch (e) { $('#lhSqlResult').innerHTML = '<div class="empty">' + esc(e.message) + '</div>'; }
}

/* ---------- monitor ---------- */
async function loadMonitor() {
  const runs = await api('/runs');
  $('#rn').innerHTML = runs.length ? runs.map(r => runRow(r, true)).join('')
    : '<div class="empty">No runs recorded yet.</div>';
}

/* ---------- boot ---------- */
$$('.nav').forEach(b => b.insertAdjacentHTML('afterbegin', icon(b.dataset.view)));
$$('.nav').forEach(b => b.onclick = () => go(b.dataset.view));
bindSearch('#search', '#searchResults');
bindSearch('#dashSearch', '#dashResults');
document.addEventListener('keydown', e => {
  if (e.key === '/' && !['INPUT', 'TEXTAREA'].includes(document.activeElement.tagName)) {
    e.preventDefault();
    ($('#search').offsetParent ? $('#search') : $('#dashSearch')).focus();
  }
});
function routeFromHash() {
  const parts = location.hash.slice(1).split('/');
  const view = parts[0];
  const ref = parts.length > 1 ? parts.slice(1).map(decodeURIComponent).join('/') : null;
  if (!loaders[view]) { go('dashboard', false); return; }
  go(view, false);
  if (ref) setTimeout(() => focusRef(view, ref), 60);
}
window.addEventListener('hashchange', () => {
  const v = location.hash.slice(1).split('/')[0];
  if (loaders[v] && v !== currentView) routeFromHash();
});
routeFromHash();
