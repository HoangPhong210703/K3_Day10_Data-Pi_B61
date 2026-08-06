"""Presentation server for the pipeline observability demo.

Serves two things:

* a small JSON/SSE API that streams pipeline execution events, and
* the static frontend in ``app/static``.

Run it with::

    python app/server.py            # http://127.0.0.1:8000

The API contract is documented in ``app/README.md``. The frontend never talks to
anything else, so the presentation layer can be replaced wholesale without
touching this file.
"""

from __future__ import annotations

import json
from pathlib import Path
import queue
import sys
import threading
import time
from typing import Any, Iterator

APP_DIR = Path(__file__).resolve().parent
PROJECT_DIR = APP_DIR.parent
sys.path.insert(0, str(PROJECT_DIR / "src"))

from fastapi import FastAPI, HTTPException, Query  # noqa: E402
from fastapi.responses import FileResponse, StreamingResponse  # noqa: E402
from fastapi.staticfiles import StaticFiles  # noqa: E402
from pydantic import BaseModel  # noqa: E402

from core import assets as asset_registry  # noqa: E402
from core import events  # noqa: E402
from core.config import load_settings  # noqa: E402

STATIC_DIR = APP_DIR / "static"
HEARTBEAT_SECONDS = 15.0
_SENTINEL = object()

app = FastAPI(title="RAG Data Observability - Presentation API")


# --------------------------------------------------------------------------- #
# Run registry
# --------------------------------------------------------------------------- #


class RunRegistry:
    """Tracks in-flight runs and fans their events out to SSE subscribers."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._history: dict[str, list[dict[str, Any]]] = {}
        self._subscribers: dict[str, list[queue.Queue]] = {}
        self._status: dict[str, str] = {}
        self._active: str | None = None

    def start(self, run_id: str) -> None:
        with self._lock:
            self._history[run_id] = []
            self._subscribers.setdefault(run_id, [])
            self._status[run_id] = "running"
            self._active = run_id

    def publish(self, event: dict[str, Any]) -> None:
        run_id = event.get("run_id") or ""
        with self._lock:
            self._history.setdefault(run_id, []).append(event)
            targets = list(self._subscribers.get(run_id, []))
            if event.get("type") in {"run:end", "run:error"}:
                self._status[run_id] = "finished" if event["type"] == "run:end" else "failed"
        for target in targets:
            target.put(event)

    def finish(self, run_id: str) -> None:
        with self._lock:
            self._status.setdefault(run_id, "finished")
            targets = list(self._subscribers.get(run_id, []))
            if self._active == run_id:
                self._active = None
        for target in targets:
            target.put(_SENTINEL)

    def subscribe(self, run_id: str) -> tuple[queue.Queue, list[dict[str, Any]]]:
        channel: queue.Queue = queue.Queue()
        with self._lock:
            backlog = list(self._history.get(run_id, []))
            self._subscribers.setdefault(run_id, []).append(channel)
            already_done = self._status.get(run_id) in {"finished", "failed"}
        if already_done:
            channel.put(_SENTINEL)
        return channel, backlog

    def unsubscribe(self, run_id: str, channel: queue.Queue) -> None:
        with self._lock:
            if channel in self._subscribers.get(run_id, []):
                self._subscribers[run_id].remove(channel)

    def status(self, run_id: str) -> str | None:
        with self._lock:
            return self._status.get(run_id)

    @property
    def active(self) -> str | None:
        with self._lock:
            return self._active


registry = RunRegistry()
_run_lock = threading.Lock()


def _sse(payload: Any) -> str:
    return f"data: {json.dumps(payload, ensure_ascii=True, default=str)}\n\n"


def _launch(pipeline: str) -> str:
    if registry.active:
        raise HTTPException(status_code=409, detail=f"Run {registry.active} is still in progress.")

    if pipeline == "baseline":
        from pipelines import phase1 as module
    elif pipeline == "corruption":
        from pipelines import corruption_flow as module
    else:
        raise HTTPException(status_code=404, detail=f"Unknown pipeline: {pipeline}")

    run_id = events.new_run_id(pipeline)
    registry.start(run_id)

    def worker() -> None:
        sink = registry.publish
        events.subscribe(sink)
        try:
            module.main(run_id=run_id)
        except Exception as exc:  # already emitted as run:error by events.run
            registry.publish(
                {
                    "type": "run:failed",
                    "run_id": run_id,
                    "lane": "source",
                    "t": 0.0,
                    "error": f"{type(exc).__name__}: {exc}",
                }
            )
        finally:
            events.unsubscribe(sink)
            registry.finish(run_id)

    with _run_lock:
        threading.Thread(target=worker, name=f"pipeline-{run_id}", daemon=True).start()
    return run_id


# --------------------------------------------------------------------------- #
# API
# --------------------------------------------------------------------------- #


@app.post("/api/run/{pipeline}")
def start_run(pipeline: str) -> dict[str, str]:
    run_id = _launch(pipeline)
    return {"run_id": run_id, "pipeline": pipeline, "mode": "live"}


@app.get("/api/events/{run_id}")
def stream_events(run_id: str) -> StreamingResponse:
    channel, backlog = registry.subscribe(run_id)

    def generator() -> Iterator[str]:
        try:
            for event in backlog:
                yield _sse(event)
            while True:
                try:
                    item = channel.get(timeout=HEARTBEAT_SECONDS)
                except queue.Empty:
                    yield ": heartbeat\n\n"
                    continue
                if item is _SENTINEL:
                    yield _sse({"type": "stream:end", "run_id": run_id})
                    return
                yield _sse(item)
        finally:
            registry.unsubscribe(run_id, channel)

    return StreamingResponse(generator(), media_type="text/event-stream")


@app.get("/api/runs")
def list_runs() -> dict[str, Any]:
    settings = load_settings()
    runs: list[dict[str, Any]] = []
    runs_dir = settings.paths.runs_dir
    if runs_dir.exists():
        for path in sorted(runs_dir.glob("*/events.jsonl"), reverse=True):
            run_id = path.parent.name
            meta = path.parent / "meta.json"
            entry: dict[str, Any] = {
                "run_id": run_id,
                "size_bytes": path.stat().st_size,
                "recorded_at": path.stat().st_mtime,
            }
            if meta.exists():
                try:
                    entry.update(json.loads(meta.read_text(encoding="utf-8")))
                except json.JSONDecodeError:
                    pass
            runs.append(entry)
    return {"runs": runs, "active": registry.active}


@app.get("/api/replay/{run_id}")
def replay(run_id: str, speed: float = Query(default=4.0, gt=0, le=200)) -> StreamingResponse:
    settings = load_settings()
    path = settings.paths.runs_dir / run_id / "events.jsonl"
    if not path.exists():
        raise HTTPException(status_code=404, detail=f"No recorded run named {run_id}.")

    recorded: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line:
            recorded.append(json.loads(line))

    def generator() -> Iterator[str]:
        clock = 0.0
        for event in recorded:
            target = float(event.get("t") or 0.0)
            delay = max(0.0, (target - clock) / speed)
            if delay:
                time.sleep(min(delay, 2.0))
            clock = target
            yield _sse({**event, "replay": True})
        yield _sse({"type": "stream:end", "run_id": run_id, "replay": True})

    return StreamingResponse(generator(), media_type="text/event-stream")


@app.get("/api/graph")
def graph(view: str = Query(default="baseline")) -> dict[str, Any]:
    """Static shape of the asset lineage graph. No filesystem access."""
    if view not in asset_registry.VIEWS:
        raise HTTPException(status_code=404, detail=f"Unknown view: {view}")
    return asset_registry.graph(view)


@app.get("/api/assets")
def asset_status() -> dict[str, Any]:
    """Per-asset status derived from the filesystem and the quality reports."""
    settings = load_settings()
    return {"assets": asset_registry.status(settings), "now": time.time()}


@app.get("/api/asset/{key}")
def asset_detail(key: str) -> dict[str, Any]:
    """One asset plus a peek at the file it produced."""
    settings = load_settings()
    asset = asset_registry.ASSETS_BY_KEY.get(key)
    if asset is None:
        raise HTTPException(status_code=404, detail=f"Unknown asset: {key}")

    entry = asset_registry.status(settings)[key]
    preview: Any = None
    for path in asset.resolve(settings):
        if path.exists() and path.suffix == ".json":
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                preview = data[:3] if isinstance(data, list) else data
            except json.JSONDecodeError:
                preview = None
            break
        if path.exists() and path.suffix == ".md":
            preview = path.read_text(encoding="utf-8")[:4000]
            break
    return {**entry, "preview": preview}


@app.get("/api/artifacts")
def artifacts(sample_rows: int = Query(default=8, ge=0, le=50)) -> dict[str, Any]:
    """Everything the panels need, in one call. Missing files come back as null."""
    settings = load_settings()
    paths = settings.paths

    def load(path: Path) -> Any:
        if not path.exists():
            return None
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            return None

    def rows(path: Path) -> Any:
        data = load(path)
        return data[:sample_rows] if isinstance(data, list) else None

    metrics = {
        "baseline": load(paths.baseline_metrics),
        "corrupted": load(paths.corrupted_metrics),
        "repaired": load(paths.repaired_metrics),
    }
    quality = {
        "baseline": load(paths.quality_dir / "baseline_quality.json"),
        "corrupted": load(paths.quality_dir / "corrupted_quality.json"),
        "repaired": load(paths.quality_dir / "repaired_quality.json"),
    }
    freshness = {
        "baseline": load(paths.freshness_report),
        "corrupted": load(paths.quality_dir / "corrupted_freshness_report.json"),
        "repaired": load(paths.quality_dir / "repaired_freshness_report.json"),
    }

    return {
        "config": {
            "source_api": settings.source_api,
            "source_query": settings.source_query,
            "source_filter": settings.source_filter,
            "embedding_model": settings.embedding_model,
            "top_k": settings.top_k,
            "max_results": settings.max_results,
            "freshness_threshold_days": settings.freshness_threshold_days,
            "collections": {
                "baseline": settings.baseline_collection_name,
                "corrupted": settings.corrupted_collection_name,
                "repaired": settings.repaired_collection_name,
            },
        },
        "metrics": metrics,
        "quality": quality,
        "freshness": freshness,
        "corruption_log": load(paths.corruption_log),
        "rows": {
            "baseline": rows(paths.clean_json),
            "corrupted": rows(paths.corrupted_clean_json),
            "repaired": rows(paths.repaired_clean_json),
        },
        "has_real_results": any(value is not None for value in metrics.values()),
    }


class AskRequest(BaseModel):
    question: str
    states: list[str] | None = None


@app.post("/api/ask")
def ask(request: AskRequest) -> dict[str, Any]:
    settings = load_settings()
    from retrieval.index import LocalEmbeddingIndex
    from retrieval.qa import answer_question

    manifests = {
        "baseline": settings.paths.embeddings_json,
        "corrupted": settings.paths.corrupted_embeddings_json,
        "repaired": settings.paths.repaired_embeddings_json,
    }
    wanted = request.states or list(manifests)

    results: dict[str, Any] = {}
    for state in wanted:
        manifest = manifests.get(state)
        if manifest is None:
            results[state] = {"error": f"Unknown state: {state}"}
            continue
        if not manifest.exists():
            results[state] = {"error": f"No index for '{state}'. Run the pipeline first."}
            continue
        try:
            index = LocalEmbeddingIndex.load(settings, manifest)
            answer = answer_question(request.question, settings=settings, index=index)
            results[state] = {
                "answer": answer.answer,
                "retrieved_doc_ids": answer.retrieved_doc_ids,
                "retrieved_titles": answer.retrieved_titles,
            }
        except Exception as exc:
            results[state] = {"error": f"{type(exc).__name__}: {exc}"}

    return {"question": request.question, "results": results}


@app.get("/api/health")
def health() -> dict[str, Any]:
    settings = load_settings()
    return {
        "ok": True,
        "active_run": registry.active,
        "has_api_key": bool(settings.google_api_key),
        "live_runs_available": bool(settings.google_api_key),
    }


# --------------------------------------------------------------------------- #
# Static frontend
# --------------------------------------------------------------------------- #


@app.get("/")
def root() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


app.mount("/", StaticFiles(directory=STATIC_DIR, html=True), name="static")


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=8000)
