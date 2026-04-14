from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from pydantic import BaseModel, Field


@dataclass
class PaperRecord:
    arxiv_id: str
    title: str
    abstract: str
    categories: str = ""
    year: int | None = None
    abs_url: str = ""
    pdf_url: str = ""
    source_url: str = ""
    source: str = "snapshot"


@dataclass
class BenchmarkPaper:
    benchmark_name: str
    arxiv_id: str
    title: str
    abstract: str
    description: str
    year: int | None
    abs_url: str
    pdf_url: str
    source_url: str
    aliases: tuple[str, ...]
    original_title_normalized: str


@dataclass
class SourceBundle:
    arxiv_id: str
    files: dict[str, str]
    macros: dict[str, str]
    combined_text: str


@dataclass
class ParsedRow:
    raw: str
    cells: list[str]
    rule: bool = False


@dataclass
class ParsedTable:
    source_file: str
    caption: str
    label: str | None
    variant: str
    raw_block: str
    column_contexts: list[str]
    rows: list[ParsedRow]


@dataclass
class ExtractedResult:
    benchmark_variant: str
    metric_name: str
    metric_key: str
    method: str
    setting: str | None
    score: float
    score_display: str
    paper_title: str
    paper_arxiv_id: str
    year: int | None
    link: str
    evidence_file: str
    evidence_label: str | None
    evidence_snippet: str
    citation_confirmed: bool
    extraction_mode: str
    confidence: float


@dataclass
class PaperExtraction:
    paper: PaperRecord
    citation_confirmed: bool
    benchmark_mentions: int
    results: list[ExtractedResult] = field(default_factory=list)
    skip_reason: str | None = None


@dataclass
class LeaderboardSection:
    title: str
    metric_key: str
    variant: str
    metric_name: str
    entries: list[ExtractedResult]


@dataclass
class WorkflowState:
    benchmark_name: str
    benchmark_paper: BenchmarkPaper | None = None
    candidate_papers: list[PaperRecord] = field(default_factory=list)
    paper_extractions: list[PaperExtraction] = field(default_factory=list)
    leaderboard_sections: list[LeaderboardSection] = field(default_factory=list)
    output_path: Path | None = None


@dataclass
class WorkflowDeps:
    snapshot_path: Path
    output_dir: Path
    cache_dir: Path
    max_candidates: int = 80
    max_openalex_results: int = 50
    concurrency: int = 6
    openalex_mailto: str = "noreply@example.com"


@dataclass
class WorkflowRunResult:
    benchmark_name: str
    benchmark_paper: BenchmarkPaper
    candidate_count: int
    scanned_count: int
    extracted_count: int
    output_path: Path


class LLMResultRow(BaseModel):
    method: str | None = None
    setting: str | None = None
    benchmark_variant: str | None = None
    metric_name: str | None = None
    score: float | None = None
    evidence: str | None = None


class LLMResultPayload(BaseModel):
    rows: list[LLMResultRow] = Field(default_factory=list)
