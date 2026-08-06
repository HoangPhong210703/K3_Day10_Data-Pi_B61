# Corruption Impact & Repair Comparison Report

## RAG Metrics

| Metric | Baseline | Corrupted | Repaired |
| --- | --- | --- | --- |
| Samples | 24 | 24 | 24 |
| Retrieval hit rate | 1.0000 | 0.5000 | 1.0000 |
| Mean token F1 | 1.0000 | 0.4364 | 1.0000 |
| Judge accuracy | 1.0000 | 0.4167 | 1.0000 |
| Mean judge score | 5 | 2.6667 | 5 |

## Observability Signals

| Signal | Baseline | Corrupted | Repaired |
| --- | --- | --- | --- |
| Data quality status | PASS | FAIL | PASS |
| Rows | 24 | 23 | 24 |
| Duplicate paper IDs | 0 | 2 | 0 |
| Short/blank summaries | 0 | 4 | 0 |
| Stale rows | 0 | 3 | 0 |
| Freshness status | PASS | FAIL | PASS |
| Latest published | 2026-08-01 | 2026-07-10 | 2026-08-01 |
| Oldest published | 2026-02-12 | 2025-07-02 | 2026-02-12 |

## Quality Check Details

### Baseline checks

- [PASS] `row_count_positive`: {'row_count': 24}
- [PASS] `paper_id_not_null_and_unique`: {'not_null': True, 'unique': True, 'duplicate_count': 0}
- [PASS] `title_not_null`: {'row_count': 24}
- [PASS] `summary_min_length`: {'min_chars': 20, 'short_summary_rows': 0}
- [PASS] `freshness`: {'freshness_threshold_days': 180, 'stale_rows': 0}

### Corrupted checks

- [PASS] `row_count_positive`: {'row_count': 23}
- [FAIL] `paper_id_not_null_and_unique`: {'not_null': True, 'unique': False, 'duplicate_count': 2}
- [PASS] `title_not_null`: {'row_count': 23}
- [FAIL] `summary_min_length`: {'min_chars': 20, 'short_summary_rows': 4}
- [FAIL] `freshness`: {'freshness_threshold_days': 180, 'stale_rows': 3}

### Repaired checks

- [PASS] `row_count_positive`: {'row_count': 24}
- [PASS] `paper_id_not_null_and_unique`: {'not_null': True, 'unique': True, 'duplicate_count': 0}
- [PASS] `title_not_null`: {'row_count': 24}
- [PASS] `summary_min_length`: {'min_chars': 20, 'short_summary_rows': 0}
- [PASS] `freshness`: {'freshness_threshold_days': 180, 'stale_rows': 0}

## Conclusion

Corruption degraded retrieval/answer quality relative to baseline, and repairing from raw source data restored metrics back toward baseline levels (see table above).
