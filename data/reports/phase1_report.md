# Phase 1 Baseline Report

## Source

- Source API: Crossref REST API
- Query: agentic retrieval augmented generation large language model
- Filter: from-pub-date:2026-02-07,has-abstract:true
- Raw records fetched: 24
- Clean records kept: 24

## Evaluation Metrics

- Samples: 24
- Retrieval hit rate: 1.0
- Mean token F1: 1.0
<<<<<<< HEAD
- Judge accuracy: 0.9583333333333334
- Mean judge score: 4.833333333333333
=======
- Judge accuracy: 1.0
- Mean judge score: 5
>>>>>>> c89c13f951dbec2a5167d0b68d69709c52ab1f73

## Data Quality

Overall: PASS

- [PASS] `row_count_positive`: {'row_count': 24}
- [PASS] `paper_id_not_null_and_unique`: {'not_null': True, 'unique': True, 'duplicate_count': 0}
- [PASS] `title_not_null`: {'row_count': 24}
- [PASS] `summary_min_length`: {'min_chars': 20, 'short_summary_rows': 0}
- [PASS] `freshness`: {'freshness_threshold_days': 180, 'stale_rows': 0}

## Freshness

- Latest published: 2026-08-01
- Oldest published: 2026-02-12
- Stale rows: 0
- Total rows: 24
- Is fresh: True
