"""Build LinkedIn /jobs/search-results/ URLs from config/search.py filters."""

from __future__ import annotations

from urllib.parse import quote, urlencode

from config.search import (
    benefits,
    commitments,
    companies,
    date_posted,
    easy_apply_only,
    experience_level,
    industry,
    job_function,
    job_titles,
    location,
    on_site,
    salary_url_param,
    search_geo_id,
    sort_by,
    use_search_results_url,
    job_type,
)

LINKEDIN_JOBS_SEARCH_RESULTS_BASE = "https://www.linkedin.com/jobs/search-results/"
LINKEDIN_JOBS_SEARCH_LEGACY_BASE = "https://www.linkedin.com/jobs/search/"

_EXPERIENCE_TO_CODE = {
    "Internship": "1",
    "Entry level": "2",
    "Associate": "3",
    "Mid-Senior level": "4",
    "Director": "5",
    "Executive": "6",
}

_WORK_TYPE_TO_CODE = {
    "On-site": "1",
    "Remote": "2",
    "Hybrid": "3",
}

_JOB_TYPE_TO_CODE = {
    "Full-time": "F",
    "Part-time": "P",
    "Contract": "C",
    "Temporary": "T",
    "Volunteer": "V",
    "Internship": "I",
    "Other": "O",
}

_DATE_POSTED_TO_CODE = {
    "Past 24 hours": "r86400",
    "Past week": "r604800",
    "Past month": "r2592000",
}

_SORT_BY_TO_CODE = {
    "Most recent": "DD",
    "Most relevant": "R",
}

# Filters applied only via the legacy "All filters" UI — not encoded in search-results URLs.
_UI_ONLY_FILTER_NAMES: tuple[str, ...] = (
    "companies",
    "location",
    "industry",
    "job_function",
    "job_titles",
    "benefits",
    "commitments",
)


def comma_codes(items: list[str], mapping: dict[str, str]) -> str | None:
    codes = [mapping[item] for item in items if item in mapping]
    return ",".join(codes) if codes else None


def ui_only_filters_active() -> list[str]:
    active: list[str] = []
    if companies:
        active.append("companies")
    if location:
        active.append("location")
    if industry:
        active.append("industry")
    if job_function:
        active.append("job_function")
    if job_titles:
        active.append("job_titles")
    if benefits:
        active.append("benefits")
    if commitments:
        active.append("commitments")
    return active


def build_jobs_search_results_url(keywords: str, start: int = 0) -> str:
    """
    Build a LinkedIn /jobs/search-results/ URL from configured filters.

    Encodes: keywords, geoId, experience, work type, job type, date posted,
    sort order, Easy Apply, and optional salary_url_param (f_SAL value).
    """
    params: dict[str, str] = {"keywords": keywords}

    geo = (search_geo_id or "").strip()
    if geo:
        params["geoId"] = geo

    if start > 0:
        params["start"] = str(start)

    exp = comma_codes(experience_level, _EXPERIENCE_TO_CODE)
    if exp:
        params["f_E"] = exp

    wt = comma_codes(on_site, _WORK_TYPE_TO_CODE)
    if wt:
        params["f_WT"] = wt

    jt = comma_codes(job_type, _JOB_TYPE_TO_CODE)
    if jt:
        params["f_JT"] = jt

    if date_posted in _DATE_POSTED_TO_CODE:
        params["f_TPR"] = _DATE_POSTED_TO_CODE[date_posted]

    if sort_by in _SORT_BY_TO_CODE:
        params["sortBy"] = _SORT_BY_TO_CODE[sort_by]

    if easy_apply_only:
        params["f_AL"] = "true"

    sal = (salary_url_param or "").strip()
    if sal:
        params["f_SAL"] = sal

    return f"{LINKEDIN_JOBS_SEARCH_RESULTS_BASE}?{urlencode(params, quote_via=quote)}"


def build_jobs_search_url(keywords: str, start: int = 0) -> str:
    """Return search-results or legacy /jobs/search/ URL based on config."""
    if use_search_results_url:
        return build_jobs_search_results_url(keywords, start=start)
    return f"{LINKEDIN_JOBS_SEARCH_LEGACY_BASE}?keywords={quote(keywords)}"


def warn_if_ui_only_filters() -> list[str]:
    """Return active filter names that cannot be set via search-results URL params."""
    return ui_only_filters_active()
