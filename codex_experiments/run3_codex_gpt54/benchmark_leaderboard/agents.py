"""Pydantic AI agents and validation helpers for paper extraction."""

from __future__ import annotations

import os
import re
from typing import Iterable

from pydantic_ai import Agent
from pydantic_ai.models.openai import OpenAIChatModel
from pydantic_ai.providers.openai import OpenAIProvider

from .models import PaperContent, PaperExtraction, PaperMetadata
from .sources import normalize_title, normalize_whitespace

EXTRACTION_INSTRUCTIONS = """
You extract benchmark leaderboard entries from paper excerpts.

Rules:
- Use only the provided paper metadata and snippets.
- Only include methods proposed by the current paper itself.
- Exclude baselines, reproduced prior work, and rows explicitly attributed to other papers.
- Exclude ablation rows unless they are clearly final named variants of the paper's own method
  and necessary to distinguish materially different reported systems such as different backbone models.
- Prefer overall benchmark scores over per-subtask or per-question-type scores.
- If the paper reports a benchmark variant or split such as LongMemEval-S, record that exact label.
- If the paper only gives relative improvements and no absolute score, do not create entries.
- Be conservative. If support is weak, return no entries and explain why.
- Copy evidence_quote verbatim from the provided snippets, including the numeric score.
- evidence_location must match one of the snippet labels exactly.
""".strip()

BASELINE_TERMS = {
    "baseline",
    "full-context",
    "full context",
    "full-conversation",
    "full conversation",
    "conversation summaries",
    "conversation summary",
    "memgpt",
    "rag",
}


def build_openai_compatible_model() -> OpenAIChatModel:
    """Create a Pydantic AI model from the provided LLM environment variables."""

    raw_model = (os.getenv("LLM_MODEL") or "openai/gpt-5-mini").strip()
    model_name = raw_model.split("/", 1)[-1]
    api_base = (os.getenv("LLM_API_BASE") or "").strip() or None
    api_key = (os.getenv("LLM_API_KEY") or "").strip() or None
    provider = OpenAIProvider(base_url=api_base, api_key=api_key)
    return OpenAIChatModel(model_name, provider=provider)


def normalize_for_match(text: str) -> str:
    """Normalize text for approximate substring checks."""

    return re.sub(r"\s+", " ", text).strip().lower()


def method_matches_proposed_names(method_name: str, proposed_names: Iterable[str]) -> bool:
    """Allow small suffix differences like model names while rejecting obvious baselines."""

    normalized_method = normalize_title(method_name)
    if not normalized_method:
        return False

    for proposed_name in proposed_names:
        normalized_proposed = normalize_title(proposed_name)
        if not normalized_proposed:
            continue
        if normalized_proposed in normalized_method or normalized_method in normalized_proposed:
            return True
    return False


def normalize_benchmark_label(label: str, benchmark_name: str) -> str:
    """Normalize benchmark labels so simple variants compare cleanly."""

    cleaned = label.replace("$", "")
    cleaned = cleaned.replace("{", "").replace("}", "")
    cleaned = cleaned.replace("_", "-")
    cleaned = cleaned.replace("\\", "")
    cleaned = re.sub(r"\s+", "", cleaned)

    benchmark_pattern = re.compile(re.escape(benchmark_name), re.IGNORECASE)
    match = benchmark_pattern.match(cleaned)
    if not match:
        return normalize_whitespace(label)

    suffix = cleaned[match.end():].strip("-")
    if not suffix:
        return benchmark_name
    if len(suffix) <= 4:
        return f"{benchmark_name}-{suffix.upper()}"
    return normalize_whitespace(label)


def is_valid_benchmark_variant(label: str, benchmark_name: str) -> bool:
    """Allow the benchmark itself or short suffix variants like LongMemEval-S."""

    benchmark = benchmark_name
    if label == benchmark:
        return True
    return bool(re.fullmatch(rf"{re.escape(benchmark)}-[A-Za-z0-9]{{1,4}}", label))


def leaderboard_eligible(label: str, metric_name: str | None, setting_notes: str | None, benchmark_name: str) -> bool:
    """Reject retrieval-only or subtask-only entries that are not benchmark leaderboard rows."""

    metric_lower = (metric_name or "").lower()
    notes_lower = (setting_notes or "").lower()
    label_lower = label.lower()

    if not is_valid_benchmark_variant(label, benchmark_name):
        return False
    if any(token in metric_lower for token in ("hit@", "mrr", "ndcg", "retrieval recall", "recall@", "precision@")):
        return False
    if any(token in notes_lower for token in ("question type", "granularity", "retrieval recall")):
        return False
    if any(token in label_lower for token in ("granularity", "multi-session)", "temporal-reasoning", "retrieval recall")):
        return False
    return True


class PaperExtractionService:
    """Wraps the pydantic-ai agent and applies conservative post-validation."""

    def __init__(self):
        self.agent = Agent(
            build_openai_compatible_model(),
            output_type=PaperExtraction,
            instructions=EXTRACTION_INSTRUCTIONS,
            retries=1,
            output_retries=2,
            max_concurrency=4,
        )

    async def extract(
        self,
        benchmark_name: str,
        paper: PaperMetadata,
        content: PaperContent,
    ) -> tuple[PaperExtraction, list[str]]:
        """Run structured extraction and validate the returned rows."""

        prompt = self._build_prompt(benchmark_name, paper, content)
        result = await self.agent.run(prompt)
        return self.validate_extraction(
            extraction=result.output,
            benchmark_name=benchmark_name,
            paper=paper,
            content=content,
        )

    def _build_prompt(
        self,
        benchmark_name: str,
        paper: PaperMetadata,
        content: PaperContent,
    ) -> str:
        """Assemble the extraction prompt with labeled snippets."""

        lines = [
            f"Target benchmark: {benchmark_name}",
            f"Paper title: {paper.title}",
            f"Paper year: {paper.year or 'unknown'}",
        ]
        if paper.abstract:
            lines.extend(
                [
                    "Paper abstract:",
                    paper.abstract,
                ]
            )
        lines.append(f"Fetched source kind: {content.source_kind}")
        lines.append("Snippets:")
        for snippet in content.snippets:
            lines.append(f"[{snippet.label}]")
            lines.append(snippet.text)
            lines.append("")
        return "\n".join(lines).strip()

    def validate_extraction(
        self,
        extraction: PaperExtraction,
        benchmark_name: str,
        paper: PaperMetadata,
        content: PaperContent,
    ) -> tuple[PaperExtraction, list[str]]:
        """Drop unsupported rows so only evidence-backed results survive."""

        warnings: list[str] = []
        snippet_map = {snippet.label: snippet.text for snippet in content.snippets}
        all_snippet_text = "\n".join(snippet.text for snippet in content.snippets)
        normalized_all = normalize_for_match(all_snippet_text)

        cleaned_entries = []
        seen_keys: set[tuple[str, str, float, str]] = set()
        proposed_names = extraction.proposed_method_names

        for entry in extraction.entries:
            if entry.method_name.strip().lower().startswith("ours") and proposed_names:
                replacement = proposed_names[0]
                suffix = entry.method_name.strip()[4:]
                entry.method_name = f"{replacement}{suffix}"

            entry.benchmark_label = normalize_benchmark_label(entry.benchmark_label, benchmark_name)
            normalized_quote = normalize_for_match(entry.evidence_quote)
            source_text = snippet_map.get(entry.evidence_location, all_snippet_text)
            normalized_source = normalize_for_match(source_text)
            if normalized_quote not in normalized_source and normalized_quote not in normalized_all:
                warnings.append(
                    f"Dropped '{entry.method_name}' from '{paper.title}' because the evidence quote was not found in the fetched snippets."
                )
                continue

            numeric_token = re.search(r"\d+(?:\.\d+)?", entry.score_display or "")
            if numeric_token and numeric_token.group(0) not in entry.evidence_quote:
                if numeric_token.group(0) not in all_snippet_text:
                    warnings.append(
                    f"Dropped '{entry.method_name}' from '{paper.title}' because the score token was not found in the fetched snippets."
                    )
                    continue

            if not leaderboard_eligible(
                label=entry.benchmark_label,
                metric_name=entry.metric_name,
                setting_notes=entry.setting_notes,
                benchmark_name=benchmark_name,
            ):
                warnings.append(
                    f"Dropped '{entry.method_name}' from '{paper.title}' because it does not look like an overall benchmark leaderboard result."
                )
                continue

            method_lower = entry.method_name.strip().lower()
            if method_lower in BASELINE_TERMS or (
                "baseline" in method_lower and not method_matches_proposed_names(entry.method_name, proposed_names)
            ):
                warnings.append(
                    f"Dropped '{entry.method_name}' from '{paper.title}' because it looks like a baseline rather than the paper's own method."
                )
                continue

            if proposed_names and not method_matches_proposed_names(entry.method_name, proposed_names):
                warnings.append(
                    f"Dropped '{entry.method_name}' from '{paper.title}' because it does not match the paper's proposed method names."
                )
                continue

            key = (
                normalize_title(entry.method_name),
                normalize_title(entry.benchmark_label),
                round(entry.score, 6),
                entry.score_display,
            )
            if key in seen_keys:
                continue
            seen_keys.add(key)
            cleaned_entries.append(entry)

        cleaned = extraction.model_copy(deep=True)
        cleaned.entries = cleaned_entries
        if not cleaned_entries:
            cleaned.reports_absolute_numeric_results = False
            if not cleaned.mention_without_numeric_result_reason:
                cleaned.mention_without_numeric_result_reason = (
                    "No validated absolute numeric result for the paper's own method was found in the fetched snippets."
                )

        cleaned.notes = normalize_whitespace(cleaned.notes or "") or None
        return cleaned, warnings
