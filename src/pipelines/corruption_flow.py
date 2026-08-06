from __future__ import annotations

from pathlib import Path

from core import events
from core.config import Settings, load_settings
from core.utils import now_utc, read_json, write_csv, write_json
from evaluation.metrics import evaluate_pipeline
from ingestion.cleaning import build_clean_dataframe
from ingestion.corruption import corrupt_clean_dataframe
from ingestion.crossref import load_raw_records
from observability.quality import build_freshness_report, run_data_quality_checks
from observability.reporting import generate_corruption_report
from retrieval.index import LocalEmbeddingIndex

PIPELINE = "corruption"


def _quality_metrics(quality: dict, freshness: dict) -> dict:
    return {
        "passed": quality["success"],
        "failed_checks": [c["check"] for c in quality["checks"] if not c["success"]],
        "stale_rows": freshness["stale_rows"],
        "is_fresh": freshness["is_fresh"],
    }


def _execute(settings: Settings) -> None:
    if not settings.paths.baseline_metrics.exists():
        raise RuntimeError("Baseline metrics not found. Run script/run_phase1.py before the corruption flow.")

    baseline_metrics = read_json(settings.paths.baseline_metrics)

    with events.lane("source"):
        with events.stage("raw", label="Raw JSON") as ev:
            records = load_raw_records(settings.paths.raw_records_json)
            ev.metric(records=len(records))
            ev.note("The same raw artifact feeds both the corruption and the repair lanes.")

        with events.stage("clean", label="Clean & normalize") as ev:
            clean_df = build_clean_dataframe(records, now_utc())
            ev.metric(rows_in=len(records), rows_out=len(clean_df))
            ev.asset("clean_dataset")

    with events.lane("corrupted"):
        with events.stage("corrupt", label="Inject 6 defects") as ev:
            corrupted_df = corrupt_clean_dataframe(clean_df, settings.paths.corruption_log)
            write_csv(corrupted_df, settings.paths.corrupted_clean_csv)
            write_json(settings.paths.corrupted_clean_json, corrupted_df.to_dict(orient="records"))
            log = read_json(settings.paths.corruption_log)
            ev.metric(
                rows_before=log.get("total_rows_before"),
                rows_after=log.get("total_rows_after"),
                actions={action["type"]: action["count"] for action in log.get("actions", [])},
            )
            ev.asset("controlled_corruption")

        corrupted_index = LocalEmbeddingIndex.build(
            corrupted_df, settings, embeddings_output_path=settings.paths.corrupted_embeddings_json
        )
        corrupted_bundle = evaluate_pipeline(
            settings=settings,
            index=corrupted_index,
            test_set_path=settings.paths.eval_testset,
            metrics_output_path=settings.paths.corrupted_metrics,
            answers_output_path=settings.paths.corrupted_answers,
        )

        with events.stage("quality", label="Quality gate") as ev:
            corrupted_quality = run_data_quality_checks(corrupted_df, settings, report_name="corrupted")
            corrupted_freshness = build_freshness_report(
                corrupted_df, settings, settings.paths.quality_dir / "corrupted_freshness_report.json"
            )
            ev.metric(**_quality_metrics(corrupted_quality, corrupted_freshness))
            ev.checks("corrupted_evidence", corrupted_quality)
            ev.note("Failures here are the expected outcome: the gate is catching the injected defects.")

    with events.lane("repaired"):
        with events.stage("repair", label="Re-clean from raw") as ev:
            repaired_records = load_raw_records(settings.paths.raw_records_json)
            repaired_df = build_clean_dataframe(repaired_records, now_utc())
            write_csv(repaired_df, settings.paths.repaired_clean_csv)
            write_json(settings.paths.repaired_clean_json, repaired_df.to_dict(orient="records"))
            ev.metric(rows_in=len(repaired_records), rows_out=len(repaired_df))
            ev.asset("repair_from_raw")
            ev.note("Rebuilt from the raw artifact, not from the corrupted dataset.")

        repaired_index = LocalEmbeddingIndex.build(
            repaired_df, settings, embeddings_output_path=settings.paths.repaired_embeddings_json
        )
        repaired_bundle = evaluate_pipeline(
            settings=settings,
            index=repaired_index,
            test_set_path=settings.paths.eval_testset,
            metrics_output_path=settings.paths.repaired_metrics,
            answers_output_path=settings.paths.repaired_answers,
        )

        with events.stage("quality", label="Quality gate") as ev:
            repaired_quality = run_data_quality_checks(repaired_df, settings, report_name="repaired")
            repaired_freshness = build_freshness_report(
                repaired_df, settings, settings.paths.quality_dir / "repaired_freshness_report.json"
            )
            ev.metric(**_quality_metrics(repaired_quality, repaired_freshness))
            ev.checks("repaired_evidence", repaired_quality)

    with events.lane("compare"):
        with events.stage("compare", label="Comparison report") as ev:
            generate_corruption_report(
                settings.paths.comparison_report,
                baseline_metrics=baseline_metrics,
                corrupted_metrics=corrupted_bundle.summary,
                repaired_metrics=repaired_bundle.summary,
                corrupted_quality=corrupted_quality,
                repaired_quality=repaired_quality,
                corrupted_freshness=corrupted_freshness,
                repaired_freshness=repaired_freshness,
            )
            ev.metric(
                report=str(settings.paths.comparison_report.name),
                baseline=baseline_metrics,
                corrupted=corrupted_bundle.summary,
                repaired=repaired_bundle.summary,
            )
            ev.asset("fair_comparison")

    print(
        "Corruption flow complete.\n"
        f"Baseline: {baseline_metrics}\n"
        f"Corrupted: {corrupted_bundle.summary}\n"
        f"Repaired: {repaired_bundle.summary}"
    )


def main(run_id: str | None = None, record_to: Path | None = None) -> str:
    settings = load_settings()
    resolved_id = run_id or events.new_run_id(PIPELINE)
    destination = record_to if record_to is not None else settings.paths.runs_dir / resolved_id / "events.jsonl"

    with events.run(resolved_id, PIPELINE, record_to=destination):
        _execute(settings)
    return resolved_id


if __name__ == "__main__":
    main()
