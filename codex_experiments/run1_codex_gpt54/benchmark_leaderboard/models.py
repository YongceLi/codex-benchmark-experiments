from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field, HttpUrl


class Paper(BaseModel):
    paper_id: str
    title: str
    abstract: str | None = None
    year: int | None = None
    arxiv_id: str | None = None
    doi: str | None = None
    url: str | None = None
    pdf_url: str | None = None
    citation_count: int | None = None
    venue: str | None = None

    @property
    def display_url(self) -> str | None:
        return self.url or (f"https://arxiv.org/abs/{self.arxiv_id}" if self.arxiv_id else None)


class BenchmarkResult(BaseModel):
    benchmark: str
    method: str
    metric: str
    score: float
    unit: str = "%"
    paper_title: str
    paper_year: int | None = None
    paper_url: str | None = None
    source_paper_id: str
    evidence: str
    confidence: float = 0.5
    notes: list[str] = Field(default_factory=list)


class ScanNote(BaseModel):
    paper_title: str
    paper_url: str | None = None
    message: str


class ScannedPaper(BaseModel):
    paper: Paper
    results: list[BenchmarkResult] = Field(default_factory=list)
    notes: list[ScanNote] = Field(default_factory=list)
    benchmark_mentions: int = 0


@dataclass(slots=True)
class WorkflowState:
    benchmark_name: str
    benchmark_paper: Paper | None = None
    citations: list[Paper] = field(default_factory=list)
    scanned_papers: list[ScannedPaper] = field(default_factory=list)
    extracted_results: list[BenchmarkResult] = field(default_factory=list)
    scan_notes: list[ScanNote] = field(default_factory=list)
    markdown: str | None = None
    output_path: Path | None = None
    generated_on: date = field(default_factory=date.today)


@dataclass(slots=True)
class WorkflowConfig:
    benchmark_name: str
    output_path: Path
    diagram_path: Path
    fixture_dir: Path | None = None
    max_citations: int = 200
    requests_per_second: int = 20
    timeout_seconds: float = 30.0
    llm_model: str | None = None
    openai_api_key: str | None = None

