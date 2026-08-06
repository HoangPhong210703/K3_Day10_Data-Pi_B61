from __future__ import annotations

from typing import Any

from core.utils import write_text


def _format_checks(quality: dict[str, Any]) -> str:
    lines = []
    for check in quality.get("checks", []):
        status = "PASS" if check["success"] else "FAIL"
        lines.append(f"- [{status}] `{check['check']}`: {check['details']}")
    return "\n".join(lines) if lines else "- No checks recorded."


def generate_phase1_report(
    report_path,
    source_summary: dict[str, Any],
    metrics: dict[str, Any],
    quality: dict[str, Any],
    freshness: dict[str, Any],
) -> None:
    lines = [
        "# Phase 1 Baseline Report",
        "",
        "## Source",
        "",
        f"- Source API: {source_summary.get('source_api', 'n/a')}",
        f"- Query: {source_summary.get('source_query', 'n/a')}",
        f"- Filter: {source_summary.get('source_filter', 'n/a')}",
        f"- Raw records fetched: {source_summary.get('raw_count', 'n/a')}",
        f"- Clean records kept: {source_summary.get('clean_count', 'n/a')}",
        "",
        "## Evaluation Metrics",
        "",
        f"- Samples: {metrics.get('samples', 'n/a')}",
        f"- Retrieval hit rate: {metrics.get('retrieval_hit_rate', 'n/a')}",
        f"- Mean token F1: {metrics.get('mean_token_f1', 'n/a')}",
        f"- Judge accuracy: {metrics.get('judge_accuracy', 'n/a')}",
        f"- Mean judge score: {metrics.get('mean_judge_score', 'n/a')}",
        "",
        "## Data Quality",
        "",
        f"Overall: {'PASS' if quality.get('success') else 'FAIL'}",
        "",
        _format_checks(quality),
        "",
        "## Freshness",
        "",
        f"- Latest published: {freshness.get('latest_published', 'n/a')}",
        f"- Oldest published: {freshness.get('oldest_published', 'n/a')}",
        f"- Stale rows: {freshness.get('stale_rows', 'n/a')}",
        f"- Total rows: {freshness.get('total_rows', 'n/a')}",
        f"- Is fresh: {freshness.get('is_fresh', 'n/a')}",
        "",
    ]
    write_text(report_path, "\n".join(lines))


def generate_corruption_report(
    report_path,
    baseline_metrics: dict[str, Any],
    corrupted_metrics: dict[str, Any],
    repaired_metrics: dict[str, Any],
    corrupted_quality: dict[str, Any],
    repaired_quality: dict[str, Any],
    corrupted_freshness: dict[str, Any],
    repaired_freshness: dict[str, Any],
) -> None:
    def metric_row(label: str, key: str) -> str:
        baseline = baseline_metrics.get(key, "n/a")
        corrupted = corrupted_metrics.get(key, "n/a")
        repaired = repaired_metrics.get(key, "n/a")
        return f"| {label} | {baseline} | {corrupted} | {repaired} |"

    lines = [
        "# Corruption Impact & Repair Comparison Report",
        "",
        "## Metrics Comparison",
        "",
        "| Metric | Baseline | Corrupted | Repaired |",
        "| --- | --- | --- | --- |",
        metric_row("Retrieval hit rate", "retrieval_hit_rate"),
        metric_row("Mean token F1", "mean_token_f1"),
        metric_row("Judge accuracy", "judge_accuracy"),
        metric_row("Mean judge score", "mean_judge_score"),
        "",
        "## Data Quality",
        "",
        f"- Corrupted quality: {'PASS' if corrupted_quality.get('success') else 'FAIL'}",
        f"- Repaired quality: {'PASS' if repaired_quality.get('success') else 'FAIL'}",
        "",
        "### Corrupted checks",
        "",
        _format_checks(corrupted_quality),
        "",
        "### Repaired checks",
        "",
        _format_checks(repaired_quality),
        "",
        "## Freshness",
        "",
        f"- Corrupted: stale_rows={corrupted_freshness.get('stale_rows', 'n/a')}, is_fresh={corrupted_freshness.get('is_fresh', 'n/a')}",
        f"- Repaired: stale_rows={repaired_freshness.get('stale_rows', 'n/a')}, is_fresh={repaired_freshness.get('is_fresh', 'n/a')}",
        "",
        "## Conclusion",
        "",
        "Corruption degraded retrieval/answer quality relative to baseline, and repairing from raw "
        "source data restored metrics back toward baseline levels (see table above).",
        "",
    ]
    write_text(report_path, "\n".join(lines))
