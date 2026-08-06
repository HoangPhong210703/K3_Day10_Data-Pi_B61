/**
 * pipeline-client.js — contract layer between the pipeline and the lineage UI.
 *
 * The graph shape comes from the backend (`/api/graph`), which reads it from
 * `src/core/assets.py`. There is no second copy of the topology in JS.
 *
 * Nothing in here touches the DOM.
 */

/** Asset card states a renderer must handle. */
export const ASSET_STATES = ['never', 'materializing', 'materialized', 'overdue', 'failed'];

/** Edge states a renderer must handle. */
export const EDGE_STATES = ['idle', 'flowing', 'done'];

const stageKey = (lane, node) => `${lane}::${node}`;

export class PipelineClient {
  constructor({ baseUrl = '', view = 'baseline' } = {}) {
    this.baseUrl = baseUrl;
    this.view = view;
    this.listeners = new Map();
    this.source = null;
    this.mockTimer = null;
    this.runId = null;
    this.mode = null;

    this.graph = { groups: [], assets: [], edges: [] };
    this.assets = new Map();
    this.edges = new Map();
    /** stage "lane::node" -> [assetKey] */
    this.stageOutputs = new Map();
  }

  // -- subscription -------------------------------------------------------

  on(type, handler) {
    if (!this.listeners.has(type)) this.listeners.set(type, new Set());
    this.listeners.get(type).add(handler);
    return () => this.off(type, handler);
  }

  off(type, handler) {
    this.listeners.get(type)?.delete(handler);
  }

  _fire(type, payload) {
    for (const handler of this.listeners.get(type) || []) {
      try {
        handler(payload);
      } catch (err) {
        console.error(`[pipeline-client] listener for "${type}" threw`, err);
      }
    }
  }

  // -- graph --------------------------------------------------------------

  async loadGraph() {
    const response = await fetch(`${this.baseUrl}/api/graph?view=${this.view}`);
    if (!response.ok) throw new Error(`Could not load the asset graph (${response.status}).`);
    this.graph = await response.json();

    this.assets = new Map(
      this.graph.assets.map((a) => [
        a.key,
        { ...a, state: 'never', checks: null, materializedAt: null, message: null, durationMs: null, progress: null },
      ])
    );
    this.edges = new Map(
      this.graph.edges.map((e) => [`${e.from}__${e.to}`, { ...e, id: `${e.from}__${e.to}`, state: 'idle' }])
    );

    this.stageOutputs = new Map();
    this.lastProducer = new Map();
    for (const asset of this.graph.assets) {
      const producers = asset.produced_by || [];
      for (const { lane, node } of producers) {
        const key = stageKey(lane, node);
        if (!this.stageOutputs.has(key)) this.stageOutputs.set(key, []);
        this.stageOutputs.get(key).push(asset.key);
      }
      const last = producers[producers.length - 1];
      if (last) this.lastProducer.set(asset.key, stageKey(last.lane, last.node));
    }

    this._fire('graph', this.graph);
    return this.graph;
  }

  /** Seed card states from what is actually on disk right now. */
  async refreshStatus() {
    let payload;
    try {
      const response = await fetch(`${this.baseUrl}/api/assets`);
      payload = await response.json();
    } catch {
      return;
    }
    for (const [key, entry] of Object.entries(payload.assets || {})) {
      if (!this.assets.has(key)) continue;
      this._setAsset(key, {
        state: entry.materialized ? (entry.overdue ? 'overdue' : 'materialized') : 'never',
        checks: entry.checks
          ? { passed: entry.checks.passed, failed: entry.checks.failed, total: entry.checks.total }
          : null,
        materializedAt: entry.materialized_at ? entry.materialized_at * 1000 : null,
        paths: entry.paths,
        overdue: entry.overdue,
      });
    }
    // Any dependency edge into a materialized asset counts as satisfied.
    for (const edge of this.edges.values()) {
      const target = this.assets.get(edge.to);
      if (target && target.state !== 'never') this._setEdge(edge.id, 'done');
    }
  }

  async assetDetail(key) {
    const response = await fetch(`${this.baseUrl}/api/asset/${key}`);
    return response.json();
  }

  getState() {
    return {
      runId: this.runId,
      mode: this.mode,
      assets: Object.fromEntries(this.assets),
      edges: Object.fromEntries(this.edges),
    };
  }

  reset() {
    this._disconnect();
    this.runId = null;
    this.mode = null;
    for (const key of this.assets.keys()) {
      this._setAsset(key, { state: 'never', checks: null, materializedAt: null, message: null, durationMs: null });
    }
    for (const id of this.edges.keys()) this._setEdge(id, 'idle');
    this._fire('reset', {});
  }

  _setAsset(key, patch) {
    const current = this.assets.get(key);
    if (!current) return;
    const next = { ...current, ...patch };
    this.assets.set(key, next);
    this._fire('asset', next);
  }

  _setEdge(id, state) {
    const current = this.edges.get(id);
    if (!current || current.state === state) return;
    const next = { ...current, state };
    this.edges.set(id, next);
    this._fire('edge', next);
  }

  /** Move an asset out of 'materializing' now that its producer has finished. */
  _settle(key) {
    const asset = this.assets.get(key);
    if (!asset || asset.state !== 'materializing') return;
    const stale = asset.overdue || (asset.failedChecks || []).includes('freshness');
    this._setAsset(key, {
      state: stale ? 'overdue' : 'materialized',
      materializedAt: asset.materializedAt || Date.now(),
      message: null,
      progress: null,
    });
    for (const edge of this.edges.values()) {
      if (edge.to === key) this._setEdge(edge.id, 'done');
    }
  }

  _outputsOf(lane, node) {
    return this.stageOutputs.get(stageKey(lane, node)) || [];
  }

  // -- event handling -----------------------------------------------------

  handleEvent(event) {
    const { type } = event;

    if (type === 'run:start') {
      this.runId = event.run_id;
      this._fire('run', { runId: event.run_id, pipeline: event.pipeline, mode: this.mode, status: 'running' });
      return;
    }

    if (type === 'run:end' || type === 'run:error' || type === 'run:failed') {
      const status = type === 'run:end' ? 'finished' : 'failed';
      if (status === 'finished') {
        for (const key of this.assets.keys()) this._settle(key);
      }
      this._fire('run', { runId: event.run_id, pipeline: event.pipeline, mode: this.mode, status, error: event.error });
      if (status === 'finished' && this.mode !== 'mock') this.refreshStatus();
      return;
    }

    if (type === 'stream:end') {
      this._disconnect();
      return;
    }

    if (type === 'stage:start') {
      for (const key of this._outputsOf(event.lane, event.node)) {
        this._setAsset(key, { state: 'materializing', message: null, progress: null });
        for (const edge of this.edges.values()) {
          if (edge.to === key) this._setEdge(edge.id, 'flowing');
        }
      }
      this._fire('stage', { lane: event.lane, node: event.node, label: event.label, status: 'running' });
      return;
    }

    if (type === 'stage:progress') {
      const progress = event.total ? { done: event.done ?? 0, total: event.total } : null;
      for (const key of this._outputsOf(event.lane, event.node)) {
        this._setAsset(key, { message: event.message ?? null, progress });
      }
      this._fire('stage', { lane: event.lane, node: event.node, message: event.message, status: 'running' });
      return;
    }

    if (type === 'stage:end') {
      // Not every producing stage emits asset:materialized (a quality gate only
      // reports checks), so settle anything whose final producer just finished.
      const finished = stageKey(event.lane, event.node);
      for (const key of this._outputsOf(event.lane, event.node)) {
        if (this.lastProducer.get(key) === finished) this._settle(key);
      }
      this._fire('stage', {
        lane: event.lane, node: event.node, label: event.label,
        status: 'done', durationMs: event.duration_ms,
      });
      return;
    }

    if (type === 'stage:error') {
      for (const key of this._outputsOf(event.lane, event.node)) {
        this._setAsset(key, { state: 'failed', message: event.error });
      }
      this._fire('stage', { lane: event.lane, node: event.node, status: 'failed', error: event.error });
      return;
    }

    if (type === 'asset:materialized') {
      this._setAsset(event.asset, {
        state: 'materialized',
        materializedAt: Date.now(),
        message: null,
        progress: null,
      });
      for (const edge of this.edges.values()) {
        if (edge.to === event.asset) this._setEdge(edge.id, 'done');
      }
      return;
    }

    if (type === 'asset:checks') {
      const current = this.assets.get(event.asset);
      this._setAsset(event.asset, {
        checks: { passed: event.passed, failed: event.failed, total: event.total },
        failedChecks: event.failed_checks || [],
        // a freshness failure is what "overdue" means in this project
        state: (event.failed_checks || []).includes('freshness') ? 'overdue' : current?.state,
      });
    }
  }

  // -- transports ---------------------------------------------------------

  _disconnect() {
    if (this.source) {
      this.source.close();
      this.source = null;
    }
    if (this.mockTimer) {
      clearTimeout(this.mockTimer);
      this.mockTimer = null;
    }
  }

  _connect(url, mode) {
    this._disconnect();
    this.mode = mode;
    const source = new EventSource(url);
    this.source = source;
    source.onmessage = (message) => {
      let payload;
      try {
        payload = JSON.parse(message.data);
      } catch {
        return;
      }
      this.handleEvent(payload);
    };
    source.onerror = () => {
      this._fire('log', { level: 'warn', message: 'Event stream closed.' });
      this._disconnect();
    };
  }

  async runLive(pipeline) {
    this.reset();
    const response = await fetch(`${this.baseUrl}/api/run/${pipeline}`, { method: 'POST' });
    if (!response.ok) {
      const detail = await response.json().catch(() => ({ detail: response.statusText }));
      throw new Error(detail.detail || 'Failed to start the run.');
    }
    const { run_id: runId } = await response.json();
    this.runId = runId;
    this._fire('run', { runId, pipeline, mode: 'live', status: 'starting' });
    this._connect(`${this.baseUrl}/api/events/${runId}`, 'live');
    return runId;
  }

  replay(runId, speed = 4) {
    this.reset();
    this.runId = runId;
    this._fire('run', { runId, pipeline: null, mode: 'replay', status: 'starting' });
    this._connect(`${this.baseUrl}/api/replay/${runId}?speed=${speed}`, 'replay');
    return runId;
  }

  async listRuns() {
    const response = await fetch(`${this.baseUrl}/api/runs`);
    return response.json();
  }

  async health() {
    const response = await fetch(`${this.baseUrl}/api/health`);
    return response.json();
  }

  /**
   * Drive the diagram from a locally generated sequence, so the animation can be
   * demonstrated without an API key. Timings are plausible; the UI must label
   * this mode as simulated.
   */
  mock({ speed = 5 } = {}) {
    this.reset();
    this.mode = 'mock';
    const events = buildMockEvents(this.view);
    this.runId = 'simulated';
    this._fire('run', { runId: this.runId, pipeline: 'baseline', mode: 'mock', status: 'starting' });

    let cursor = 0;
    let clock = 0;
    const step = () => {
      if (cursor >= events.length) {
        this.mockTimer = null;
        return;
      }
      const event = events[cursor++];
      const delay = Math.max(0, ((event.t ?? 0) - clock) * 1000) / speed;
      clock = event.t ?? clock;
      this.mockTimer = setTimeout(() => {
        this.handleEvent(event);
        step();
      }, delay);
    };
    step();
    return this.runId;
  }
}

/**
 * A plausible full run over the whole causal chain, in the exact event shape the
 * backend emits. Durations are realistic; metric values are illustrative only.
 */
export function buildMockEvents() {
  const runId = 'simulated';
  const events = [];
  let t = 0;

  const push = (type, fields) =>
    events.push({ type, run_id: runId, t: Number(t.toFixed(2)), ...fields });

  const stage = (lane, node, label, duration, opts = {}) => {
    push('stage:start', { lane, node, label });
    const ticks = opts.progress || 0;
    for (let i = 1; i <= ticks; i += 1) {
      t += duration / (ticks + 1);
      push('stage:progress', { lane, node, message: `${i}/${ticks}`, done: i, total: ticks });
    }
    t += duration / (ticks + 1);
    for (const key of opts.assets || []) push('asset:materialized', { lane, node, asset: key });
    if (opts.checks) push('asset:checks', { lane, node, ...opts.checks });
    push('stage:end', { lane, node, label, duration_ms: Math.round(duration * 1000), metrics: opts.metrics || {} });
  };

  push('run:start', { lane: 'source', pipeline: 'full' });

  // ingestion
  stage('source', 'fetch', 'Crossref API', 1.8, { assets: ['source_api'], metrics: { records: 24 } });
  stage('source', 'raw', 'Raw Artifacts', 0.4, { assets: ['raw_artifacts'] });
  stage('source', 'clean', 'Clean & normalize', 0.9, { assets: ['clean_dataset'], metrics: { rows_in: 24, rows_out: 24 } });

  // baseline
  stage('baseline', 'embed', 'Embed', 2.4, { progress: 3 });
  stage('baseline', 'index', 'ChromaDB', 0.7, { assets: ['embedding_index'] });
  stage('baseline', 'testset', 'Test set', 0.4, { assets: ['eval_set'], metrics: { questions: 24 } });
  stage('baseline', 'eval', 'Evaluate', 3.6, {
    progress: 6, assets: ['eval_set', 'baseline_evidence'],
    metrics: { retrieval_hit_rate: 1.0, mean_token_f1: 0.82, judge_accuracy: 0.92 },
  });
  stage('baseline', 'quality', 'Quality gate', 0.5, {
    assets: ['quality_checks'],
    checks: { asset: 'quality_checks', passed: 5, failed: 0, total: 5, failed_checks: [] },
  });
  stage('baseline', 'report', 'Report', 0.9, { assets: ['baseline_evidence'] });

  // corruption
  stage('corrupted', 'corrupt', 'Inject 6 defects', 0.6, {
    assets: ['controlled_corruption'],
    metrics: { drop_latest_records: 3, blank_summary: 3, inject_noise: 3, truncate_title: 3, make_stale: 3, add_duplicate_rows: 2 },
  });
  stage('corrupted', 'embed', 'Embed', 2.2, { progress: 3 });
  stage('corrupted', 'index', 'ChromaDB', 0.6, {});
  stage('corrupted', 'eval', 'Evaluate', 3.4, {
    progress: 6, assets: ['corrupted_evidence'],
    metrics: { retrieval_hit_rate: 0.71, mean_token_f1: 0.44, judge_accuracy: 0.54 },
  });
  stage('corrupted', 'quality', 'Quality gate', 0.5, {
    checks: {
      asset: 'corrupted_evidence', passed: 2, failed: 3, total: 5,
      failed_checks: ['paper_id_not_null_and_unique', 'summary_min_length', 'freshness'],
    },
  });

  // repair
  stage('repaired', 'repair', 'Re-clean from raw', 0.8, { assets: ['repair_from_raw'], metrics: { rows_in: 24, rows_out: 24 } });
  stage('repaired', 'embed', 'Embed', 2.2, { progress: 3 });
  stage('repaired', 'index', 'ChromaDB', 0.6, {});
  stage('repaired', 'eval', 'Evaluate', 3.4, {
    progress: 6, assets: ['repaired_evidence'],
    metrics: { retrieval_hit_rate: 1.0, mean_token_f1: 0.81, judge_accuracy: 0.92 },
  });
  stage('repaired', 'quality', 'Quality gate', 0.5, {
    checks: { asset: 'repaired_evidence', passed: 5, failed: 0, total: 5, failed_checks: [] },
  });

  // verdict
  stage('compare', 'compare', 'Fair Comparison', 0.7, { assets: ['fair_comparison'] });

  push('run:end', { lane: 'source', pipeline: 'full' });
  push('stream:end', {});
  return events;
}
