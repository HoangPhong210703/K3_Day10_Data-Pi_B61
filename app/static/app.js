import { PipelineClient } from './pipeline-client.js';

const CARD_W = 224;
const COL_STEP = CARD_W + 120;
const ROW_GAP = 96;
const GROUP_PAD = 18;
const GROUP_HEAD = 44;
const MIN_FIT_SCALE = 0.34;

const client = new PipelineClient({ view: 'full' });

const el = (id) => document.getElementById(id);
const stageEl = el('stage');
const viewport = el('viewport');
const svg = el('edges');
const groupsHost = el('groups');
const cardsHost = el('cards');

const layout = new Map();
const cardEls = new Map();
const edgeEls = new Map();
const groupEls = new Map();
const groupAccent = new Map();

let selected = null;
let userMovedCamera = false;
const camera = { x: 0, y: 0, scale: 1 };

// ---------------------------------------------------------------------------
// Layout: one column per group, members stacked vertically
// ---------------------------------------------------------------------------

/**
 * Positions come straight from the registry's `col` / `row`, which encode the
 * lab's canonical figure: column = stage of the causal chain, row = lane.
 * Row offsets are resolved from measured card heights in layoutRows().
 */
function computeLayout(graph) {
  const positions = new Map();
  for (const asset of graph.assets) {
    positions.set(asset.key, { x: asset.col * COL_STEP, y: asset.row * 200, row: asset.row });
  }
  return positions;
}

// ---------------------------------------------------------------------------
// Camera
// ---------------------------------------------------------------------------

function applyCamera() {
  viewport.style.transform = `translate(${camera.x}px, ${camera.y}px) scale(${camera.scale})`;
  stageEl.style.backgroundPosition = `${camera.x}px ${camera.y}px`;
  stageEl.style.backgroundSize = `${22 * camera.scale}px ${22 * camera.scale}px`;
}

function contentBounds() {
  let minX = Infinity, minY = Infinity, maxX = -Infinity, maxY = -Infinity;
  for (const [key, pos] of layout) {
    const h = cardEls.get(key)?.offsetHeight || 130;
    minX = Math.min(minX, pos.x); minY = Math.min(minY, pos.y);
    maxX = Math.max(maxX, pos.x + CARD_W); maxY = Math.max(maxY, pos.y + h);
  }
  if (!Number.isFinite(minX)) return null;
  minX -= GROUP_PAD; minY -= GROUP_PAD + GROUP_HEAD;
  maxX += GROUP_PAD; maxY += GROUP_PAD;
  return { minX, minY, maxX, maxY, w: maxX - minX, h: maxY - minY };
}

function stageSize() {
  const rect = stageEl.getBoundingClientRect();
  return { w: rect.width, h: rect.height };
}

// Space the floating chrome occupies over the canvas.
const INSET = { top: 76, bottom: 118, side: 56 };

function fitToScreen() {
  const bounds = contentBounds();
  if (!bounds) return;
  const { w: sw, h: sh } = stageSize();
  const availW = sw - INSET.side * 2;
  const availH = sh - INSET.top - INSET.bottom;
  const scale = Math.min(1.05, availW / bounds.w, availH / bounds.h);
  camera.scale = Math.max(MIN_FIT_SCALE, scale);
  camera.x = INSET.side + (availW - bounds.w * camera.scale) / 2 - bounds.minX * camera.scale;
  camera.y = INSET.top + (availH - bounds.h * camera.scale) / 2 - bounds.minY * camera.scale;
  applyCamera();
}

function zoomBy(factor, cx, cy) {
  userMovedCamera = true;
  const { w, h } = stageSize();
  cx = cx ?? w / 2; cy = cy ?? h / 2;
  const next = Math.min(2.2, Math.max(0.25, camera.scale * factor));
  const ratio = next / camera.scale;
  camera.x = cx - (cx - camera.x) * ratio;
  camera.y = cy - (cy - camera.y) * ratio;
  camera.scale = next;
  applyCamera();
}

stageEl.addEventListener('pointerdown', (event) => {
  if (event.button !== 0 || event.target.closest('.card')) return;
  const pan = { px: event.clientX, py: event.clientY, ox: camera.x, oy: camera.y };
  userMovedCamera = true;
  stageEl.classList.add('panning');
  const move = (e) => {
    camera.x = pan.ox + (e.clientX - pan.px);
    camera.y = pan.oy + (e.clientY - pan.py);
    applyCamera();
  };
  const stop = () => {
    stageEl.classList.remove('panning');
    for (const [type, fn] of [['pointermove', move], ['pointerup', stop], ['mousemove', move], ['mouseup', stop]]) {
      window.removeEventListener(type, fn);
    }
  };
  window.addEventListener('pointermove', move);
  window.addEventListener('pointerup', stop);
  window.addEventListener('mousemove', move);
  window.addEventListener('mouseup', stop);
});

stageEl.addEventListener('wheel', (event) => {
  event.preventDefault();
  if (event.ctrlKey || event.metaKey) {
    zoomBy(event.deltaY < 0 ? 1.1 : 0.9, event.clientX, event.clientY);
  } else {
    camera.x -= event.deltaX; camera.y -= event.deltaY;
    applyCamera();
  }
}, { passive: false });

// ---------------------------------------------------------------------------
// Rendering
// ---------------------------------------------------------------------------

function glyphFor(kind) {
  if (kind === 'ChromaDB') return '◈';
  if (kind === 'Markdown') return '▤';
  if (kind === 'Crossref') return '◫';
  return '▦';
}

function buildCards(graph) {
  cardsHost.innerHTML = '';
  cardEls.clear(); layout.clear();
  const positions = computeLayout(graph);

  for (const asset of graph.assets) {
    const { x, y, row } = positions.get(asset.key);
    layout.set(asset.key, { x, y, row });

    const card = document.createElement('div');
    card.className = 'card';
    card.id = `card-${asset.key}`;
    card.dataset.state = 'never';
    card.tabIndex = 0;
    card.style.left = `${x}px`;
    card.style.top = `${y}px`;
    card.style.setProperty('--accent', `var(--${groupAccent.get(asset.group) || 'faint'})`);
    card.innerHTML = `
      <div class="card-head">
        <div class="card-name"><span class="card-glyph">${glyphFor(asset.kind)}</span><span>${asset.name}</span></div>
        <div class="card-desc">${asset.description || 'No description'}</div>
      </div>
      <div class="progress"><div class="bar"></div></div>
      <div class="card-row status-row" data-kind="never">
        <span class="k">Never materialized</span><span class="v"></span>
      </div>
      ${asset.has_checks ? `
      <div class="card-row checks-row">
        <span class="k">Checks</span><span class="checks"><span class="none">—</span></span>
      </div>` : ''}
      <div class="card-foot">
        <span class="kind" data-kind="${asset.kind}"><span class="dot"></span>${asset.kind}</span>
      </div>`;

    makeDraggable(card, asset.key);
    card.addEventListener('click', () => {
      if (card.dataset.moved === '1') { card.dataset.moved = '0'; return; }
      openPanel(asset.key);
    });
    card.addEventListener('pointerenter', () => highlightEdges(asset.key, true));
    card.addEventListener('pointerleave', () => highlightEdges(asset.key, false));

    cardsHost.appendChild(card);
    cardEls.set(asset.key, card);
  }
}

function makeDraggable(card, key) {
  card.addEventListener('pointerdown', (event) => {
    if (event.button !== 0) return;
    event.stopPropagation();
    event.preventDefault();

    const pos = layout.get(key);
    const drag = { px: event.clientX, py: event.clientY, ox: pos.x, oy: pos.y, moved: false };
    card.classList.add('dragging');

    const move = (e) => {
      const dx = (e.clientX - drag.px) / camera.scale;
      const dy = (e.clientY - drag.py) / camera.scale;
      if (Math.abs(dx) > 2 || Math.abs(dy) > 2) drag.moved = true;
      pos.x = drag.ox + dx; pos.y = drag.oy + dy;
      card.style.left = `${pos.x}px`;
      card.style.top = `${pos.y}px`;
      drawEdges(); drawGroups();
    };
    const stop = () => {
      card.dataset.moved = drag.moved ? '1' : '0';
      card.classList.remove('dragging');
      for (const [type, fn] of [['pointermove', move], ['pointerup', stop], ['pointercancel', stop], ['mousemove', move], ['mouseup', stop]]) {
        window.removeEventListener(type, fn);
      }
    };
    window.addEventListener('pointermove', move);
    window.addEventListener('pointerup', stop);
    window.addEventListener('pointercancel', stop);
    window.addEventListener('mousemove', move);
    window.addEventListener('mouseup', stop);
  });
}

/**
 * Cards differ in height, so rows are packed from measured heights rather than
 * a fixed pitch. The gap leaves room for each group box's header.
 */
function layoutRows() {
  const rows = new Map();
  for (const [key, pos] of layout) {
    const row = pos.row ?? 0;
    if (!rows.has(row)) rows.set(row, []);
    rows.get(row).push(key);
  }

  let offset = 0;
  for (const row of [...rows.keys()].sort((a, b) => a - b)) {
    const keys = rows.get(row);
    let tallest = 0;
    for (const key of keys) {
      const pos = layout.get(key);
      pos.y = offset;
      cardEls.get(key).style.top = `${offset}px`;
      tallest = Math.max(tallest, cardEls.get(key).offsetHeight || 130);
    }
    offset += tallest + ROW_GAP;
  }
  drawEdges();
  drawGroups();
}

function buildGroups(graph) {
  groupsHost.innerHTML = '';
  groupEls.clear();
  for (const group of graph.groups) {
    groupAccent.set(group.key, group.accent);
    const box = document.createElement('div');
    box.className = 'group';
    box.dataset.accent = group.accent;
    box.innerHTML = `<div class="group-head">
        <span class="group-title">${group.label}</span>
        <div class="group-sub">${group.description}</div>
      </div>`;
    groupsHost.appendChild(box);
    groupEls.set(group.key, box);
  }
  drawGroups();
}

function drawGroups() {
  for (const [key, box] of groupEls) {
    const members = client.graph.assets.filter((a) => a.group === key);
    if (!members.length) { box.hidden = true; continue; }
    box.hidden = false;
    let minX = Infinity, minY = Infinity, maxX = -Infinity, maxY = -Infinity;
    for (const member of members) {
      const pos = layout.get(member.key);
      if (!pos) continue;
      const h = cardEls.get(member.key)?.offsetHeight || 130;
      minX = Math.min(minX, pos.x); minY = Math.min(minY, pos.y);
      maxX = Math.max(maxX, pos.x + CARD_W); maxY = Math.max(maxY, pos.y + h);
    }
    box.style.left = `${minX - GROUP_PAD}px`;
    box.style.top = `${minY - GROUP_PAD - GROUP_HEAD}px`;
    box.style.width = `${maxX - minX + GROUP_PAD * 2}px`;
    box.style.height = `${maxY - minY + GROUP_PAD * 2 + GROUP_HEAD}px`;
  }
}

/**
 * Two assets in the same column flow top-to-bottom, so route those edges
 * vertically; everything else flows left-to-right.
 */
function pathFor(fromKey, toKey) {
  const a = layout.get(fromKey);
  const b = layout.get(toKey);
  if (!a || !b) return '';
  const ah = cardEls.get(fromKey)?.offsetHeight || 130;
  const bh = cardEls.get(toKey)?.offsetHeight || 130;

  if (Math.abs(a.x - b.x) < CARD_W * 0.5) {
    const x1 = a.x + CARD_W / 2, y1 = a.y + ah;
    const x2 = b.x + CARD_W / 2, y2 = b.y;
    const bend = Math.max(18, (y2 - y1) / 2);
    return `M ${x1} ${y1} C ${x1} ${y1 + bend}, ${x2} ${y2 - bend}, ${x2} ${y2}`;
  }

  const leftToRight = a.x <= b.x;
  const x1 = leftToRight ? a.x + CARD_W : a.x;
  const x2 = leftToRight ? b.x : b.x + CARD_W;
  const y1 = a.y + ah / 2, y2 = b.y + bh / 2;
  const bend = Math.max(40, Math.abs(x2 - x1) / 2);
  const dir = leftToRight ? 1 : -1;
  return `M ${x1} ${y1} C ${x1 + bend * dir} ${y1}, ${x2 - bend * dir} ${y2}, ${x2} ${y2}`;
}

function buildEdges(graph) {
  svg.innerHTML = '';
  edgeEls.clear();
  for (const edge of graph.edges) {
    const id = `${edge.from}__${edge.to}`;
    const path = document.createElementNS('http://www.w3.org/2000/svg', 'path');
    path.setAttribute('class', 'edge');
    path.dataset.state = 'idle';
    if (edge.emphasis) path.dataset.emphasis = 'true';
    path.id = `edge-${id}`;
    svg.appendChild(path);
    edgeEls.set(id, { path, edge });
  }
  drawEdges();
}

function drawEdges() {
  let maxX = 0, maxY = 0;
  for (const [, { path, edge }] of edgeEls) {
    path.setAttribute('d', pathFor(edge.from, edge.to));
    for (const key of [edge.from, edge.to]) {
      const pos = layout.get(key);
      if (pos) { maxX = Math.max(maxX, pos.x); maxY = Math.max(maxY, pos.y); }
    }
  }
  svg.setAttribute('width', maxX + CARD_W + 400);
  svg.setAttribute('height', maxY + 500);
}

function highlightEdges(key, on) {
  for (const [, { path, edge }] of edgeEls) {
    if (edge.from === key || edge.to === key) path.classList.toggle('highlight', on);
  }
}

// ---------------------------------------------------------------------------
// State -> DOM
// ---------------------------------------------------------------------------

function relativeTime(ms) {
  if (!ms) return '';
  const diff = (Date.now() - ms) / 1000;
  if (diff < 60) return 'just now';
  if (diff < 3600) return `${Math.floor(diff / 60)}m ago`;
  if (diff < 86400) return `${Math.floor(diff / 3600)}h ago`;
  return new Date(ms).toLocaleDateString(undefined, { month: 'short', day: 'numeric' });
}

const STATUS_LABEL = {
  never: 'Never materialized',
  materializing: 'Materializing',
  materialized: 'Materialized',
  overdue: 'Overdue',
  failed: 'Failed',
};

client.on('asset', (asset) => {
  const card = cardEls.get(asset.key);
  if (!card) return;
  card.dataset.state = asset.state;

  const row = card.querySelector('.status-row');
  row.dataset.kind = asset.state === 'materializing' ? 'materialized' : asset.state;
  row.querySelector('.k').innerHTML = asset.state === 'materializing'
    ? `<span class="spinner"></span>${asset.message || 'Materializing'}`
    : STATUS_LABEL[asset.state];
  row.querySelector('.v').textContent =
    asset.state === 'materialized' || asset.state === 'overdue' ? relativeTime(asset.materializedAt) : '';

  const progress = card.querySelector('.progress');
  const bar = progress.querySelector('.bar');
  if (asset.state === 'materializing') {
    if (asset.progress?.total) {
      progress.dataset.mode = 'determinate';
      bar.style.width = `${(asset.progress.done / asset.progress.total) * 100}%`;
    } else {
      progress.dataset.mode = 'indeterminate';
      bar.style.width = '';
    }
  } else if (asset.state === 'materialized' || asset.state === 'overdue') {
    progress.dataset.mode = 'determinate';
    bar.style.width = '100%';
  } else {
    progress.dataset.mode = 'determinate';
    bar.style.width = '0%';
  }

  const checks = card.querySelector('.checks');
  if (checks) {
    checks.innerHTML = asset.checks
      ? `${asset.checks.failed ? `<span class="bad">⚠ ${asset.checks.failed}</span>` : ''}<span class="ok">✓ ${asset.checks.passed}</span>`
      : '<span class="none">—</span>';
  }

  if (selected === asset.key) openPanel(asset.key);
  drawGroups();
});

client.on('edge', ({ id, state }) => {
  const entry = edgeEls.get(id);
  if (entry) entry.path.dataset.state = state;
});

client.on('run', ({ mode, status, error, runId }) => {
  const node = el('status');
  if (status === 'failed') {
    node.dataset.tone = 'error';
    node.textContent = `Run failed — ${error || 'unknown error'}`;
    return;
  }
  const label = { mock: 'Simulated run', live: 'Live run', replay: 'Replay' }[mode] || 'Run';
  node.dataset.tone = status === 'finished' ? '' : (mode === 'mock' ? 'mock' : mode === 'live' ? 'live' : '');
  node.textContent = status === 'finished'
    ? `${label} finished`
    : mode === 'mock'
      ? `${label} — simulated timings, not measured results`
      : `${label} in progress…`;
  if (status === 'finished' && mode !== 'mock') refreshStats();
});

client.on('stage', ({ label, status }) => {
  const node = el('status');
  if (status === 'running' && label && node.dataset.tone !== 'error') {
    node.textContent = `${label}…`;
  }
});

// ---------------------------------------------------------------------------
// Stat tiles
// ---------------------------------------------------------------------------

function sparkline(values) {
  if (!values || values.length < 2) return '';
  const w = 104, h = 26;
  const min = Math.min(...values), max = Math.max(...values);
  const span = max - min || 1;
  const points = values.map((v, i) => [
    (i / (values.length - 1)) * w,
    h - ((v - min) / span) * (h - 4) - 2,
  ]);
  const line = points.map(([x, y], i) => `${i ? 'L' : 'M'} ${x.toFixed(1)} ${y.toFixed(1)}`).join(' ');
  const area = `${line} L ${w} ${h} L 0 ${h} Z`;
  return `<svg width="${w}" height="${h}" viewBox="0 0 ${w} ${h}">
    <path class="spark-area" d="${area}" /><path class="spark-line" d="${line}" /></svg>`;
}

function tile({ label, value, foot = '', tone = '', spark = null }) {
  return `<div class="tile" data-tone="${tone}">
    <div class="label">${label}</div>
    <div class="value">${value}</div>
    ${spark ? sparkline(spark) : ''}
    <div class="foot">${foot}</div>
  </div>`;
}

async function refreshStats() {
  let assets, artifacts;
  try {
    [assets, artifacts] = await Promise.all([
      fetch('/api/assets').then((r) => r.json()),
      fetch('/api/artifacts').then((r) => r.json()),
    ]);
  } catch {
    return;
  }

  // scope every tile to the assets actually on screen, not the whole registry
  const entries = Object.entries(assets.assets || {})
    .filter(([key]) => client.assets.has(key))
    .map(([, entry]) => entry);
  const materialized = entries.filter((e) => e.materialized).length;
  const overdue = entries.filter((e) => e.overdue).length;

  let failedChecks = 0;
  let totalChecks = 0;
  for (const report of Object.values(artifacts.quality || {})) {
    if (!report) continue;
    for (const check of report.checks || []) {
      totalChecks += 1;
      if (!check.success) failedChecks += 1;
    }
  }

  const hit = artifacts.metrics?.baseline?.retrieval_hit_rate;
  const fresh = artifacts.freshness?.baseline;

  el('stats').innerHTML = [
    tile({
      label: 'Assets materialized',
      value: `${materialized} / ${entries.length}`,
      foot: materialized === entries.length ? 'all up to date' : 'run the pipeline to fill',
      tone: materialized === entries.length ? 'good' : '',
    }),
    tile({
      label: 'Check failures',
      value: totalChecks ? failedChecks : '—',
      foot: totalChecks ? `of ${totalChecks} checks` : 'no quality report yet',
      tone: !totalChecks ? '' : failedChecks ? 'bad' : 'good',
    }),
    tile({
      label: 'Overdue assets',
      value: overdue,
      foot: `freshness threshold ${artifacts.config?.freshness_threshold_days ?? 180}d`,
      tone: overdue ? 'warn' : 'good',
    }),
    tile({
      label: 'Retrieval hit rate',
      value: hit === undefined || hit === null ? '—' : hit.toFixed(2),
      foot: hit == null ? 'no baseline metrics yet' : `top-k ${artifacts.config?.top_k ?? 4}`,
      tone: hit == null ? '' : hit >= 0.9 ? 'good' : 'warn',
    }),
    fresh
      ? tile({
          label: 'Rows fresh',
          value: `${fresh.total_rows - fresh.stale_rows} / ${fresh.total_rows}`,
          foot: `oldest ${fresh.oldest_published ?? '—'}`,
          tone: fresh.is_fresh ? 'good' : 'warn',
        })
      : '',
  ].join('');
}

// ---------------------------------------------------------------------------
// Bottom detail panel
// ---------------------------------------------------------------------------

function escapeHtml(text) {
  return String(text).replace(/[&<>]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;' }[c]));
}

async function openPanel(key) {
  const first = selected !== key;
  selected = key;
  for (const [k, card] of cardEls) card.classList.toggle('selected', k === key);

  const asset = client.assets.get(key);
  const opening = el('panel').hidden;
  el('panel').hidden = false;
  document.body.classList.add('panel-open');
  if (opening && !userMovedCamera) setTimeout(fitToScreen, 240);
  el('panel-title').textContent = asset.name;
  el('panel-sub').textContent = asset.description || '';

  const body = el('panel-body');
  if (first) body.innerHTML = '<p class="foot">Loading…</p>';

  let detail;
  try {
    detail = await client.assetDetail(key);
  } catch {
    return;
  }
  if (selected !== key) return;

  const paths = (detail.paths || [])
    .map((p) => `<div class="path"><span>${p.path}</span>${
      p.exists ? `<span>${(p.bytes / 1024).toFixed(1)} KB</span>` : '<span class="missing">missing</span>'
    }</div>`).join('');

  const checks = detail.checks?.detail
    ? `<ul>${detail.checks.detail.map((c) => `<li class="${c.success ? 'ok' : 'bad'}">${c.check}</li>`).join('')}</ul>`
    : '<p class="foot" style="color:var(--faint);font-size:12px">No quality checks attached.</p>';

  body.innerHTML = `
    <section>
      <h3>Status</h3>
      <dl>
        <dt>State</dt><dd>${STATUS_LABEL[asset.state]}</dd>
        <dt>Group</dt><dd>${asset.group}</dd>
        <dt>Kind</dt><dd>${asset.kind}</dd>
        ${detail.materialized_at ? `<dt>Materialized</dt><dd>${new Date(detail.materialized_at * 1000).toLocaleString()}</dd>` : ''}
        ${detail.freshness ? `<dt>Stale rows</dt><dd>${detail.freshness.stale_rows} / ${detail.freshness.total_rows}</dd>` : ''}
      </dl>
      <h3 style="margin-top:16px">Quality checks</h3>
      ${checks}
    </section>
    <section>
      <h3>Files</h3>
      ${paths || '<p style="color:var(--faint);font-size:12px">None declared.</p>'}
    </section>
    <section>
      <h3>Preview</h3>
      ${detail.preview
        ? `<pre>${typeof detail.preview === 'string'
            ? escapeHtml(detail.preview)
            : escapeHtml(JSON.stringify(detail.preview, null, 2))}</pre>`
        : '<p style="color:var(--faint);font-size:12px">Nothing to preview yet.</p>'}
    </section>`;
}

function closePanel() {
  selected = null;
  el('panel').hidden = true;
  document.body.classList.remove('panel-open');
  if (!userMovedCamera) setTimeout(fitToScreen, 240);
  for (const card of cardEls.values()) card.classList.remove('selected');
}

el('panel-close').addEventListener('click', closePanel);
window.addEventListener('keydown', (event) => { if (event.key === 'Escape') closePanel(); });

// ---------------------------------------------------------------------------
// Controls
// ---------------------------------------------------------------------------

el('btn-simulate').addEventListener('click', () => client.mock());
el('btn-reset').addEventListener('click', async () => {
  client.reset();
  await client.refreshStatus();
  refreshStats();
  el('status').dataset.tone = '';
  el('status').textContent = 'Reset to what is on disk';
});
el('btn-live').addEventListener('click', async () => {
  try {
    await client.runLive('baseline');
  } catch (err) {
    el('status').dataset.tone = 'error';
    el('status').textContent = String(err.message || err);
  }
});
el('btn-zoom-in').addEventListener('click', () => zoomBy(1.15));
el('btn-zoom-out').addEventListener('click', () => zoomBy(0.87));
el('btn-fit').addEventListener('click', fitToScreen);

// ---------------------------------------------------------------------------
// Boot
// ---------------------------------------------------------------------------

(async () => {
  try {
    const graph = await client.loadGraph();
    buildGroups(graph);
    buildCards(graph);
    buildEdges(graph);
    await client.refreshStatus();
    requestAnimationFrame(() => { layoutRows(); fitToScreen(); });
    refreshStats();

    const health = await client.health();
    if (!health.has_api_key) {
      const button = el('btn-live');
      button.disabled = true;
      button.title = 'GOOGLE_API_KEY is not set — use Simulate run instead.';
    }
    el('status').textContent =
      `${graph.assets.length} assets · ${graph.groups.length} groups · drag cards, scroll to pan, ⌘/ctrl+scroll to zoom`;
  } catch (err) {
    el('empty').hidden = false;
    el('status').dataset.tone = 'error';
    el('status').textContent = String(err.message || err);
  }
})();

// Re-fit on resize until the user takes manual control of the camera, so the
// diagram never ends up parked off-screen at a stale zoom.
let resizeTimer = null;
window.addEventListener('resize', () => {
  clearTimeout(resizeTimer);
  resizeTimer = setTimeout(() => (userMovedCamera ? applyCamera() : fitToScreen()), 120);
});
