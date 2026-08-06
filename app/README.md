# Asset lineage frontend

A Dagster-style lineage view over the pipeline. Nodes are **artifacts on disk**, not
steps of code, and every badge on a card traces back to a real file you can open.

## Run it

```bash
pip install fastapi uvicorn
python app/server.py
```

Open <http://127.0.0.1:8000>. No build step, no npm — plain HTML/CSS/ES modules.

## What you see

Each card is an asset. Its status is derived from the filesystem, so the view is
truthful before you run anything:

| Card element | Where it comes from |
|---|---|
| `Materialized 48m ago` | `mtime` of the asset's files |
| `Never materialized` | the files do not exist yet |
| `Overdue` | `is_fresh: false` in the freshness report (`age_days > 180`) |
| `Checks ⚠3 ✓2` | the five checks in `run_data_quality_checks` |
| Kind badge (`pandas`, `ChromaDB`, …) | declared per asset in the registry |

Clicking a card opens the real file list with sizes, the individual check results,
and a preview of the artifact's contents.

**Drag a card** to rearrange; group boxes and edges follow. **Drag the background**
to pan, **scroll** to pan, **ctrl/cmd+scroll** or the zoom buttons to zoom, and the
⤢ button to fit.

## Three ways to drive it

| Mode | Needs | Use it for |
|---|---|---|
| **Simulate run** | nothing | Demoing the animation offline. Timings are plausible, values are illustrative — the header says so while it runs. |
| **Materialize all** | `GOOGLE_API_KEY` + network | Really executing the pipeline. Disabled automatically when no key is present. |
| **Replay** | a previous live run | Replaying a real recorded run at speed. |

Every live run records to `data/runs/<run_id>/events.jsonl`, so replay becomes
available once you have run the pipeline for real. Nothing ever writes a synthetic
file into `data/runs/` — anything you can replay actually happened.

## The asset registry is the single source of truth

`src/core/assets.py` defines the graph: assets, their files, their dependencies,
their groups and which stage materializes them. The frontend has **no second copy**
— it fetches `/api/graph` and `/api/assets`.

To add an asset, add one `Asset(...)` entry there and one `ev.asset("key")` call in
the pipeline. Nothing in the frontend needs to change.

### Views

`VIEWS` in the registry names subsets of the graph. `baseline` is the clean-path
story on its own (8 assets); `full` adds the corruption and repair lanes (15).
The frontend requests a view via `/api/graph?view=baseline`; switch it with the
`view` option passed to `PipelineClient`.

### The edge that carries the argument

In the full view, `crossref_records → papers_clean_repaired` is flagged
`emphasis: true`. Recovery re-derives from the preserved raw artifact and never
touches the corrupted dataset — that edge is the thesis of the whole project, and
the layout should keep it unmissable.

## Layout

Columns are computed from **dependency depth**, not stored coordinates, so any
view packs without gaps. Rows come from group order, which keeps each group a
contiguous rectangle. Dragging a card overrides its position for the session.

## Files

```
app/server.py                    FastAPI: API + static hosting
app/static/pipeline-client.js    contract layer — graph, state machine, SSE. No DOM.
app/static/app.js                rendering, layout, drag, pan, zoom
app/static/app.css               styling
app/static/index.html            markup
src/core/assets.py               THE asset registry
src/core/events.py               pipeline instrumentation
```

`pipeline-client.js` touches no DOM, so the rendering layer can be swapped without
touching the state machine.

## HTTP API

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/api/graph?view=baseline` | Graph shape: groups, assets, edges. No filesystem access. |
| `GET` | `/api/assets` | Per-asset status from disk: materialized, mtime, checks, overdue. |
| `GET` | `/api/asset/{key}` | One asset plus file sizes and a content preview. |
| `POST` | `/api/run/{baseline\|corruption}` | Start a live run → `{run_id}`. 409 if one is already running. |
| `GET` | `/api/events/{run_id}` | SSE stream. Late subscribers get the backlog first. |
| `GET` | `/api/runs` | Recorded runs available for replay. |
| `GET` | `/api/replay/{run_id}?speed=4` | SSE replay, same shape plus `replay: true`. |
| `GET` | `/api/artifacts` | Metrics, quality, freshness, corruption log in one call. |
| `POST` | `/api/ask` | `{question}` → an answer per dataset state. |
| `GET` | `/api/health` | `has_api_key` decides whether live runs are offered. |

## Events

```json
{
  "type": "asset:materialized",
  "run_id": "baseline-20250806-101500",
  "lane": "baseline", "node": "index",
  "asset": "papers_baseline_index",
  "t": 6.4
}
```

Types: `run:start`, `run:end`, `run:error`, `stage:start`, `stage:progress`,
`stage:end`, `stage:error`, `asset:materialized`, `asset:checks`, `stream:end`.
`t` is seconds since the run started — replay pacing uses it.

A card enters the `materializing` state when a stage listed in its `produced_by`
starts, and `materialized` when the matching `asset:materialized` lands.

## Instrumentation

```python
with events.lane("baseline"):
    with events.stage("clean", label="Clean & normalize") as ev:
        df = build_clean_dataframe(records, now_utc())
        ev.metric(rows_in=len(records), rows_out=len(df))
        ev.asset("papers_clean")
```

When nothing is subscribed, `emit` does essentially nothing. Running
`python script/run_phase1.py` from a terminal behaves exactly as it did before the
frontend existed — the pipeline never depends on the server.
