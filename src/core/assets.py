"""The asset graph — the single source of truth for the lineage view.

The shape mirrors the lab's canonical causal chain:

    Crossref API -> Raw Artifacts -> Clean Dataset
                                       |-> Embedding + ChromaDB -> Evaluation Set -> Baseline Evidence -+
                                       |-> Quality + Freshness Checks                                   |
                                       +-> Controlled Corruption -> Corrupted Evidence ----------------+-> Fair Comparison
                    Raw Artifacts ------> Repair from Saved Raw  -> Repaired Evidence -----------------+

An *asset* here is a real artifact on disk, not a step of code. Its status is
derived from the filesystem (does it exist, when was it last written) and from
the quality reports the pipeline already produces, so nothing in the UI is
invented: every badge traces back to a file you can open.

The frontend fetches this over ``/api/graph`` and ``/api/assets``; it does not
keep its own copy.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
import json
from pathlib import Path
from typing import Any, Callable

from core.config import Settings

PathResolver = Callable[[Settings], list[Path]]


@dataclass(frozen=True)
class Asset:
    key: str
    name: str
    group: str
    kind: str
    description: str
    resolve: PathResolver
    #: position on the canonical lab diagram: column = flow stage, row = lane
    col: int
    row: int
    deps: tuple[str, ...] = ()
    #: name of the quality report whose checks belong to this asset
    checks_report: str | None = None
    #: freshness report that decides the Overdue pill
    freshness_report: Callable[[Settings], Path] | None = None


@dataclass(frozen=True)
class Group:
    key: str
    label: str
    description: str = ""
    accent: str = "neutral"


#: One group per phase of the causal chain. Each is a horizontal lane on the
#: diagram, which is how the lab's own figure reads.
GROUPS: tuple[Group, ...] = (
    Group("ingestion", "INGESTION", "Source, raw artifacts, clean dataset", "amber"),
    Group("baseline", "BASELINE", "The clean reference run", "green"),
    Group("observability", "OBSERVABILITY", "Gate on the clean dataset", "blue"),
    Group("corruption", "CORRUPTION", "Damage injected on purpose", "red"),
    Group("repair", "REPAIR", "Recovered from the saved raw", "violet"),
    Group("comparison", "COMPARISON", "Three states, one verdict", "teal"),
)


def _p(*attrs: str) -> PathResolver:
    def resolve(settings: Settings) -> list[Path]:
        return [getattr(settings.paths, attr) for attr in attrs]

    return resolve


def _quality(name: str) -> Callable[[Settings], Path]:
    return lambda s: s.paths.quality_dir / f"{name}_quality.json"


ASSETS: tuple[Asset, ...] = (
    # --- lane 1: ingestion -------------------------------------------------
    Asset(
        key="source_api", name="Crossref API (Source)", group="ingestion", kind="Crossref",
        description="The saved REST response proving what the source actually returned.",
        resolve=_p("raw_api_response"), col=0, row=1,
    ),
    Asset(
        key="raw_artifacts", name="Raw Artifacts", group="ingestion", kind="Crossref",
        description="Parsed PaperRecord list. The recovery point every repair starts from.",
        resolve=_p("raw_records_json"), col=1, row=1, deps=("source_api",),
    ),
    Asset(
        key="clean_dataset", name="Clean Dataset", group="ingestion", kind="pandas",
        description="Deduped and normalized, with text_for_embedding built for retrieval.",
        resolve=_p("clean_csv", "clean_json"), col=2, row=1, deps=("raw_artifacts",),
    ),

    # --- lane 0: baseline --------------------------------------------------
    Asset(
        key="embedding_index", name="Embedding + ChromaDB", group="baseline", kind="ChromaDB",
        description="Gemini embeddings in the papers-baseline collection, cosine distance.",
        resolve=_p("embeddings_json"), col=3, row=0, deps=("clean_dataset",),
    ),
    Asset(
        key="eval_set", name="Evaluation Set + Answers", group="baseline", kind="Gemini",
        description="Generated questions with ground truth, and the answers retrieval produced.",
        resolve=_p("eval_testset", "baseline_answers"), col=4, row=0, deps=("embedding_index",),
    ),
    Asset(
        key="baseline_evidence", name="Baseline Evidence", group="baseline", kind="Markdown",
        description="Hit rate, token F1 and judge scores on clean data — the reference to beat.",
        resolve=_p("baseline_metrics", "baseline_report", "demo_answers"),
        col=5, row=0, deps=("eval_set",),
    ),

    # --- lane 1 (continued): observability ---------------------------------
    Asset(
        key="quality_checks", name="Quality + Freshness Checks", group="observability", kind="pandas",
        description="Five data quality checks plus the freshness report on the clean dataset.",
        resolve=_p("freshness_report"), col=3, row=1, deps=("clean_dataset",),
        checks_report="baseline",
        freshness_report=lambda s: s.paths.freshness_report,
    ),

    # --- lane 2: corruption ------------------------------------------------
    Asset(
        key="controlled_corruption", name="Controlled Corruption", group="corruption", kind="pandas",
        description="Six seeded defects: dropped rows, blanked summaries, noise, cut titles, backdating, duplicates.",
        resolve=_p("corrupted_clean_csv", "corrupted_clean_json", "corruption_log"),
        col=4, row=2, deps=("clean_dataset",),
    ),
    Asset(
        key="corrupted_evidence", name="Corrupted Evidence", group="corruption", kind="Gemini",
        description="Same evaluation set on damaged data, so any drop is attributable to the data.",
        resolve=_p("corrupted_embeddings_json", "corrupted_metrics", "corrupted_answers"),
        col=5, row=2, deps=("controlled_corruption",),
        checks_report="corrupted",
        freshness_report=lambda s: s.paths.quality_dir / "corrupted_freshness_report.json",
    ),

    # --- lane 3: repair ----------------------------------------------------
    Asset(
        key="repair_from_raw", name="Repair from Saved Raw", group="repair", kind="pandas",
        description="Re-derived from Raw Artifacts, never from the corrupted copy.",
        resolve=_p("repaired_clean_csv", "repaired_clean_json"),
        col=4, row=3, deps=("raw_artifacts",),
    ),
    Asset(
        key="repaired_evidence", name="Repaired Evidence", group="repair", kind="Gemini",
        description="Re-measured after recovery; expected to return close to baseline.",
        resolve=_p("repaired_embeddings_json", "repaired_metrics", "repaired_answers"),
        col=5, row=3, deps=("repair_from_raw",),
        checks_report="repaired",
        freshness_report=lambda s: s.paths.quality_dir / "repaired_freshness_report.json",
    ),

    # --- comparison --------------------------------------------------------
    Asset(
        key="fair_comparison", name="Fair Comparison", group="comparison", kind="Markdown",
        description="Baseline vs corrupted vs repaired, measured with one identical test set.",
        resolve=_p("comparison_report"), col=6, row=2,
        deps=("baseline_evidence", "corrupted_evidence", "repaired_evidence"),
    ),
)

ASSETS_BY_KEY = {asset.key: asset for asset in ASSETS}

#: Which asset each lane's ChromaDB stage materializes.
LANE_INDEX_ASSET = {
    "baseline": "embedding_index",
    "corrupted": "corrupted_evidence",
    "repaired": "repaired_evidence",
}

#: Which asset each lane's evaluation stage materializes.
LANE_EVIDENCE_ASSET = {
    "baseline": "baseline_evidence",
    "corrupted": "corrupted_evidence",
    "repaired": "repaired_evidence",
}

#: Which (lane, node) stage produces each asset. Lets the UI put a card into the
#: "materializing" state the moment its stage starts, rather than only when the
#: asset:materialized event lands at the end.
PRODUCED_BY: dict[str, tuple[tuple[str, str], ...]] = {
    "source_api": (("source", "fetch"),),
    "raw_artifacts": (("source", "raw"),),
    "clean_dataset": (("source", "clean"),),
    "embedding_index": (("baseline", "embed"), ("baseline", "index")),
    "quality_checks": (("baseline", "quality"),),
    "eval_set": (("baseline", "testset"), ("baseline", "eval")),
    "baseline_evidence": (("baseline", "eval"), ("baseline", "report")),
    "controlled_corruption": (("corrupted", "corrupt"),),
    "corrupted_evidence": (
        ("corrupted", "embed"), ("corrupted", "index"),
        ("corrupted", "eval"), ("corrupted", "quality"),
    ),
    "repair_from_raw": (("repaired", "repair"),),
    "repaired_evidence": (
        ("repaired", "embed"), ("repaired", "index"),
        ("repaired", "eval"), ("repaired", "quality"),
    ),
    "fair_comparison": (("compare", "compare"),),
}

#: Named subsets of the graph. "full" is the whole causal chain the lab asks for.
VIEWS: dict[str, tuple[str, ...]] = {
    "full": tuple(a.key for a in ASSETS),
    "baseline": (
        "source_api", "raw_artifacts", "clean_dataset",
        "embedding_index", "eval_set", "baseline_evidence",
        "quality_checks",
    ),
}


def edges() -> list[dict[str, Any]]:
    """Dependency edges, derived from each asset's declared deps."""
    result: list[dict[str, Any]] = []
    for asset in ASSETS:
        for parent in asset.deps:
            edge: dict[str, Any] = {"from": parent, "to": asset.key}
            if parent == "raw_artifacts" and asset.key == "repair_from_raw":
                # The argument of the whole lab: recovery re-derives from the
                # preserved raw artifact, bypassing the corrupted lane entirely.
                edge["kind"] = "repair"
                edge["emphasis"] = True
            elif parent == "clean_dataset" and asset.key == "controlled_corruption":
                edge["kind"] = "corrupt"
            result.append(edge)
    return result


def graph(view: str = "full") -> dict[str, Any]:
    """Static shape of the lineage graph, with no filesystem access."""
    visible = set(VIEWS.get(view, VIEWS["full"]))
    included = [a for a in ASSETS if a.key in visible]
    used_groups = {a.group for a in included}

    return {
        "view": view,
        "groups": [
            {"key": g.key, "label": g.label, "description": g.description, "accent": g.accent}
            for g in GROUPS
            if g.key in used_groups
        ],
        "assets": [
            {
                "key": a.key,
                "name": a.name,
                "group": a.group,
                "kind": a.kind,
                "description": a.description,
                "col": a.col,
                "row": a.row,
                "deps": [d for d in a.deps if d in visible],
                "has_checks": a.checks_report is not None,
                "produced_by": [
                    {"lane": lane, "node": node} for lane, node in PRODUCED_BY.get(a.key, ())
                ],
            }
            for a in included
        ],
        "edges": [e for e in edges() if e["from"] in visible and e["to"] in visible],
    }


def _read_json(path: Path) -> Any:
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return None


def status(settings: Settings) -> dict[str, Any]:
    """Live status per asset, read straight off the filesystem."""
    now = datetime.now(UTC)
    result: dict[str, Any] = {}

    for asset in ASSETS:
        paths = asset.resolve(settings)
        present = [p for p in paths if p.exists()]
        materialized_at = max((p.stat().st_mtime for p in present), default=None)

        entry: dict[str, Any] = {
            "key": asset.key,
            "materialized": bool(present),
            "materialized_at": materialized_at,
            "age_seconds": (now.timestamp() - materialized_at) if materialized_at else None,
            "paths": [
                {
                    "path": str(p.relative_to(settings.paths.project_dir)),
                    "exists": p.exists(),
                    "bytes": p.stat().st_size if p.exists() else 0,
                }
                for p in paths
            ],
            "checks": None,
            "overdue": False,
        }

        if asset.checks_report:
            report = _read_json(_quality(asset.checks_report)(settings))
            if report:
                checks = report.get("checks", [])
                entry["checks"] = {
                    "passed": sum(1 for c in checks if c["success"]),
                    "failed": sum(1 for c in checks if not c["success"]),
                    "total": len(checks),
                    "detail": checks,
                }

        if asset.freshness_report:
            freshness = _read_json(asset.freshness_report(settings))
            if freshness:
                entry["overdue"] = not freshness.get("is_fresh", True)
                entry["freshness"] = freshness

        result[asset.key] = entry

    return result
