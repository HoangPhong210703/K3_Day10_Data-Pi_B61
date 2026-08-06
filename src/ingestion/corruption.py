from __future__ import annotations

import random

import pandas as pd

from core.utils import compact_join, normalize_whitespace, now_utc, write_json

_SEED = 42
_NOISE_TEXT = " ###CORRUPTED_NOISE_TOKEN_XZQ### asdkjqwe !!!111 lorem-noise-injected"
_STALE_DAYS_SHIFT = 400
_TITLE_TRUNCATE_CHARS = 12


def _rebuild_text_for_embedding(row: pd.Series) -> str:
    return normalize_whitespace(
        f"{row['title']}. {row['summary']} Authors: {row['authors_joined']}. Categories: {row['categories_joined']}."
    )


def corrupt_clean_dataframe(df: pd.DataFrame, output_log_path) -> pd.DataFrame:
    rng = random.Random(_SEED)
    log: dict = {"actions": []}

    if df.empty:
        write_json(output_log_path, log)
        return df.copy()

    working = df.reset_index(drop=True).copy()

    drop_count = max(1, len(working) // 8)
    dropped_ids = working.iloc[:drop_count]["paper_id"].tolist()
    working = working.iloc[drop_count:].reset_index(drop=True)
    log["actions"].append({"type": "drop_latest_records", "count": drop_count, "paper_ids": dropped_ids})

    remaining_indices = list(working.index)

    def pick_indices(count: int) -> list[int]:
        count = min(count, len(remaining_indices))
        if count <= 0:
            return []
        return rng.sample(remaining_indices, count)

    blank_indices = pick_indices(max(1, len(working) // 6))
    for idx in blank_indices:
        working.loc[idx, "summary"] = ""
    log["actions"].append(
        {
            "type": "blank_summary",
            "count": len(blank_indices),
            "paper_ids": working.loc[blank_indices, "paper_id"].tolist(),
        }
    )

    noise_indices = pick_indices(max(1, len(working) // 6))
    for idx in noise_indices:
        working.loc[idx, "summary"] = normalize_whitespace(str(working.loc[idx, "summary"]) + _NOISE_TEXT)
    log["actions"].append(
        {
            "type": "inject_noise",
            "count": len(noise_indices),
            "paper_ids": working.loc[noise_indices, "paper_id"].tolist(),
        }
    )

    truncate_indices = pick_indices(max(1, len(working) // 6))
    for idx in truncate_indices:
        working.loc[idx, "title"] = str(working.loc[idx, "title"])[:_TITLE_TRUNCATE_CHARS]
    log["actions"].append(
        {
            "type": "truncate_title",
            "count": len(truncate_indices),
            "paper_ids": working.loc[truncate_indices, "paper_id"].tolist(),
        }
    )

    stale_indices = pick_indices(max(1, len(working) // 6))
    run_ts = pd.Timestamp(now_utc()).tz_localize(None)
    for idx in stale_indices:
        stale_date = run_ts - pd.Timedelta(days=_STALE_DAYS_SHIFT)
        working.loc[idx, "published"] = stale_date.date().isoformat()
        working.loc[idx, "age_days"] = (run_ts - stale_date).days
    log["actions"].append(
        {
            "type": "make_stale",
            "count": len(stale_indices),
            "paper_ids": working.loc[stale_indices, "paper_id"].tolist(),
        }
    )

    duplicate_count = max(1, len(working) // 8)
    duplicate_indices = pick_indices(duplicate_count)
    duplicated_rows = working.loc[duplicate_indices].copy()
    log["actions"].append(
        {
            "type": "add_duplicate_rows",
            "count": len(duplicate_indices),
            "paper_ids": duplicated_rows["paper_id"].tolist(),
        }
    )
    working = pd.concat([working, duplicated_rows], ignore_index=True)

    working["authors_joined"] = working["authors"].apply(compact_join)
    working["categories_joined"] = working["categories"].apply(compact_join)
    working["summary_chars"] = working["summary"].str.len()
    working["text_for_embedding"] = working.apply(_rebuild_text_for_embedding, axis=1)

    log["total_rows_before"] = len(df)
    log["total_rows_after"] = len(working)

    write_json(output_log_path, log)
    return working
