from __future__ import annotations

import os
import re
from dataclasses import dataclass
from typing import Iterable

from pydantic import BaseModel

from benchmark_leaderboard.models import BenchmarkResult, Paper, ScanNote, ScannedPaper
from benchmark_leaderboard.utils import normalize_text

TABLE_ROW_RE = re.compile(
    r"^\s*(?P<method>[^|]+?)\s*\|\s*(?P<benchmark>[^|]+?)\s*\|\s*(?P<metric>[^|]+?)\s*\|\s*(?P<score>\d+(?:\.\d+)?)\s*%?\s*$"
)
SENTENCE_RE = re.compile(
    r"(?P<method>[A-Z][A-Za-z0-9+()/_\- ]{1,80}?)\s+"
    r"(?:achieves?|achieved|reaches?|reached|scores?|scored|obtains?|obtained)\s+"
    r"(?P<score>\d+(?:\.\d+)?)\s*%?"
    r"(?:\s+(?:accuracy|overall score|mean score))?"
    r"(?:[^.\n]{0,120}?)\bon\s+(?:the\s+)?(?P<benchmark>[A-Za-z0-9+_\- ]+)",
    re.IGNORECASE,
)
RESULT_FREE_RE = re.compile(r"\b(improvement|gain|drop|increase|decrease)\b", re.IGNORECASE)
SUBTASK_MARKERS = (
    "single session",
    "multi session",
    "knowledge update",
    "temporal reasoning",
    "preference",
    "assistant",
    "user",
)


class LLMResultRow(BaseModel):
    method: str
    benchmark: str
    metric: str
    score: float
    notes: list[str] = []


@dataclass(slots=True)
class ResultExtractor:
    llm_model: str | None = None
    openai_api_key: str | None = None

    def extract(self, paper: Paper, benchmark_name: str, text: str) -> ScannedPaper:
        matches = self._extract_structured_rows(paper, benchmark_name, text)
        mentions = self._count_mentions(benchmark_name, text)
        notes: list[ScanNote] = []
        if mentions and not matches:
            if RESULT_FREE_RE.search(text):
                message = (
                    "Benchmark mentioned, but the paper only states relative improvements or qualitative findings; "
                    "no absolute numeric result was extracted."
                )
            else:
                message = (
                    "Benchmark mentioned, but no numeric result could be extracted. "
                    "The score may only appear in a figure, image, or inaccessible table."
                )
            notes.append(ScanNote(paper_title=paper.title, paper_url=paper.display_url, message=message))
        return ScannedPaper(paper=paper, results=matches, notes=notes, benchmark_mentions=mentions)

    def _extract_structured_rows(self, paper: Paper, benchmark_name: str, text: str) -> list[BenchmarkResult]:
        results: list[BenchmarkResult] = []
        seen: set[tuple[str, str, float]] = set()
        for line in text.splitlines():
            stripped = line.strip()
            if not stripped:
                continue

            row_match = TABLE_ROW_RE.match(stripped)
            if row_match:
                benchmark = row_match.group("benchmark").strip()
                if not self._benchmark_matches(benchmark_name, benchmark):
                    continue
                if self._is_subtask_row(row_match.group("method")):
                    continue
                result = self._build_result(
                    paper=paper,
                    benchmark=benchmark_name,
                    method=row_match.group("method").strip(),
                    metric=row_match.group("metric").strip(),
                    score=float(row_match.group("score")),
                    evidence=stripped,
                    confidence=0.95,
                )
                key = (normalize_text(result.method), normalize_text(result.metric), result.score)
                if key not in seen:
                    seen.add(key)
                    results.append(result)
                continue

            sentence_match = SENTENCE_RE.search(stripped)
            if sentence_match:
                benchmark = sentence_match.group("benchmark").strip()
                if not self._benchmark_matches(benchmark_name, benchmark):
                    continue
                method = sentence_match.group("method").strip()
                if self._is_subtask_row(method):
                    continue
                result = self._build_result(
                    paper=paper,
                    benchmark=benchmark_name,
                    method=method,
                    metric="Accuracy",
                    score=float(sentence_match.group("score")),
                    evidence=stripped,
                    confidence=0.7,
                )
                key = (normalize_text(result.method), normalize_text(result.metric), result.score)
                if key not in seen:
                    seen.add(key)
                    results.append(result)

        if not results and self.openai_api_key and self.llm_model:
            return results + self._extract_with_llm(paper, benchmark_name, text)
        return results

    def _build_result(
        self,
        *,
        paper: Paper,
        benchmark: str,
        method: str,
        metric: str,
        score: float,
        evidence: str,
        confidence: float,
    ) -> BenchmarkResult:
        return BenchmarkResult(
            benchmark=benchmark,
            method=method,
            metric=self._canonical_metric(metric),
            score=score,
            paper_title=paper.title,
            paper_year=paper.year,
            paper_url=paper.display_url,
            source_paper_id=paper.paper_id,
            evidence=evidence,
            confidence=confidence,
        )

    def _canonical_metric(self, metric: str) -> str:
        normalized = normalize_text(metric)
        if "accuracy" in normalized or "overall score" in normalized or normalized == "score":
            return "Accuracy"
        return metric.strip().title()

    def _benchmark_matches(self, expected: str, found: str) -> bool:
        expected_normalized = normalize_text(expected)
        found_normalized = normalize_text(found)
        return found_normalized == expected_normalized

    def _count_mentions(self, benchmark_name: str, text: str) -> int:
        return text.casefold().count(benchmark_name.casefold())

    def _is_subtask_row(self, method: str) -> bool:
        match = re.search(r"\(([^)]+)\)", method)
        if not match:
            return False
        detail = normalize_text(match.group(1))
        return any(marker in detail for marker in SUBTASK_MARKERS)

    def _extract_with_llm(self, paper: Paper, benchmark_name: str, text: str) -> list[BenchmarkResult]:
        try:
            from openai import OpenAI
        except ImportError:  # pragma: no cover - dependency is available in this workspace
            return []

        client = OpenAI(api_key=self.openai_api_key)
        prompt = (
            "Extract benchmark result rows from the text below. "
            f"Only keep rows for benchmark {benchmark_name!r}. "
            "Return method, benchmark, metric, score, and notes."
        )
        try:
            response = client.responses.parse(
                model=self.llm_model,
                input=[
                    {"role": "system", "content": prompt},
                    {"role": "user", "content": text[:12000]},
                ],
                text_format=list[LLMResultRow],
            )
        except Exception:
            return []

        rows = response.output_parsed or []
        results: list[BenchmarkResult] = []
        for row in rows:
            if not self._benchmark_matches(benchmark_name, row.benchmark):
                continue
            results.append(
                self._build_result(
                    paper=paper,
                    benchmark=benchmark_name,
                    method=row.method,
                    metric=row.metric,
                    score=row.score,
                    evidence="LLM extraction",
                    confidence=0.6,
                )
            )
        return results
