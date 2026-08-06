# Design brief — prompt for the frontend

> **Superseded.** The frontend was built in-house and the diagram model changed
> from *execution-centric* (nodes = pipeline stages) to *asset-centric*
> (nodes = real artifacts on disk, in the style of Dagster's asset lineage).
> The brief below still describes the old stage model, so do not hand it to a
> designer as-is. See `app/README.md` for the model that is actually implemented.
> Keep this file only as a record of the requirements that shaped it.

Copy everything below the line into a fresh Claude session.

---

## Role

You are designing and building the presentation frontend for an academic data-engineering
lab project. I need a single, self-contained, visually striking web page. Design quality
matters here as much as correctness — this is shown on a projector to a class and a grader.

## What the project is

A **data pipeline with data observability** for a RAG question-answering system over
academic papers fetched from the Crossref API. The point of the project is not "the chatbot
answers questions" — it is to prove a causal chain:

```
source data quality
  -> retrieval quality
  -> RAG answer quality
  -> failures caught by quality checks
  -> recovery from raw data
  -> recovery measured by metrics
```

The pipeline deliberately corrupts its own clean dataset, measures the damage with the same
evaluation set, then repairs by re-deriving everything **from the preserved raw API
response**, and re-measures. Three dataset states exist side by side, each with its own
ChromaDB collection: `papers-baseline`, `papers-corrupted`, `papers-repaired`.

## What I want you to build

A single page, `app/static/index.html`, plus `app.css` and `app.js` next to it. Its centre
of gravity is an **interactive pipeline diagram that lights up stage by stage as the
pipeline actually executes**, driven by a live event stream.

### Hard constraints

- **Vanilla HTML + CSS + JS only.** No React, no build step, no bundler, no npm.
- **No external network requests of any kind.** No CDN scripts, no external stylesheets, no
  Google Fonts, no remote images. Everything inlined or system fonts. The page must work
  fully offline.
- **Hand-authored inline SVG** for the diagram. Do not pull in a graph library. The graph is
  a fixed 20-node layout — auto-layout would actively hurt, because the exact shape of the
  edges is the argument the diagram is making.
- All UI copy in **English**. Metric and artifact names must match the backend identifiers
  exactly (`retrieval_hit_rate`, not "Retrieval Hit Rate (%)").
- Must render well on a projector: legible at 1920x1080 from the back of a room, and still
  usable on a laptop at 1440px. Support both light and dark colour schemes via
  `prefers-color-scheme`; dark is the primary target since it makes the glow effects read.
- Horizontal page scroll is not acceptable. The diagram itself may scroll inside its own
  container.

## The diagram — this is the centrepiece

Three lanes that share a common head and converge on a single tail.

```
        ┌─ fetch ── raw ── clean ─┐
        │            │            │
BASELINE│            │            └─> embed → index → testset → eval → quality ✓ → report
        │            │
CORRUPTED            └────────────────> corrupt → embed → index → eval ↓ → quality ✗
        │            │
        │            │   ⚠ the repair arrow leaves `raw`, NOT `corrupt`
REPAIRED└────────────┴────────────────> repair → embed → index → eval ↑ → quality ✓
                                                                              │
                                                    compare <─────────────────┘
```

**The single most important visual detail:** the repair lane's arrow originates at the
`raw` node and loops back down, deliberately bypassing the corrupted lane entirely. That
arrow *is* the thesis of the whole project — preserved raw artifacts are what make recovery
possible. Draw it so it is impossible to miss: give it a distinct routing, and let it read
as clearly separate from the corrupted path. Everything else in the layout should serve
making that one arrow obvious.

### Node identity

Every node has a DOM id of `${lane}-${node}`. Lanes and their nodes:

| lane | nodes (in order) |
|---|---|
| `source` | `fetch`, `raw`, `clean` |
| `baseline` | `embed`, `index`, `testset`, `eval`, `quality`, `report` |
| `corrupted` | `corrupt`, `embed`, `index`, `eval`, `quality` |
| `repaired` | `repair`, `embed`, `index`, `eval`, `quality` |
| `compare` | `compare` |

Suggested display labels: `fetch` = "Crossref API", `raw` = "Raw JSON", `clean` = "Clean &
normalize", `embed` = "Embed", `index` = "ChromaDB", `testset` = "Test set", `eval` =
"Evaluate", `quality` = "Quality gate", `report` = "Report", `corrupt` = "Inject 6 defects",
`repair` = "Re-clean from raw", `compare` = "Comparison report".

### Node states

| state | treatment |
|---|---|
| `idle` | dim, low opacity, thin border — clearly "not yet" |
| `running` | **pulsing green glow**, animated, plus a travelling pulse along the incoming edge |
| `done` | solid green, check mark, and the stage's real numbers shown inline (e.g. `24 → 21 rows`, `412 ms`) |
| `failed` | red, for a stage that threw |
| `gate-fail` | red but *expected* — the corrupted lane's `quality` node. Distinguish it from `failed`: this is the system working correctly, not an error. |

Green glow: animate `filter: drop-shadow(...)` — it composites far more smoothly than
animating an SVG `<filter>` primitive. Keep the running animation to a 1.2s-ish loop.

Edge flow animation: move a small `<circle>` along the edge `<path>`. `offset-path` +
`offset-distance` on a CSS keyframe is the cleanest approach. Only animate the currently
active edge — never all of them at once.

Respect `prefers-reduced-motion`: fall back to instant state changes, no pulsing, no
travelling dots.

### Interaction

- Clicking a node opens a side panel showing that stage's real payload: duration, the
  metrics it emitted, and any notes.
- Hovering highlights the node's incoming and outgoing edges.
- The diagram must be readable as a static picture too, before any run has happened.

## The event stream that drives it

`GET /api/events/{run_id}` is a Server-Sent Events endpoint. `GET /api/replay/{run_id}`
emits the identical event shape, replayed from a recorded file at accelerated speed. Design
the frontend so it cannot tell the difference between the two.

Every event:

```json
{
  "type": "stage:start",
  "run_id": "baseline-20250806-101500",
  "lane": "baseline",
  "node": "embed",
  "ts": "2025-08-06T10:15:03.412000+00:00",
  "t": 3.412,
  "label": "Embed"
}
```

`t` is seconds elapsed since the run started — use it for replay pacing.

Event types:

- `run:start` / `run:end` — carries `pipeline`, either `"baseline"` or `"corruption"`
- `run:error` — carries `error`
- `stage:start` — `lane`, `node`, `label`
- `stage:progress` — `lane`, `node`, `message`, plus arbitrary extra fields
- `stage:end` — adds `duration_ms`, `metrics` (a flat object), `notes` (array of strings)
- `stage:error` — adds `duration_ms`, `error`

Two pipelines can be triggered. `POST /api/run/baseline` lights the `source` and `baseline`
lanes. `POST /api/run/corruption` lights `source`, then `corrupted`, then `repaired`, then
`compare`. Both return `{"run_id": "..."}`.

## The four panels around the diagram

**1. Metrics comparison.** Four metrics, three dataset states each:
`retrieval_hit_rate`, `mean_token_f1`, `judge_accuracy` (all 0..1) and `mean_judge_score`
(1..5). Bars should animate in at the moment the corresponding lane's `eval` node
completes. The intended read is a V shape: high at baseline, down at corrupted, back up at
repaired. Design it so that shape is instantly obvious.

**2. Quality gate grid.** Five checks against three states. The checks, by exact name:
`row_count_positive`, `paper_id_not_null_and_unique`, `title_not_null`,
`summary_min_length`, `freshness`. The red cells in the corrupted column are the emotional
peak of the whole demo — that is the pipeline catching its own bad data before a user ever
sees a wrong answer. Give that moment weight.

Each check result looks like:

```json
{"check": "summary_min_length", "success": false,
 "details": {"min_chars": 20, "short_summary_rows": 3}}
```

**3. Data inspector.** A table of sample rows with the corrupted version diffed against
baseline, highlighting exactly what was damaged. The six injected defect types are:
`drop_latest_records`, `blank_summary`, `inject_noise`, `truncate_title` (cut to 12
characters), `make_stale` (publication date shifted back 400 days), `add_duplicate_rows`.
Row fields available: `paper_id` (a DOI), `title`, `summary`, `summary_chars`,
`authors_joined`, `categories_joined`, `published`, `age_days`.

**4. Live Q&A.** One question box, three answers side by side — the same question asked
against the baseline, corrupted and repaired collections via `POST /api/ask`. This is the
most persuasive panel in the room: identical question, visibly degraded answer on dirty
data. Give it room to breathe.

## Controls

A header bar with: `Run baseline`, `Run corruption + repair`, `Replay recorded run`, a
replay speed control, and a reset. Show clearly which mode is active — a live run and a
replay must be visually distinguishable, because honesty about which one is on screen
matters when a grader is watching.

## Numbers you can use while designing

The real dataset is 24 papers and 24 generated test questions. Retrieval is top-k = 4,
freshness threshold is 180 days, embeddings are Gemini `models/text-embedding-004`.

I do **not** yet have real metric values — the pipeline has not been run end to end. So
treat any specific numbers you invent as placeholder scaffolding only, and make it easy to
swap them for real artifact values later. Do not bake fabricated results into the page in a
way that would read as genuine measured output. If the page is showing placeholder data, it
must say so on screen.

## What I do not want

- No gratuitous animation on anything that is not the pipeline flow.
- No dashboard-template look — no fake sparklines, no filler KPI cards, no decorative
  gradients that mean nothing.
- No emoji as UI iconography.
- Do not restructure the lane/node model above; the backend already emits exactly those ids.

## Deliverable

The three files, working against the event contract above, with a small mock event
generator I can run without a backend so the diagram can be demonstrated standalone. Walk
me through your layout and colour decisions before you write the CSS.
