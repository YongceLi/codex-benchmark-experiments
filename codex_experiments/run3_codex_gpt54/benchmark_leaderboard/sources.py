"""Discovery and source-fetching helpers for benchmark leaderboard generation."""

from __future__ import annotations

import asyncio
import hashlib
import io
import json
import re
import subprocess
import tarfile
from datetime import datetime
from pathlib import Path
from typing import Iterable
from urllib.parse import urljoin

import fitz
import httpx
from bs4 import BeautifulSoup

from lib.academic_search import AcademicSearchClient

from .models import BenchmarkSeed, EvidenceSnippet, PaperContent, PaperMetadata

PERFORMANCE_KEYWORDS = (
    "achieve",
    "achieves",
    "achieved",
    "score",
    "scores",
    "accuracy",
    "outperform",
    "outperforms",
    "state-of-the-art",
    "sota",
    "improv",
    "leaderboard",
    "benchmark",
)

LATEX_FILE_SUFFIXES = (".tex", ".txt", ".md", ".bbl")
MAX_ARXIV_SNAPSHOT_MATCHES = 80
MAX_OPENALEX_RESULTS = 250
MAX_SNIPPETS_PER_PAPER = 12


def normalize_whitespace(text: str) -> str:
    """Collapse repeated whitespace for matching and rendering."""

    return re.sub(r"\s+", " ", text).strip()


def normalize_title(text: str) -> str:
    """Normalize titles for deduplication."""

    lowered = normalize_whitespace(text).lower()
    return re.sub(r"[^a-z0-9]+", "", lowered)


def normalize_doi(doi: str | None) -> str | None:
    """Normalize DOI strings into a stable comparable key."""

    if not doi:
        return None
    value = doi.strip().lower()
    value = value.removeprefix("https://doi.org/")
    value = value.removeprefix("http://doi.org/")
    return value or None


def reconstruct_openalex_abstract(inverted_index: dict[str, list[int]] | None) -> str | None:
    """Convert OpenAlex's inverted-index abstract into plain text."""

    if not inverted_index:
        return None

    max_index = max((max(positions) for positions in inverted_index.values()), default=-1)
    if max_index < 0:
        return None

    words: list[str | None] = [None] * (max_index + 1)
    for token, positions in inverted_index.items():
        for position in positions:
            words[position] = token
    return " ".join(word for word in words if word)


def build_benchmark_regex(benchmark_name: str) -> re.Pattern[str]:
    """Create a case-insensitive pattern that also matches common suffixed variants."""

    escaped = re.escape(benchmark_name)
    return re.compile(rf"{escaped}(?:[\s_\-]?[A-Za-z0-9]+)?", re.IGNORECASE)


def extract_year(value: str | None) -> int | None:
    """Extract a year from a date-like string."""

    if not value:
        return None
    match = re.search(r"(20\d{2}|19\d{2})", value)
    return int(match.group(1)) if match else None


def first_sentences(text: str | None, count: int = 2) -> str | None:
    """Take the first one or two sentences from a block of text."""

    if not text:
        return None
    cleaned = normalize_whitespace(text)
    pieces = re.split(r"(?<=[.!?])\s+", cleaned)
    return " ".join(piece for piece in pieces[:count] if piece).strip() or cleaned[:240]


def extract_arxiv_id(value: str | None) -> str | None:
    """Extract an arXiv identifier from a DOI or URL."""

    if not value:
        return None
    match = re.search(r"arxiv[.:/]+([0-9]{4}\.[0-9]{4,5}(?:v\d+)?)", value, re.IGNORECASE)
    if match:
        return match.group(1)
    match = re.search(r"/(abs|pdf|e-print)/([0-9]{4}\.[0-9]{4,5}(?:v\d+)?)", value, re.IGNORECASE)
    if match:
        return match.group(2)
    match = re.search(r"\b([0-9]{4}\.[0-9]{4,5}(?:v\d+)?)\b", value)
    if match:
        return match.group(1)
    return None


def latex_to_textish(text: str) -> str:
    """Strip enough LaTeX syntax to make snippets readable by the extraction model."""

    text = text.replace("\r", "\n")
    text = re.sub(r"(?<!\\)%.*", "", text)
    text = text.replace("\\%", "%")
    text = text.replace("\\_", "_")
    text = text.replace("\\&", "&")
    text = text.replace("\\$", "$")
    text = text.replace("\\\\", "\n")
    text = text.replace("&", " | ")

    for _ in range(5):
        updated = re.sub(
            r"\\[A-Za-z@]+(?:\*?)(?:\[[^\]]*\])?\{([^{}]*)\}",
            r"\1",
            text,
        )
        if updated == text:
            break
        text = updated

    text = re.sub(r"\\[A-Za-z@]+(?:\*?)(?:\[[^\]]*\])?", " ", text)
    text = text.replace("{", " ").replace("}", " ")
    return normalize_whitespace(text)


def extract_text_windows(
    text: str,
    pattern: re.Pattern[str],
    before: int = 600,
    after: int = 1600,
) -> list[str]:
    """Extract contextual windows around benchmark mentions."""

    windows: list[str] = []
    seen: set[str] = set()
    for match in pattern.finditer(text):
        start = max(0, match.start() - before)
        end = min(len(text), match.end() + after)
        snippet = normalize_whitespace(text[start:end])
        key = snippet.lower()
        if snippet and key not in seen:
            windows.append(snippet)
            seen.add(key)
    return windows


def extract_latex_table_snippets(text: str, pattern: re.Pattern[str]) -> list[str]:
    """Extract LaTeX tables that mention the benchmark."""

    tables: list[str] = []
    for table_match in re.finditer(
        r"\\begin\{table\*?\}.*?\\end\{table\*?\}",
        text,
        flags=re.DOTALL,
    ):
        table_text = table_match.group(0)
        if not pattern.search(table_text):
            continue
        tables.append(latex_to_textish(table_text))
    return tables


def dedupe_snippets(snippets: Iterable[EvidenceSnippet], limit: int = MAX_SNIPPETS_PER_PAPER) -> list[EvidenceSnippet]:
    """Remove duplicate snippets while preserving order."""

    unique: list[EvidenceSnippet] = []
    seen: set[str] = set()
    for snippet in snippets:
        key = normalize_whitespace(snippet.text).lower()
        if not key or key in seen:
            continue
        unique.append(snippet)
        seen.add(key)
        if len(unique) >= limit:
            break
    return unique


def score_candidate(paper: PaperMetadata, benchmark_name: str, benchmark_seed: BenchmarkSeed | None) -> float:
    """Rank candidates so obviously relevant papers are analyzed first."""

    title = (paper.title or "").lower()
    abstract = (paper.abstract or "").lower()
    benchmark = benchmark_name.lower()

    score = 0.0
    if benchmark in title:
        score += 60.0
    if benchmark in abstract:
        score += 35.0
    if re.search(rf"{re.escape(benchmark)}[\s_\-]?[a-z0-9]+", title):
        score += 10.0
    if any(keyword in abstract for keyword in PERFORMANCE_KEYWORDS):
        score += 15.0
    if re.search(r"\d+(?:\.\d+)?\s*%", abstract):
        score += 5.0
    if paper.arxiv_id:
        score += 5.0
    if paper.pdf_url or paper.landing_page_url:
        score += 3.0
    if benchmark_seed and normalize_title(paper.title) == normalize_title(benchmark_seed.canonical_paper_title or ""):
        score += 20.0
    return score


def choose_seed_candidate(candidates: list[PaperMetadata], benchmark_name: str) -> PaperMetadata | None:
    """Pick the most likely benchmark-defining paper."""

    benchmark = benchmark_name.lower()
    if not candidates:
        return None

    def candidate_score(paper: PaperMetadata) -> tuple[float, int, str]:
        title = paper.title.lower()
        score = 0.0
        if title.startswith(benchmark):
            score += 100.0
        if benchmark in title:
            score += 50.0
        if "benchmark" in title:
            score += 15.0
        if paper.abstract and "we introduce" in paper.abstract.lower():
            score += 10.0
        year = paper.year or 9999
        return (score, -year, title)

    return sorted(candidates, key=candidate_score, reverse=True)[0]


def merge_paper_metadata(existing: PaperMetadata, incoming: PaperMetadata) -> PaperMetadata:
    """Merge metadata records discovered from different sources."""

    merged = existing.model_copy(deep=True)

    for field_name in (
        "title",
        "year",
        "abstract",
        "venue",
        "doi",
        "openalex_id",
        "arxiv_id",
        "landing_page_url",
        "pdf_url",
    ):
        current = getattr(merged, field_name)
        incoming_value = getattr(incoming, field_name)
        if current:
            continue
        if incoming_value:
            setattr(merged, field_name, incoming_value)

    if len(incoming.authors) > len(merged.authors):
        merged.authors = incoming.authors

    tags = list(dict.fromkeys([*merged.source_tags, *incoming.source_tags]))
    merged.source_tags = tags
    merged.discovery_score = max(merged.discovery_score, incoming.discovery_score)
    return merged


def best_source_link(paper: PaperMetadata) -> str:
    """Pick the most stable public link for a paper."""

    if paper.landing_page_url:
        return paper.landing_page_url
    if paper.arxiv_id:
        return f"https://arxiv.org/abs/{paper.arxiv_id}"
    if paper.doi:
        doi = normalize_doi(paper.doi)
        if doi:
            return f"https://doi.org/{doi}"
    return ""


def slugify(text: str) -> str:
    """File-friendly identifier for output and caches."""

    value = re.sub(r"[^A-Za-z0-9]+", "_", text.strip()).strip("_")
    return value or "benchmark"


class PaperSourceService:
    """Discovers candidate papers and fetches benchmark-specific source snippets."""

    def __init__(
        self,
        http_client: httpx.AsyncClient,
        cache_dir: Path,
        snapshot_path: Path,
        search_client: AcademicSearchClient | None = None,
    ):
        self.http_client = http_client
        self.cache_dir = cache_dir
        self.snapshot_path = snapshot_path
        self.search_client = search_client or AcademicSearchClient()
        self.cache_dir.mkdir(parents=True, exist_ok=True)

    async def discover_benchmark_seed(self, benchmark_name: str) -> BenchmarkSeed:
        """Find the most likely benchmark paper and description."""

        openalex_seed_hits = await asyncio.to_thread(
            self.search_client.search_openalex,
            benchmark_name,
            10,
        )
        crossref_hits = await asyncio.to_thread(
            self.search_client.search_crossref,
            benchmark_name,
            10,
        )

        direct_candidates = await self.search_openalex_candidates(benchmark_name, max_results=40)
        fallback_candidates = [
            PaperMetadata(
                title=item["title"],
                authors=item.get("authors", []),
                year=extract_year(item.get("year")),
                venue=item.get("venue"),
                doi=item.get("doi"),
                source_tags=["search_openalex"],
            )
            for item in openalex_seed_hits
        ]
        fallback_candidates.extend(
            PaperMetadata(
                title=item["title"],
                authors=item.get("authors", []),
                year=extract_year(item.get("year")),
                venue=item.get("venue"),
                doi=item.get("doi"),
                source_tags=["search_crossref"],
            )
            for item in crossref_hits
        )

        seed_candidate = choose_seed_candidate(direct_candidates or fallback_candidates, benchmark_name)
        if not seed_candidate:
            return BenchmarkSeed(benchmark_name=benchmark_name)

        return BenchmarkSeed(
            benchmark_name=benchmark_name,
            description=first_sentences(seed_candidate.abstract),
            canonical_paper_title=seed_candidate.title,
            canonical_paper_year=seed_candidate.year,
            canonical_paper_link=best_source_link(seed_candidate),
            canonical_arxiv_id=seed_candidate.arxiv_id,
        )

    async def collect_candidates(
        self,
        benchmark_name: str,
        benchmark_seed: BenchmarkSeed | None = None,
        max_candidates: int = 40,
    ) -> list[PaperMetadata]:
        """Collect candidate papers from arXiv snapshot and OpenAlex."""

        arxiv_candidates = await asyncio.to_thread(
            self.search_arxiv_snapshot,
            benchmark_name,
        )
        openalex_candidates = await self.search_openalex_candidates(
            benchmark_name,
            max_results=MAX_OPENALEX_RESULTS,
        )

        merged: dict[str, PaperMetadata] = {}
        aliases: dict[str, str] = {}
        for candidate in [*arxiv_candidates, *openalex_candidates]:
            candidate_keys = [
                normalize_doi(candidate.doi),
                normalize_title(candidate.title),
                candidate.arxiv_id.lower() if candidate.arxiv_id else None,
            ]
            canonical_key = next(
                (aliases[key] for key in candidate_keys if key and key in aliases),
                None,
            )
            if canonical_key is None:
                canonical_key = next((key for key in candidate_keys if key), None) or normalize_title(candidate.title)
                merged[canonical_key] = candidate
            else:
                merged[canonical_key] = merge_paper_metadata(merged[canonical_key], candidate)

            for key in candidate_keys:
                if key:
                    aliases[key] = canonical_key

        selected: list[PaperMetadata] = []
        for candidate in merged.values():
            candidate.discovery_score = score_candidate(candidate, benchmark_name, benchmark_seed)
            if candidate.discovery_score < 25.0:
                continue
            selected.append(candidate)

        selected.sort(
            key=lambda paper: (
                paper.discovery_score,
                paper.year or 0,
                paper.title.lower(),
            ),
            reverse=True,
        )
        return selected[:max_candidates]

    def search_arxiv_snapshot(self, benchmark_name: str) -> list[PaperMetadata]:
        """Find exact benchmark-name mentions in the local arXiv metadata snapshot."""

        if not self.snapshot_path.exists():
            return []

        try:
            command = [
                "rg",
                "-n",
                "-i",
                "-F",
                benchmark_name,
                str(self.snapshot_path),
                "-m",
                str(MAX_ARXIV_SNAPSHOT_MATCHES),
            ]
            result = subprocess.run(
                command,
                check=False,
                capture_output=True,
                text=True,
            )
            lines = result.stdout.splitlines()
        except FileNotFoundError:
            lines = []
            benchmark_lower = benchmark_name.lower()
            with self.snapshot_path.open("r") as file:
                for raw_line in file:
                    if benchmark_lower not in raw_line.lower():
                        continue
                    lines.append(raw_line)
                    if len(lines) >= MAX_ARXIV_SNAPSHOT_MATCHES:
                        break

        candidates: list[PaperMetadata] = []
        for raw_line in lines:
            payload = raw_line.split(":", 1)[1] if raw_line.startswith(tuple(str(i) for i in range(10))) else raw_line
            try:
                item = json.loads(payload)
            except json.JSONDecodeError:
                continue

            title = normalize_whitespace(item.get("title", ""))
            if not title:
                continue

            versions = item.get("versions") or []
            year = None
            if versions:
                year = extract_year(versions[0].get("created"))
            year = year or extract_year(item.get("update_date"))

            arxiv_id = item.get("id")
            pdf_url = f"https://arxiv.org/pdf/{arxiv_id}.pdf" if arxiv_id else None
            candidates.append(
                PaperMetadata(
                    title=title,
                    authors=[author[1] + " " + author[0] for author in item.get("authors_parsed", []) if len(author) >= 2],
                    year=year,
                    abstract=normalize_whitespace(item.get("abstract", "")) or None,
                    doi=normalize_doi(item.get("doi")),
                    arxiv_id=arxiv_id,
                    landing_page_url=f"https://arxiv.org/abs/{arxiv_id}" if arxiv_id else None,
                    pdf_url=pdf_url,
                    source_tags=["arxiv_snapshot"],
                )
            )
        return candidates

    async def search_openalex_candidates(
        self,
        benchmark_name: str,
        max_results: int = MAX_OPENALEX_RESULTS,
    ) -> list[PaperMetadata]:
        """Search OpenAlex for papers whose title or abstract mentions the benchmark."""

        candidates: list[PaperMetadata] = []
        cursor = "*"
        benchmark_lower = benchmark_name.lower()

        while cursor and len(candidates) < max_results:
            response = await self.http_client.get(
                "https://api.openalex.org/works",
                params={
                    "search": benchmark_name,
                    "per-page": 200,
                    "cursor": cursor,
                    "mailto": "academic-search@example.com",
                },
                timeout=30.0,
            )
            response.raise_for_status()
            payload = response.json()
            for item in payload.get("results", []):
                title = normalize_whitespace(item.get("display_name") or item.get("title") or "")
                abstract = reconstruct_openalex_abstract(item.get("abstract_inverted_index"))
                haystack = f"{title}\n{abstract or ''}".lower()
                if benchmark_lower not in haystack:
                    continue

                primary_location = item.get("primary_location") or {}
                doi = normalize_doi(item.get("doi"))
                arxiv_id = (
                    extract_arxiv_id(doi)
                    or extract_arxiv_id(primary_location.get("landing_page_url"))
                    or extract_arxiv_id(primary_location.get("pdf_url"))
                )

                authors = []
                for authorship in item.get("authorships") or []:
                    author_name = (authorship.get("author") or {}).get("display_name")
                    if author_name:
                        authors.append(author_name)

                candidates.append(
                    PaperMetadata(
                        title=title,
                        authors=authors,
                        year=item.get("publication_year"),
                        abstract=normalize_whitespace(abstract or "") or None,
                        doi=doi,
                        openalex_id=item.get("id"),
                        arxiv_id=arxiv_id,
                        landing_page_url=primary_location.get("landing_page_url"),
                        pdf_url=primary_location.get("pdf_url"),
                        source_tags=["openalex"],
                    )
                )
                if len(candidates) >= max_results:
                    break

            cursor = (payload.get("meta") or {}).get("next_cursor")
            if not cursor:
                break

        return candidates

    async def fetch_paper_content(self, paper: PaperMetadata, benchmark_name: str) -> PaperContent:
        """Fetch benchmark-specific snippets for a paper."""

        if paper.arxiv_id:
            arxiv_content = await self.fetch_arxiv_source_content(paper.arxiv_id, benchmark_name)
            if arxiv_content and arxiv_content.snippets:
                return arxiv_content

        pdf_url = await self.resolve_pdf_url(paper)
        if pdf_url:
            pdf_content = await self.fetch_pdf_content(pdf_url, benchmark_name)
            if pdf_content and pdf_content.snippets:
                return pdf_content

        if paper.landing_page_url:
            html_content = await self.fetch_html_content(paper.landing_page_url, benchmark_name)
            if html_content and html_content.snippets:
                return html_content

        fallback_text = paper.abstract or ""
        snippets = []
        if fallback_text:
            snippets.append(EvidenceSnippet(label="abstract", text=fallback_text))
        return PaperContent(
            source_kind="abstract_only",
            snippets=snippets,
            raw_text_length=len(fallback_text),
        )

    async def resolve_pdf_url(self, paper: PaperMetadata) -> str | None:
        """Resolve the best PDF URL for a paper."""

        if paper.pdf_url:
            return paper.pdf_url

        if paper.arxiv_id:
            return f"https://arxiv.org/pdf/{paper.arxiv_id}.pdf"

        landing_page_url = paper.landing_page_url
        if not landing_page_url:
            return None

        try:
            html = await self.fetch_url_text(landing_page_url)
        except httpx.HTTPError:
            return None
        return extract_pdf_url_from_html(html, landing_page_url)

    async def fetch_arxiv_source_content(self, arxiv_id: str, benchmark_name: str) -> PaperContent | None:
        """Download arXiv source and extract benchmark-specific snippets."""

        url = f"https://arxiv.org/e-print/{arxiv_id}"
        try:
            source_bytes = await self.fetch_url_bytes(url)
        except httpx.HTTPError:
            return None
        return await asyncio.to_thread(
            self._extract_arxiv_source_content,
            source_bytes,
            benchmark_name,
        )

    def _extract_arxiv_source_content(self, source_bytes: bytes, benchmark_name: str) -> PaperContent | None:
        """Parse arXiv LaTeX sources into benchmark-specific snippets."""

        try:
            archive = tarfile.open(fileobj=io.BytesIO(source_bytes), mode="r:gz")
        except tarfile.ReadError:
            try:
                archive = tarfile.open(fileobj=io.BytesIO(source_bytes), mode="r:")
            except tarfile.ReadError:
                return None

        pattern = build_benchmark_regex(benchmark_name)
        snippets: list[EvidenceSnippet] = []
        raw_text_length = 0
        for member in archive.getmembers():
            if not member.isfile():
                continue
            if not member.name.endswith(LATEX_FILE_SUFFIXES):
                continue
            extracted = archive.extractfile(member)
            if extracted is None:
                continue
            raw_text = extracted.read().decode("utf-8", errors="ignore")
            raw_text_length += len(raw_text)

            for index, snippet_text in enumerate(extract_latex_table_snippets(raw_text, pattern), start=1):
                snippets.append(
                    EvidenceSnippet(
                        label=f"{member.name}:table{index}",
                        text=snippet_text,
                    )
                )

            textish = latex_to_textish(raw_text)
            for index, snippet_text in enumerate(extract_text_windows(textish, pattern), start=1):
                snippets.append(
                    EvidenceSnippet(
                        label=f"{member.name}:match{index}",
                        text=snippet_text,
                    )
                )

        deduped = dedupe_snippets(snippets)
        if not deduped:
            return None
        return PaperContent(
            source_kind="arxiv_tex",
            snippets=deduped,
            raw_text_length=raw_text_length,
        )

    async def fetch_pdf_content(self, pdf_url: str, benchmark_name: str) -> PaperContent | None:
        """Download a PDF and extract benchmark-specific page snippets."""

        try:
            pdf_bytes = await self.fetch_url_bytes(pdf_url)
        except httpx.HTTPError:
            return None
        return await asyncio.to_thread(
            self._extract_pdf_content,
            pdf_bytes,
            benchmark_name,
        )

    def _extract_pdf_content(self, pdf_bytes: bytes, benchmark_name: str) -> PaperContent | None:
        """Extract benchmark-specific snippets from PDF text."""

        try:
            document = fitz.open(stream=pdf_bytes, filetype="pdf")
        except RuntimeError:
            return None

        pattern = build_benchmark_regex(benchmark_name)
        page_texts: list[str] = []
        matched_pages: set[int] = set()

        for page_number in range(len(document)):
            page = document.load_page(page_number)
            text = page.get_text("text")
            page_texts.append(text)
            if pattern.search(text):
                matched_pages.add(page_number)
                if page_number > 0:
                    matched_pages.add(page_number - 1)
                if page_number + 1 < len(document):
                    matched_pages.add(page_number + 1)

        if not matched_pages:
            return None

        snippets = [
            EvidenceSnippet(
                label=f"page {page_number + 1}",
                text=normalize_whitespace(page_texts[page_number]),
            )
            for page_number in sorted(matched_pages)[:MAX_SNIPPETS_PER_PAPER]
            if normalize_whitespace(page_texts[page_number])
        ]
        deduped = dedupe_snippets(snippets)
        if not deduped:
            return None

        return PaperContent(
            source_kind="pdf",
            snippets=deduped,
            raw_text_length=sum(len(text) for text in page_texts),
        )

    async def fetch_html_content(self, url: str, benchmark_name: str) -> PaperContent | None:
        """Fallback HTML extraction when no PDF is available."""

        try:
            html = await self.fetch_url_text(url)
        except httpx.HTTPError:
            return None

        soup = BeautifulSoup(html, "lxml")
        text = normalize_whitespace(soup.get_text("\n"))
        snippets = [
            EvidenceSnippet(label="html", text=snippet)
            for snippet in extract_text_windows(text, build_benchmark_regex(benchmark_name))
        ]
        deduped = dedupe_snippets(snippets)
        if not deduped:
            return None
        return PaperContent(
            source_kind="html",
            snippets=deduped,
            raw_text_length=len(text),
        )

    async def fetch_url_bytes(self, url: str) -> bytes:
        """Fetch a URL with simple file-based caching."""

        cache_path = self.cache_dir / f"{hashlib.sha256(url.encode()).hexdigest()}.bin"
        if cache_path.exists():
            return cache_path.read_bytes()

        response = await self.http_client.get(url, follow_redirects=True, timeout=60.0)
        response.raise_for_status()
        payload = response.content
        cache_path.write_bytes(payload)
        return payload

    async def fetch_url_text(self, url: str) -> str:
        """Fetch text content with simple file-based caching."""

        cache_path = self.cache_dir / f"{hashlib.sha256(url.encode()).hexdigest()}.txt"
        if cache_path.exists():
            return cache_path.read_text()

        response = await self.http_client.get(url, follow_redirects=True, timeout=60.0)
        response.raise_for_status()
        payload = response.text
        cache_path.write_text(payload)
        return payload


def extract_pdf_url_from_html(html: str, base_url: str) -> str | None:
    """Find a likely PDF link on a landing page."""

    soup = BeautifulSoup(html, "lxml")

    meta_pdf = soup.find("meta", attrs={"name": "citation_pdf_url"})
    if meta_pdf and meta_pdf.get("content"):
        return urljoin(base_url, meta_pdf["content"])

    for anchor in soup.find_all("a", href=True):
        href = anchor["href"]
        if ".pdf" not in href.lower():
            continue
        return urljoin(base_url, href)

    return None
