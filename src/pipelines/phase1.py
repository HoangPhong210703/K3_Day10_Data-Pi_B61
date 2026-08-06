from __future__ import annotations

from core.config import load_settings
from core.utils import now_utc, write_csv, write_json
from evaluation.metrics import evaluate_pipeline
from evaluation.testset import build_test_set
from ingestion.cleaning import build_clean_dataframe
from ingestion.crossref import fetch_source_records, load_raw_records
from observability.quality import build_freshness_report, run_data_quality_checks
from observability.reporting import generate_phase1_report
from retrieval.agent import build_agent, run_agent_question
from retrieval.index import LocalEmbeddingIndex


def _step(message: str) -> None:
    print(f"[phase1] {message}", flush=True)


def main() -> None:
    _step("Loading settings...")
    settings = load_settings()

    if settings.refresh_source or not settings.paths.raw_records_json.exists():
        _step("Fetching raw records from Crossref API...")
        records = fetch_source_records(settings)
    else:
        _step("Loading cached raw records...")
        records = load_raw_records(settings.paths.raw_records_json)
    _step(f"Raw records ready: {len(records)}")

    _step("Cleaning data...")
    df = build_clean_dataframe(records, now_utc())
    write_csv(df, settings.paths.clean_csv)
    write_json(settings.paths.clean_json, df.to_dict(orient="records"))
    _step(f"Clean rows: {len(df)} -> {settings.paths.clean_csv}")

    _step("Building embedding index (Gemini embeddings + ChromaDB)...")
    index = LocalEmbeddingIndex.build(df, settings, embeddings_output_path=settings.paths.embeddings_json)
    _step(f"Index built -> {settings.paths.embeddings_json}")

    if settings.refresh_test_set or not settings.paths.eval_testset.exists():
        _step("Building evaluation test set...")
        build_test_set(df, settings.paths.eval_testset)
    else:
        _step("Using cached evaluation test set.")

    _step("Evaluating pipeline (LLM judge calls)...")
    bundle = evaluate_pipeline(
        settings=settings,
        index=index,
        test_set_path=settings.paths.eval_testset,
        metrics_output_path=settings.paths.baseline_metrics,
        answers_output_path=settings.paths.baseline_answers,
    )
    _step(f"Evaluation done: {bundle.summary}")

    _step("Running data quality checks...")
    quality = run_data_quality_checks(df, settings, report_name="baseline")
    _step(f"Quality check success: {quality['success']}")

    _step("Building freshness report...")
    freshness = build_freshness_report(df, settings, settings.paths.freshness_report)
    _step(f"Freshness: is_fresh={freshness['is_fresh']}, stale_rows={freshness['stale_rows']}")

    _step("Generating phase 1 markdown report...")
    source_summary = {
        "source_api": settings.source_api,
        "source_query": settings.source_query,
        "source_filter": settings.source_filter,
        "raw_count": len(records),
        "clean_count": len(df),
    }
    generate_phase1_report(
        settings.paths.baseline_report,
        source_summary=source_summary,
        metrics=bundle.summary,
        quality=quality,
        freshness=freshness,
    )
    _step(f"Report written -> {settings.paths.baseline_report}")

    _step("Running demo agent on sample questions...")
    demo_agent = build_agent(settings=settings, index=index)
    demo_questions = [item["question"] for item in bundle.answers[:2]]
    demo_answers = [
        {"question": question, "answer": run_agent_question(demo_agent, question)}
        for question in demo_questions
    ]
    write_json(settings.paths.demo_answers, demo_answers)
    _step(f"Demo answers written -> {settings.paths.demo_answers}")

    _step(f"Baseline pipeline complete. Rows: {len(df)}. Metrics: {bundle.summary}")


if __name__ == "__main__":
    main()
