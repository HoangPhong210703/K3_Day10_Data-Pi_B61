from __future__ import annotations

from pathlib import Path

from core import events
from core.config import Settings, load_settings
from core.utils import now_utc, read_json, write_csv, write_json
from evaluation.metrics import evaluate_pipeline
from evaluation.testset import build_test_set
from ingestion.cleaning import build_clean_dataframe
from ingestion.crossref import fetch_source_records, load_raw_records
from observability.quality import build_freshness_report, run_data_quality_checks
from observability.reporting import generate_phase1_report
from retrieval.agent import build_agent, run_agent_question
from retrieval.index import LocalEmbeddingIndex

PIPELINE = "baseline"


def _execute(settings: Settings) -> None:
    with events.lane("source"):
        with events.stage("fetch", label="Crossref API") as ev:
            ev.metric(query=settings.source_query, filter=settings.source_filter, rows=settings.max_results)
            if settings.refresh_source or not settings.paths.raw_records_json.exists():
                records = fetch_source_records(settings)
                ev.note("Fetched from the live Crossref REST API.")
            else:
                records = load_raw_records(settings.paths.raw_records_json)
                ev.note("Reused the cached raw records. Set REFRESH_SOURCE=1 to refetch.")
            ev.metric(records=len(records))
            ev.asset("source_api")

        with events.stage("raw", label="Raw Artifacts") as ev:
            ev.metric(
                records=len(records),
                api_response=str(settings.paths.raw_api_response.name),
                parsed_records=str(settings.paths.raw_records_json.name),
            )
            ev.asset("raw_artifacts")
            ev.note("Raw artifacts are what make the later repair possible.")

        with events.stage("clean", label="Clean & normalize") as ev:
            df = build_clean_dataframe(records, now_utc())
            write_csv(df, settings.paths.clean_csv)
            write_json(settings.paths.clean_json, df.to_dict(orient="records"))
            ev.metric(rows_in=len(records), rows_out=len(df), dropped=len(records) - len(df))
            ev.asset("clean_dataset")

    with events.lane(PIPELINE):
        index = LocalEmbeddingIndex.build(df, settings, embeddings_output_path=settings.paths.embeddings_json)

        with events.stage("testset", label="Test set") as ev:
            if settings.refresh_test_set or not settings.paths.eval_testset.exists():
                test_set = build_test_set(df, settings.paths.eval_testset)
                ev.note("Generated a fresh test set.")
            else:
                test_set = read_json(settings.paths.eval_testset)
                ev.note("Reused the existing test set. Set REFRESH_TEST_SET=1 to regenerate.")
            ev.metric(questions=len(test_set))
            ev.asset("eval_set")

        bundle = evaluate_pipeline(
            settings=settings,
            index=index,
            test_set_path=settings.paths.eval_testset,
            metrics_output_path=settings.paths.baseline_metrics,
            answers_output_path=settings.paths.baseline_answers,
        )

        with events.stage("quality", label="Quality gate") as ev:
            quality = run_data_quality_checks(df, settings, report_name="baseline")
            freshness = build_freshness_report(df, settings, settings.paths.freshness_report)
            ev.metric(
                passed=quality["success"],
                failed_checks=[c["check"] for c in quality["checks"] if not c["success"]],
                stale_rows=freshness["stale_rows"],
                is_fresh=freshness["is_fresh"],
            )
            ev.asset("quality_checks")
            ev.checks("quality_checks", quality)

        with events.stage("report", label="Report") as ev:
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
            ev.metric(report=str(settings.paths.baseline_report.name))
            ev.asset("baseline_evidence")

            demo_agent = build_agent(settings=settings, index=index)
            demo_questions = [item["question"] for item in bundle.answers[:2]]
            demo_answers = [
                {"question": question, "answer": run_agent_question(demo_agent, question)}
                for question in demo_questions
            ]
            write_json(settings.paths.demo_answers, demo_answers)
            ev.metric(agent_demo_questions=len(demo_answers))

    print(f"Baseline pipeline complete. Rows: {len(df)}. Metrics: {bundle.summary}")


def main(run_id: str | None = None, record_to: Path | None = None) -> str:
    settings = load_settings()
    resolved_id = run_id or events.new_run_id(PIPELINE)
    destination = record_to if record_to is not None else settings.paths.runs_dir / resolved_id / "events.jsonl"

    with events.run(resolved_id, PIPELINE, record_to=destination):
        _execute(settings)
    return resolved_id


if __name__ == "__main__":
    main()
