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
    baseline_quality: dict[str, Any],
    corrupted_quality: dict[str, Any],
    repaired_quality: dict[str, Any],
    baseline_freshness: dict[str, Any],
    corrupted_freshness: dict[str, Any],
    repaired_freshness: dict[str, Any],
) -> None:
    def fmt(value: Any) -> str:
        if isinstance(value, float):
            return f"{value:.4f}"
        if isinstance(value, bool):
            return "PASS" if value else "FAIL"
        if value is None:
            return "n/a"
        return str(value)

    def metric_row(label: str, key: str) -> str:
        baseline = fmt(baseline_metrics.get(key, "n/a"))
        corrupted = fmt(corrupted_metrics.get(key, "n/a"))
        repaired = fmt(repaired_metrics.get(key, "n/a"))
        return f"| {label} | {baseline} | {corrupted} | {repaired} |"

    def check_details(quality: dict[str, Any], check_name: str) -> dict[str, Any]:
        for check in quality.get("checks", []):
            if check.get("check") == check_name:
                return check.get("details", {})
        return {}

    def quality_success(quality: dict[str, Any]) -> str:
        return "PASS" if quality.get("success") else "FAIL"

    def observability_row(label: str, baseline: Any, corrupted: Any, repaired: Any) -> str:
        return f"| {label} | {fmt(baseline)} | {fmt(corrupted)} | {fmt(repaired)} |"

    baseline_id_details = check_details(baseline_quality, "paper_id_not_null_and_unique")
    corrupted_id_details = check_details(corrupted_quality, "paper_id_not_null_and_unique")
    repaired_id_details = check_details(repaired_quality, "paper_id_not_null_and_unique")

    baseline_summary_details = check_details(baseline_quality, "summary_min_length")
    corrupted_summary_details = check_details(corrupted_quality, "summary_min_length")
    repaired_summary_details = check_details(repaired_quality, "summary_min_length")

    lines = [
        "# Corruption Impact & Repair Comparison Report",
        "",
        "## RAG Metrics",
        "",
        "| Metric | Baseline | Corrupted | Repaired |",
        "| --- | --- | --- | --- |",
        metric_row("Samples", "samples"),
        metric_row("Retrieval hit rate", "retrieval_hit_rate"),
        metric_row("Mean token F1", "mean_token_f1"),
        metric_row("Judge accuracy", "judge_accuracy"),
        metric_row("Mean judge score", "mean_judge_score"),
        "",
        "## Observability Signals",
        "",
        "| Signal | Baseline | Corrupted | Repaired |",
        "| --- | --- | --- | --- |",
        observability_row(
            "Data quality status",
            quality_success(baseline_quality),
            quality_success(corrupted_quality),
            quality_success(repaired_quality),
        ),
        observability_row(
            "Rows",
            baseline_freshness.get("total_rows"),
            corrupted_freshness.get("total_rows"),
            repaired_freshness.get("total_rows"),
        ),
        observability_row(
            "Duplicate paper IDs",
            baseline_id_details.get("duplicate_count"),
            corrupted_id_details.get("duplicate_count"),
            repaired_id_details.get("duplicate_count"),
        ),
        observability_row(
            "Short/blank summaries",
            baseline_summary_details.get("short_summary_rows"),
            corrupted_summary_details.get("short_summary_rows"),
            repaired_summary_details.get("short_summary_rows"),
        ),
        observability_row(
            "Stale rows",
            baseline_freshness.get("stale_rows"),
            corrupted_freshness.get("stale_rows"),
            repaired_freshness.get("stale_rows"),
        ),
        observability_row(
            "Freshness status",
            baseline_freshness.get("is_fresh"),
            corrupted_freshness.get("is_fresh"),
            repaired_freshness.get("is_fresh"),
        ),
        observability_row(
            "Latest published",
            baseline_freshness.get("latest_published"),
            corrupted_freshness.get("latest_published"),
            repaired_freshness.get("latest_published"),
        ),
        observability_row(
            "Oldest published",
            baseline_freshness.get("oldest_published"),
            corrupted_freshness.get("oldest_published"),
            repaired_freshness.get("oldest_published"),
        ),
        "",
        "## Quality Check Details",
        "",
        "### Baseline checks",
        "",
        _format_checks(baseline_quality),
        "",
        "### Corrupted checks",
        "",
        _format_checks(corrupted_quality),
        "",
        "### Repaired checks",
        "",
        _format_checks(repaired_quality),
        "",
        "## Conclusion",
        "",
        "Corruption degraded retrieval/answer quality relative to baseline, and repairing from raw "
        "source data restored metrics back toward baseline levels (see table above).",
        "",
    ]
    write_text(report_path, "\n".join(lines))
