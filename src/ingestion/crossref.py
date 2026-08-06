from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import re
import time

import requests

from core.config import Settings
from core.utils import normalize_whitespace, read_json, write_json

CROSSREF_API_URL = "https://api.crossref.org/works"
_USER_AGENT = "day10-data-pipeline-lab/1.0 (mailto:student@example.com)"
_RETRYABLE_STATUS_CODES = {429, 500, 502, 503, 504}
_MAX_RETRIES = 5
_INITIAL_BACKOFF_SECONDS = 1.0


@dataclass(frozen=True)
class PaperRecord:
    paper_id: str
    title: str
    summary: str
    authors: list[str]
    categories: list[str]
    primary_category: str
    published: str
    updated: str
    abs_url: str
    pdf_url: str
    comment: str


def _strip_jats_tags(text: str) -> str:
    return re.sub(r"<[^>]+>", " ", text)


def _date_parts_to_iso(date_parts: list[list[int]] | None) -> str:
    if not date_parts or not date_parts[0]:
        return ""
    parts = date_parts[0]
    year = parts[0] if len(parts) > 0 else None
    if year is None:
        return ""
    month = parts[1] if len(parts) > 1 else 1
    day = parts[2] if len(parts) > 2 else 1
    return f"{year:04d}-{month:02d}-{day:02d}"


def _extract_published(item: dict) -> str:
    for key in ("published-print", "published-online", "published", "issued", "created"):
        value = item.get(key)
        if not value:
            continue
        iso_date = _date_parts_to_iso(value.get("date-parts"))
        if iso_date:
            return iso_date
    return ""


def _extract_updated(item: dict) -> str:
    for key in ("indexed", "deposited"):
        value = item.get(key)
        if not value:
            continue
        date_time = value.get("date-time")
        if date_time:
            return date_time
        iso_date = _date_parts_to_iso(value.get("date-parts"))
        if iso_date:
            return iso_date
    return _extract_published(item)


def _extract_authors(item: dict) -> list[str]:
    authors: list[str] = []
    for author in item.get("author", []) or []:
        given = normalize_whitespace(author.get("given", ""))
        family = normalize_whitespace(author.get("family", ""))
        name = normalize_whitespace(f"{given} {family}")
        if name:
            authors.append(name)
        elif author.get("name"):
            authors.append(normalize_whitespace(author["name"]))
    return authors


def _extract_pdf_url(item: dict) -> str:
    for link in item.get("link", []) or []:
        content_type = (link.get("content-type") or "").lower()
        url = link.get("URL", "")
        if "pdf" in content_type and url:
            return url
    return ""


def _extract_comment(item: dict) -> str:
    container_titles = item.get("container-title") or []
    if container_titles:
        return normalize_whitespace(container_titles[0])
    publisher = item.get("publisher", "")
    return normalize_whitespace(publisher) if publisher else ""


def parse_crossref_payload(payload: dict) -> list[PaperRecord]:
    items = payload.get("message", {}).get("items", []) or []
    records: list[PaperRecord] = []

    for item in items:
        doi = item.get("DOI", "").strip()
        titles = item.get("title") or []
        title = normalize_whitespace(titles[0]) if titles else ""
        abstract_raw = item.get("abstract", "") or ""
        summary = normalize_whitespace(_strip_jats_tags(abstract_raw))

        if not doi or not title or not summary:
            continue

        categories = [normalize_whitespace(subject) for subject in item.get("subject", []) or [] if subject]
        primary_category = categories[0] if categories else "uncategorized"

        records.append(
            PaperRecord(
                paper_id=doi,
                title=title,
                summary=summary,
                authors=_extract_authors(item),
                categories=categories,
                primary_category=primary_category,
                published=_extract_published(item),
                updated=_extract_updated(item),
                abs_url=item.get("URL", "") or f"https://doi.org/{doi}",
                pdf_url=_extract_pdf_url(item),
                comment=_extract_comment(item),
            )
        )

    return records


def _get_with_retry(params: dict) -> requests.Response:
    backoff = _INITIAL_BACKOFF_SECONDS
    last_exception: Exception | None = None

    for attempt in range(_MAX_RETRIES):
        try:
            response = requests.get(
                CROSSREF_API_URL,
                params=params,
                headers={"User-Agent": _USER_AGENT},
                timeout=30,
            )
        except requests.RequestException as exc:
            last_exception = exc
            time.sleep(backoff)
            backoff *= 2
            continue

        if response.status_code in _RETRYABLE_STATUS_CODES:
            retry_after = response.headers.get("Retry-After")
            sleep_seconds = float(retry_after) if retry_after and retry_after.isdigit() else backoff
            time.sleep(sleep_seconds)
            backoff *= 2
            continue

        response.raise_for_status()
        return response

    if last_exception is not None:
        raise last_exception
    raise RuntimeError(f"Crossref request failed after {_MAX_RETRIES} retries.")


def fetch_source_records(settings: Settings) -> list[PaperRecord]:
    params = {
        "query": settings.source_query,
        "filter": settings.source_filter,
        "rows": settings.max_results,
    }

    response = _get_with_retry(params)
    payload = response.json()

    write_json(settings.paths.raw_api_response, payload)

    records = parse_crossref_payload(payload)

    write_json(
        settings.paths.raw_records_json,
        [record.__dict__ for record in records],
    )

    return records


def load_raw_records(path: Path) -> list[PaperRecord]:
    raw_records = read_json(path)
    return [PaperRecord(**record) for record in raw_records]
