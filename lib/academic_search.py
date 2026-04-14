"""Academic paper search client wrapping CrossRef, Semantic Scholar, and OpenAlex.

Provides unified paper metadata lookup with built-in rate limiting and retry.
"""

import threading
import time

import requests


class AcademicSearchError(Exception):
    """Base exception for academic search errors."""
    pass


class RateLimitError(AcademicSearchError):
    """Raised when all retries are exhausted due to rate limiting."""
    pass


class _RateLimiter:
    """Thread-safe rate limiter enforcing minimum interval between calls."""

    def __init__(self, min_interval: float):
        self._min_interval = min_interval
        self._lock = threading.Lock()
        self._last_call = 0.0

    def acquire(self):
        with self._lock:
            now = time.time()
            wait = self._min_interval - (now - self._last_call)
            if wait > 0:
                time.sleep(wait)
            self._last_call = time.time()


def _extract_crossref_authors(author_list: list) -> list[str]:
    """Extract author names from CrossRef author format."""
    authors = []
    for a in (author_list or []):
        given = a.get("given", "")
        family = a.get("family", "")
        name = f"{given} {family}".strip()
        if name:
            authors.append(name)
    return authors


class AcademicSearchClient:
    """Unified client for querying academic paper databases.

    Searches CrossRef, Semantic Scholar, and OpenAlex with built-in
    rate limiting and retry logic. All methods return paper metadata
    in a consistent format.

    Paper dict format::

        {
            "title": str,
            "authors": list[str],
            "venue": str,
            "year": str,
            "doi": str,
            "source": str,   # "crossref", "semantic_scholar", or "openalex"
        }
    """

    CROSSREF_BASE = "https://api.crossref.org/works"
    SS_BASE = "https://api.semanticscholar.org/graph/v1/paper"
    OPENALEX_BASE = "https://api.openalex.org/works"

    def __init__(self, email: str = "academic-search@example.com"):
        """Initialize client.

        Args:
            email: Contact email for CrossRef polite pool (faster rate limits).
        """
        self._crossref_headers = {
            "User-Agent": f"AcademicSearchClient/1.0 (mailto:{email})",
        }
        self._crossref_limiter = _RateLimiter(1.0)
        self._ss_limiter = _RateLimiter(1.5)
        self._openalex_limiter = _RateLimiter(0.2)
        self._timeout = 15

    # ── DOI lookup ──

    def lookup_doi(self, doi: str) -> dict | None:
        """Look up a DOI via CrossRef and return paper metadata.

        Args:
            doi: The DOI string (e.g. "10.18653/v1/2024.findings-acl.422").

        Returns:
            Paper dict if the DOI resolves, or None if not found (404).

        Raises:
            AcademicSearchError: On network or unexpected API errors.
        """
        try:
            self._crossref_limiter.acquire()
            url = f"{self.CROSSREF_BASE}/{doi}"
            resp = requests.get(
                url, headers=self._crossref_headers, timeout=self._timeout
            )
            if resp.status_code == 404:
                return None
            resp.raise_for_status()
            msg = resp.json().get("message", {})
            return self._parse_crossref_item(msg, doi_override=doi)
        except requests.RequestException as e:
            raise AcademicSearchError(f"CrossRef DOI lookup failed: {e}") from e

    # ── Title search ──

    def search_crossref(self, title: str, rows: int = 5) -> list[dict]:
        """Search CrossRef by title.

        Args:
            title: Paper title to search for.
            rows: Maximum number of results (default 5).

        Returns:
            List of paper dicts sorted by relevance.
        """
        try:
            self._crossref_limiter.acquire()
            params = {"query.title": title, "rows": rows}
            resp = requests.get(
                self.CROSSREF_BASE,
                params=params,
                headers=self._crossref_headers,
                timeout=self._timeout,
            )
            resp.raise_for_status()
            items = resp.json().get("message", {}).get("items", [])
            return [
                self._parse_crossref_item(item) for item in items
            ]
        except requests.RequestException as e:
            raise AcademicSearchError(f"CrossRef title search failed: {e}") from e

    def search_semantic_scholar(
        self, title: str, limit: int = 5, max_retries: int = 3
    ) -> list[dict]:
        """Search Semantic Scholar by title.

        Handles 429 rate-limit responses with exponential backoff.

        Args:
            title: Paper title to search for.
            limit: Maximum number of results (default 5).
            max_retries: Maximum retry attempts on 429 (default 3).

        Returns:
            List of paper dicts sorted by relevance.

        Raises:
            RateLimitError: If all retries exhausted due to 429s.
        """
        backoff = 3.0
        for attempt in range(max_retries):
            try:
                self._ss_limiter.acquire()
                params = {
                    "query": title,
                    "limit": limit,
                    "fields": "title,authors,year,venue,externalIds",
                }
                resp = requests.get(
                    f"{self.SS_BASE}/search",
                    params=params,
                    timeout=self._timeout,
                )
                if resp.status_code == 429:
                    if attempt < max_retries - 1:
                        time.sleep(backoff)
                        backoff *= 2
                        continue
                    raise RateLimitError(
                        f"Semantic Scholar rate limit after {max_retries} retries"
                    )
                resp.raise_for_status()
                data = resp.json().get("data", []) or []
                results = []
                for item in data:
                    authors = [
                        a.get("name", "")
                        for a in (item.get("authors") or [])
                    ]
                    doi = (item.get("externalIds") or {}).get("DOI", "")
                    results.append({
                        "title": item.get("title", ""),
                        "authors": authors,
                        "venue": item.get("venue", "") or "",
                        "year": str(item.get("year", "")) if item.get("year") else "",
                        "doi": doi,
                        "source": "semantic_scholar",
                    })
                return results
            except requests.RequestException as e:
                if attempt < max_retries - 1:
                    time.sleep(backoff)
                    backoff *= 2
                    continue
                raise AcademicSearchError(
                    f"Semantic Scholar search failed: {e}"
                ) from e
        return []

    def search_openalex(self, title: str, per_page: int = 5) -> list[dict]:
        """Search OpenAlex by title.

        Args:
            title: Paper title to search for.
            per_page: Maximum number of results (default 5).

        Returns:
            List of paper dicts sorted by relevance.
        """
        try:
            self._openalex_limiter.acquire()
            params = {"search": title, "per_page": per_page}
            resp = requests.get(
                self.OPENALEX_BASE, params=params, timeout=self._timeout
            )
            resp.raise_for_status()
            items = resp.json().get("results", [])
            results = []
            for item in items:
                doi = item.get("doi", "") or ""
                if doi.startswith("https://doi.org/"):
                    doi = doi[len("https://doi.org/"):]
                authors = []
                for a in (item.get("authorships") or []):
                    name = (a.get("author") or {}).get("display_name", "")
                    if name:
                        authors.append(name)
                loc = item.get("primary_location") or {}
                src = loc.get("source") or {}
                venue = src.get("display_name", "") or ""
                year = (
                    str(item.get("publication_year", ""))
                    if item.get("publication_year")
                    else ""
                )
                results.append({
                    "title": item.get("title", "") or "",
                    "authors": authors,
                    "venue": venue,
                    "year": year,
                    "doi": doi,
                    "source": "openalex",
                })
            return results
        except requests.RequestException as e:
            raise AcademicSearchError(f"OpenAlex search failed: {e}") from e

    # ── Internal helpers ──

    def _parse_crossref_item(self, item: dict, doi_override: str = "") -> dict:
        """Parse a CrossRef work item into standard paper dict."""
        titles = item.get("title", [])
        title = titles[0] if titles else ""
        authors = _extract_crossref_authors(item.get("author", []))
        venue_list = item.get("container-title", [])
        venue = venue_list[0] if venue_list else ""
        pub = item.get("published", {})
        dp = pub.get("date-parts", [[]])
        year = str(dp[0][0]) if (dp and dp[0]) else ""
        doi = doi_override or item.get("DOI", "")
        return {
            "title": title,
            "authors": authors,
            "venue": venue,
            "year": year,
            "doi": doi,
            "source": "crossref",
        }
