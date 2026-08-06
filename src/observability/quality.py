from __future__ import annotations

from typing import Any

import pandas as pd

from core.config import Settings
from core.utils import write_json

_MIN_SUMMARY_CHARS = 20


def run_data_quality_checks(df: pd.DataFrame, settings: Settings, report_name: str) -> dict[str, Any]:
    checks: list[dict[str, Any]] = []

    row_count = len(df)
    checks.append(
        {
            "check": "row_count_positive",
            "success": row_count > 0,
            "details": {"row_count": row_count},
        }
    )

    paper_id_not_null = bool(df["paper_id"].notna().all()) if row_count else False
    paper_id_unique = bool(df["paper_id"].is_unique) if row_count else False
    checks.append(
        {
            "check": "paper_id_not_null_and_unique",
            "success": paper_id_not_null and paper_id_unique,
            "details": {
                "not_null": paper_id_not_null,
                "unique": paper_id_unique,
                "duplicate_count": int(row_count - df["paper_id"].nunique()) if row_count else 0,
            },
        }
    )

    title_not_null = bool((df["title"].notna() & (df["title"].str.strip() != "")).all()) if row_count else False
    checks.append(
        {
            "check": "title_not_null",
            "success": title_not_null,
            "details": {"row_count": row_count},
        }
    )

    if row_count:
        short_summaries = int((df["summary"].str.len() < _MIN_SUMMARY_CHARS).sum())
    else:
        short_summaries = 0
    checks.append(
        {
            "check": "summary_min_length",
            "success": short_summaries == 0,
            "details": {"min_chars": _MIN_SUMMARY_CHARS, "short_summary_rows": short_summaries},
        }
    )

    if row_count and "age_days" in df.columns:
        stale_rows = int((df["age_days"] > settings.freshness_threshold_days).sum())
    else:
        stale_rows = 0
    checks.append(
        {
            "check": "freshness",
            "success": stale_rows == 0,
            "details": {
                "freshness_threshold_days": settings.freshness_threshold_days,
                "stale_rows": stale_rows,
            },
        }
    )

    result = {
        "report_name": report_name,
        "success": all(check["success"] for check in checks),
        "checks": checks,
    }

    output_path = settings.paths.quality_dir / f"{report_name}_quality.json"
    write_json(output_path, result)
    return result


def build_freshness_report(df: pd.DataFrame, settings: Settings, report_path) -> dict[str, Any]:
    if len(df) and "published" in df.columns:
        published_dates = pd.to_datetime(df["published"], errors="coerce")
        valid_dates = published_dates.dropna()
        latest_published = valid_dates.max().date().isoformat() if not valid_dates.empty else None
        oldest_published = valid_dates.min().date().isoformat() if not valid_dates.empty else None
    else:
        latest_published = None
        oldest_published = None

    if len(df) and "age_days" in df.columns:
        stale_rows = int((df["age_days"] > settings.freshness_threshold_days).sum())
    else:
        stale_rows = 0

    total_rows = len(df)
    payload = {
        "latest_published": latest_published,
        "oldest_published": oldest_published,
        "stale_rows": stale_rows,
        "total_rows": total_rows,
        "freshness_threshold_days": settings.freshness_threshold_days,
        "is_fresh": stale_rows == 0 and total_rows > 0,
    }

    write_json(report_path, payload)
    return payload
