from __future__ import annotations

from datetime import datetime

import pandas as pd

from core.utils import compact_join, normalize_whitespace
from ingestion.crossref import PaperRecord


def _parse_date(value: str) -> pd.Timestamp | None:
    if not value:
        return None
    try:
        return pd.Timestamp(value).tz_localize(None)
    except (ValueError, TypeError):
        return None


def build_clean_dataframe(records: list[PaperRecord], run_date: datetime) -> pd.DataFrame:
    run_ts = pd.Timestamp(run_date).tz_localize(None) if pd.Timestamp(run_date).tzinfo else pd.Timestamp(run_date)

    rows: list[dict] = []
    for record in records:
        title = normalize_whitespace(record.title)
        summary = normalize_whitespace(record.summary)
        authors = [normalize_whitespace(author) for author in record.authors if normalize_whitespace(author)]
        categories = [normalize_whitespace(category) for category in record.categories if normalize_whitespace(category)]

        if not record.paper_id or not title or not summary:
            continue

        published_ts = _parse_date(record.published)
        updated_ts = _parse_date(record.updated)

        authors_joined = compact_join(authors)
        categories_joined = compact_join(categories)
        text_for_embedding = normalize_whitespace(
            f"{title}. {summary} Authors: {authors_joined}. Categories: {categories_joined}."
        )

        rows.append(
            {
                "paper_id": record.paper_id,
                "title": title,
                "summary": summary,
                "summary_chars": len(summary),
                "authors": authors,
                "authors_joined": authors_joined,
                "categories": categories,
                "categories_joined": categories_joined,
                "primary_category": record.primary_category,
                "published": published_ts.date().isoformat() if published_ts is not None else "",
                "updated": updated_ts.date().isoformat() if updated_ts is not None else "",
                "age_days": (run_ts - published_ts).days if published_ts is not None else None,
                "abs_url": record.abs_url,
                "pdf_url": record.pdf_url,
                "comment": record.comment,
                "text_for_embedding": text_for_embedding,
            }
        )

    df = pd.DataFrame(rows)
    if df.empty:
        return df

    df = df.drop_duplicates(subset="paper_id", keep="first")
    df = df[df["summary_chars"] > 0]
    df = df.sort_values("published", ascending=False, na_position="last").reset_index(drop=True)
    return df
