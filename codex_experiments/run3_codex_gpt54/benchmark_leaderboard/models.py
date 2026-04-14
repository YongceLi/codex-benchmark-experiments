"""Shared models for benchmark leaderboard generation."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from pydantic import BaseModel, Field


def _default_list() -> list[str]:
    return []


class PaperMetadata(BaseModel):
    """Normalized paper metadata gathered from discovery sources."""

    title: str
    authors: list[str] = Field(default_factory=_default_list)
    year: int | None = None
    abstract: str | None = None
    venue: str | None = None
    doi: str | None = None
    openalex_id: str | None = None
    arxiv_id: str | None = None
    landing_page_url: str | None = None
    pdf_url: str | None = None
    source_tags: list[str] = Field(default_factory=_default_list)
    discovery_score: float = 0.0


class BenchmarkSeed(BaseModel):
    """Best-effort description of the benchmark paper."""

    benchmark_name: str
    description: str | None = None
    canonical_paper_title: str | None = None
    canonical_paper_year: int | None = None
    canonical_paper_link: str | None = None
    canonical_arxiv_id: str | None = None


class EvidenceSnippet(BaseModel):
    """Benchmark-related excerpt from a paper source."""

    label: str
    text: str


class PaperContent(BaseModel):
    """Fetched paper content distilled to benchmark-specific snippets."""

    source_kind: str
    snippets: list[EvidenceSnippet] = Field(default_factory=list)
    raw_text_length: int = 0


class ExtractedLeaderboardEntry(BaseModel):
    """A leaderboard row extracted from a single paper."""

    method_name: str
    benchmark_label: str
    score: float
    score_display: str
    metric_name: str | None = None
    unit: str | None = None
    higher_is_better: bool | None = None
    setting_notes: str | None = None
    evidence_quote: str
    evidence_location: str


class PaperExtraction(BaseModel):
    """Structured extraction for a single paper."""

    paper_mentions_benchmark: bool
    reports_absolute_numeric_results: bool
    proposed_method_names: list[str] = Field(default_factory=list)
    entries: list[ExtractedLeaderboardEntry] = Field(default_factory=list)
    mention_without_numeric_result_reason: str | None = None
    notes: str | None = None


class PaperAnalysis(BaseModel):
    """Metadata, fetched content, and extracted results for one paper."""

    paper: PaperMetadata
    content_source: str
    source_link: str
    extraction: PaperExtraction
    validation_warnings: list[str] = Field(default_factory=list)


class LeaderboardRow(BaseModel):
    """Rendered leaderboard row enriched with paper metadata."""

    method_name: str
    benchmark_label: str
    score: float
    score_display: str
    metric_name: str | None = None
    unit: str | None = None
    higher_is_better: bool | None = None
    setting_notes: str | None = None
    paper_title: str
    paper_year: int | None = None
    paper_link: str


class MentionOnlyPaper(BaseModel):
    """Paper that mentions the benchmark without a usable absolute result."""

    title: str
    year: int | None = None
    link: str
    reason: str


class MarkdownReport(BaseModel):
    """Final rendered report and destination path."""

    output_path: Path
    markdown: str


@dataclass
class PipelineState:
    """Mutable graph state shared across workflow steps."""

    benchmark_name: str = ""
    generated_report_path: Path | None = None
    benchmark_seed: BenchmarkSeed | None = None
    candidates: list[PaperMetadata] = field(default_factory=list)
    analyses: list[PaperAnalysis] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
