from __future__ import annotations

from typing import Any

import pandas as pd

from core.utils import first_sentence, write_json

_MIN_ROWS_REQUIRED = 3
_MAX_PAPERS = 8


def build_test_set(df: pd.DataFrame, output_path) -> list[dict[str, Any]]:
    if len(df) < _MIN_ROWS_REQUIRED:
        raise ValueError(f"Need at least {_MIN_ROWS_REQUIRED} clean rows to build a test set, got {len(df)}.")

    sample = df.head(_MAX_PAPERS).to_dict(orient="records")
    samples: list[dict[str, Any]] = []
    next_id = 1

    for row in sample:
        title = row["title"]
        paper_id = row["paper_id"]
        doc_ids = [paper_id]

        samples.append(
            {
                "id": f"q{next_id}",
                "question_type": "summary",
                "question": f"What is the paper titled '{title}' about?",
                "ground_truth": first_sentence(row["summary"]),
                "ground_truth_doc_ids": doc_ids,
            }
        )
        next_id += 1

        if row["authors_joined"]:
            samples.append(
                {
                    "id": f"q{next_id}",
                    "question_type": "authors",
                    "question": f"Who authored the paper titled '{title}'?",
                    "ground_truth": row["authors_joined"],
                    "ground_truth_doc_ids": doc_ids,
                }
            )
            next_id += 1

        if row["published"]:
            samples.append(
                {
                    "id": f"q{next_id}",
                    "question_type": "date",
                    "question": f"When was the paper titled '{title}' published?",
                    "ground_truth": row["published"],
                    "ground_truth_doc_ids": doc_ids,
                }
            )
            next_id += 1

        if row["categories_joined"]:
            samples.append(
                {
                    "id": f"q{next_id}",
                    "question_type": "categories",
                    "question": f"What categories does the paper titled '{title}' belong to?",
                    "ground_truth": row["categories_joined"],
                    "ground_truth_doc_ids": doc_ids,
                }
            )
            next_id += 1

    write_json(output_path, samples)
    return samples
