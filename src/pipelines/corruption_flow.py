from __future__ import annotations

from core.config import load_settings
from core.utils import now_utc, read_json, write_csv, write_json
from evaluation.metrics import evaluate_pipeline
from ingestion.cleaning import build_clean_dataframe
from ingestion.corruption import corrupt_clean_dataframe
from ingestion.crossref import load_raw_records
from observability.quality import build_freshness_report, run_data_quality_checks
from observability.reporting import generate_corruption_report
from retrieval.index import LocalEmbeddingIndex


def _step(message: str) -> None:
    print(f"[corruption_flow] {message}", flush=True)


def main() -> None:
    _step("Loading settings...")
    settings = load_settings()

    if not settings.paths.baseline_metrics.exists():
        raise RuntimeError("Baseline metrics not found. Run script/run_phase1.py before the corruption flow.")

    baseline_metrics = read_json(settings.paths.baseline_metrics)
    _step(f"Loaded baseline metrics: {baseline_metrics}")

    _step("Loading raw records and rebuilding clean dataset...")
    records = load_raw_records(settings.paths.raw_records_json)
    clean_df = build_clean_dataframe(records, now_utc())
    _step(f"Clean rows: {len(clean_df)}")

    _step("Running baseline observability checks for comparison...")
    baseline_quality = run_data_quality_checks(clean_df, settings, report_name="baseline")
    baseline_freshness = build_freshness_report(clean_df, settings, settings.paths.freshness_report)

    _step("Corrupting clean dataset...")
    corrupted_df = corrupt_clean_dataframe(clean_df, settings.paths.corruption_log)
    write_csv(corrupted_df, settings.paths.corrupted_clean_csv)
    write_json(settings.paths.corrupted_clean_json, corrupted_df.to_dict(orient="records"))
    _step(f"Corrupted rows: {len(corrupted_df)} -> {settings.paths.corrupted_clean_csv}")

    _step("Building corrupted embedding index...")
    corrupted_index = LocalEmbeddingIndex.build(
        corrupted_df, settings, embeddings_output_path=settings.paths.corrupted_embeddings_json
    )

    _step("Evaluating corrupted dataset (LLM judge calls)...")
    corrupted_bundle = evaluate_pipeline(
        settings=settings,
        index=corrupted_index,
        test_set_path=settings.paths.eval_testset,
        metrics_output_path=settings.paths.corrupted_metrics,
        answers_output_path=settings.paths.corrupted_answers,
    )
    _step(f"Corrupted evaluation: {corrupted_bundle.summary}")

    _step("Running data quality checks on corrupted dataset...")
    corrupted_quality = run_data_quality_checks(corrupted_df, settings, report_name="corrupted")
    _step(f"Corrupted quality success: {corrupted_quality['success']}")

    _step("Building freshness report for corrupted dataset...")
    corrupted_freshness = build_freshness_report(
        corrupted_df, settings, settings.paths.quality_dir / "corrupted_freshness_report.json"
    )
    _step(f"Corrupted freshness: is_fresh={corrupted_freshness['is_fresh']}")

    _step("Repairing dataset from raw source...")
    repaired_records = load_raw_records(settings.paths.raw_records_json)
    repaired_df = build_clean_dataframe(repaired_records, now_utc())
    write_csv(repaired_df, settings.paths.repaired_clean_csv)
    write_json(settings.paths.repaired_clean_json, repaired_df.to_dict(orient="records"))
    _step(f"Repaired rows: {len(repaired_df)} -> {settings.paths.repaired_clean_csv}")

    _step("Building repaired embedding index...")
    repaired_index = LocalEmbeddingIndex.build(
        repaired_df, settings, embeddings_output_path=settings.paths.repaired_embeddings_json
    )

    _step("Evaluating repaired dataset (LLM judge calls)...")
    repaired_bundle = evaluate_pipeline(
        settings=settings,
        index=repaired_index,
        test_set_path=settings.paths.eval_testset,
        metrics_output_path=settings.paths.repaired_metrics,
        answers_output_path=settings.paths.repaired_answers,
    )
    _step(f"Repaired evaluation: {repaired_bundle.summary}")

    _step("Running data quality checks on repaired dataset...")
    repaired_quality = run_data_quality_checks(repaired_df, settings, report_name="repaired")
    _step(f"Repaired quality success: {repaired_quality['success']}")

    _step("Building freshness report for repaired dataset...")
    repaired_freshness = build_freshness_report(
        repaired_df, settings, settings.paths.quality_dir / "repaired_freshness_report.json"
    )
    _step(f"Repaired freshness: is_fresh={repaired_freshness['is_fresh']}")

    _step("Generating comparison report...")
    generate_corruption_report(
        settings.paths.comparison_report,
        baseline_metrics=baseline_metrics,
        corrupted_metrics=corrupted_bundle.summary,
        repaired_metrics=repaired_bundle.summary,
        baseline_quality=baseline_quality,
        corrupted_quality=corrupted_quality,
        repaired_quality=repaired_quality,
        baseline_freshness=baseline_freshness,
        corrupted_freshness=corrupted_freshness,
        repaired_freshness=repaired_freshness,
    )
    _step(f"Report written -> {settings.paths.comparison_report}")

    _step(
        "Corruption flow complete.\n"
        f"Baseline: {baseline_metrics}\n"
        f"Corrupted: {corrupted_bundle.summary}\n"
        f"Repaired: {repaired_bundle.summary}"
    )


if __name__ == "__main__":
    main()
