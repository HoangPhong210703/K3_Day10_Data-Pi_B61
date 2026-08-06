"""Lightweight pipeline instrumentation.

The pipeline stays fully usable without a frontend: when nothing is subscribed,
``emit`` is a no-op beyond building a small dict, so ``script/run_phase1.py``
behaves exactly as it did before.

Two sinks are used in practice:

* :class:`JsonlRecorder` writes every event to ``data/runs/<run_id>/events.jsonl``
  so a run can be replayed later without network or API keys.
* the web server subscribes a queue-push callable to stream events over SSE.
"""

from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from datetime import UTC, datetime
import json
import os
from pathlib import Path
import threading
import time
from typing import Any, Callable, Iterator

Subscriber = Callable[[dict[str, Any]], None]

_subscribers: list[Subscriber] = []
_lock = threading.Lock()

_current_lane: ContextVar[str] = ContextVar("pipeline_lane", default="source")
_current_run: ContextVar[str] = ContextVar("pipeline_run", default="")
_run_started_at: ContextVar[float] = ContextVar("pipeline_run_started", default=0.0)


def _echo(message: str) -> None:
    """Progress for whoever is watching the terminal.

    The pipeline is slow (embedding + judge calls), so a run with no output looks
    hung. Emitting from one place here means every stage gets terminal feedback
    without the pipelines carrying print statements of their own.
    Set PIPELINE_QUIET=1 to silence it.
    """
    if os.getenv("PIPELINE_QUIET", "").lower() not in {"1", "true", "yes"}:
        print(message, flush=True)


def subscribe(callback: Subscriber) -> Subscriber:
    with _lock:
        _subscribers.append(callback)
    return callback


def unsubscribe(callback: Subscriber) -> None:
    with _lock:
        if callback in _subscribers:
            _subscribers.remove(callback)


def emit(event_type: str, **fields: Any) -> dict[str, Any]:
    started = _run_started_at.get()
    event: dict[str, Any] = {
        "type": event_type,
        "run_id": _current_run.get(),
        "lane": fields.pop("lane", None) or _current_lane.get(),
        "ts": datetime.now(UTC).isoformat(),
        "t": round(time.monotonic() - started, 3) if started else 0.0,
    }
    event.update(fields)

    with _lock:
        targets = list(_subscribers)
    for callback in targets:
        try:
            callback(event)
        except Exception:  # a broken sink must never break the pipeline
            pass
    return event


class JsonlRecorder:
    """Append every event to a JSONL file so the run can be replayed."""

    def __init__(self, path: Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._handle = self.path.open("a", encoding="utf-8")
        self._write_lock = threading.Lock()

    def __call__(self, event: dict[str, Any]) -> None:
        with self._write_lock:
            self._handle.write(json.dumps(event, ensure_ascii=True, default=str) + "\n")
            self._handle.flush()

    def close(self) -> None:
        with self._write_lock:
            self._handle.close()


@dataclass
class StageHandle:
    """Collects metrics that a stage wants to publish to the diagram."""

    node: str
    lane: str
    metrics: dict[str, Any] = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)
    assets: list[str] = field(default_factory=list)

    def metric(self, **values: Any) -> None:
        self.metrics.update(values)

    def note(self, message: str) -> None:
        self.notes.append(message)

    def progress(self, message: str, **values: Any) -> None:
        _echo(f"  [{self.lane}] {message}")
        emit("stage:progress", lane=self.lane, node=self.node, message=message, **values)

    def asset(self, *keys: str, **details: Any) -> None:
        """Declare that this stage has just materialized one or more assets."""
        self.assets.extend(keys)
        for key in keys:
            emit("asset:materialized", lane=self.lane, node=self.node, asset=key, **details)

    def checks(self, asset_key: str, report: dict[str, Any]) -> None:
        """Attach a quality report's results to an asset."""
        results = report.get("checks", [])
        emit(
            "asset:checks",
            lane=self.lane,
            node=self.node,
            asset=asset_key,
            passed=sum(1 for c in results if c["success"]),
            failed=sum(1 for c in results if not c["success"]),
            total=len(results),
            failed_checks=[c["check"] for c in results if not c["success"]],
        )


@contextmanager
def lane(name: str) -> Iterator[str]:
    token = _current_lane.set(name)
    try:
        yield name
    finally:
        _current_lane.reset(token)


@contextmanager
def stage(node: str, label: str = "", lane_name: str | None = None) -> Iterator[StageHandle]:
    active_lane = lane_name or _current_lane.get()
    handle = StageHandle(node=node, lane=active_lane)
    _echo(f"[{active_lane}] {label or node}...")
    emit("stage:start", lane=active_lane, node=node, label=label or node)
    started = time.monotonic()
    try:
        yield handle
    except Exception as exc:
        _echo(f"[{active_lane}] {label or node} FAILED: {type(exc).__name__}: {exc}")
        emit(
            "stage:error",
            lane=active_lane,
            node=node,
            label=label or node,
            duration_ms=round((time.monotonic() - started) * 1000),
            error=f"{type(exc).__name__}: {exc}",
        )
        raise
    duration_ms = round((time.monotonic() - started) * 1000)
    summary = ", ".join(f"{k}={v}" for k, v in handle.metrics.items() if not isinstance(v, (dict, list)))
    _echo(f"[{active_lane}] {label or node} done in {duration_ms} ms{' | ' + summary if summary else ''}")
    emit(
        "stage:end",
        lane=active_lane,
        node=node,
        label=label or node,
        duration_ms=duration_ms,
        metrics=handle.metrics,
        notes=handle.notes,
        assets=handle.assets,
    )


@contextmanager
def run(run_id: str, pipeline: str, record_to: Path | None = None) -> Iterator[str]:
    """Wrap a whole pipeline execution."""
    recorder = JsonlRecorder(record_to) if record_to else None
    if recorder:
        subscribe(recorder)

    run_token = _current_run.set(run_id)
    clock_token = _run_started_at.set(time.monotonic())
    _echo(f"=== {pipeline} run {run_id} ===")
    emit("run:start", lane="source", pipeline=pipeline)
    try:
        yield run_id
    except Exception as exc:
        emit("run:error", lane="source", pipeline=pipeline, error=f"{type(exc).__name__}: {exc}")
        raise
    else:
        _echo(f"=== {pipeline} run {run_id} complete ===")
        emit("run:end", lane="source", pipeline=pipeline)
    finally:
        _current_run.reset(run_token)
        _run_started_at.reset(clock_token)
        if recorder:
            unsubscribe(recorder)
            recorder.close()


def new_run_id(prefix: str) -> str:
    return f"{prefix}-{datetime.now(UTC).strftime('%Y%m%d-%H%M%S')}"
