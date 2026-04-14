from __future__ import annotations

import asyncio
import os
import re
from typing import Iterable

from pydantic_ai import Agent

from .arxiv import collapse_whitespace, normalize_text
from .latex import extract_first_number, extract_tables
from .models import (
    BenchmarkPaper,
    ExtractedResult,
    LLMResultPayload,
    PaperExtraction,
    PaperRecord,
    ParsedRow,
    ParsedTable,
    SourceBundle,
)

POSITIVE_METRIC_HINTS = (
    "acc",
    "accuracy",
    "score",
    "llm judge",
    "meteor",
    "bert",
    "f1",
    "em",
    "exact",
    "recall",
    "top-5",
    "top 5",
    "top-10",
    "top 10",
)
NEGATIVE_METRIC_HINTS = (
    "latency",
    "token",
    "context",
    "time",
    "iqr",
    "precision",
    "cost",
    "memory",
    "delta",
)
DESCRIPTOR_HINTS = ("method", "model", "retriever", "setting", "llm", "memory")
BASELINE_HINTS = (
    "no history",
    "long context",
    "full-context",
    "full context",
    "oracle",
)
GENERIC_ALIAS_BLACKLIST = {
    "llm",
    "llms",
    "rag",
    "ir",
    "kg",
    "kgs",
    "acl",
    "iclr",
    "neurips",
    "icml",
    "emnlp",
    "large language models",
    "large language model",
    "retrieval augmented generation",
    "retrieval-augmented generation",
}


def format_score(score: float) -> str:
    return f"{score:.2f}".rstrip("0").rstrip(".") + "%"


def _has_hint(text: str, hint: str) -> bool:
    padded = f" {text} "
    return f" {hint} " in padded


def discover_method_aliases(paper: PaperRecord, bundle: SourceBundle) -> list[str]:
    aliases: list[str] = []
    title_parts = [part.strip() for part in re.split(r"\s*:\s*", paper.title) if part.strip()]
    if title_parts:
        aliases.append(title_parts[0].split(" - ", 1)[0].strip())
    if len(title_parts) > 1:
        method_phrase = re.split(r"\b(?:for|with|via|using|towards)\b", title_parts[1], maxsplit=1, flags=re.I)[0].strip()
        if method_phrase:
            aliases.append(method_phrase)
            acronym = "".join(word[0] for word in re.findall(r"[A-Za-z]+", method_phrase) if word.lower() not in {"and", "the", "a", "an", "of", "for"})
            if 2 <= len(acronym) <= 10:
                aliases.append(acronym.upper())

    abstract_slice = bundle.combined_text[:120000]
    for pattern in (
        r"\bpropose\s+\\textbf\{([^{}]+)\}\s+\(\\textbf\{([^{}]+)\}\)",
        r"\bpropose\s+\*\*([^*]+)\*\*\s+\(\*\*([^*]+)\*\*\)",
        r"\bpropose\s+([A-Za-z][A-Za-z0-9 \-]+?)\s+\(([A-Z][A-Z0-9\-]{1,12})\)",
        r"\b(?:propose|introduce)\s+([A-Za-z][A-Za-z0-9 \-]{3,60})\s+\(([A-Z][A-Z0-9\-]{1,12})\)",
    ):
        for match in re.finditer(pattern, abstract_slice, re.I):
            aliases.extend(part.strip() for part in match.groups() if part and len(part.strip()) <= 80)

    unique: list[str] = []
    seen: set[str] = set()
    for alias in aliases:
        normalized = normalize_text(alias)
        if not normalized:
            continue
        if normalized in GENERIC_ALIAS_BLACKLIST:
            continue
        if len(normalized.split()) > 6:
            continue
        if normalized in seen:
            continue
        if alias.isupper() and alias.lower() in GENERIC_ALIAS_BLACKLIST:
            continue
        seen.add(normalized)
        unique.append(alias)
    return unique


def detect_citation_signal(bundle: SourceBundle, benchmark: BenchmarkPaper) -> bool:
    lowered = bundle.combined_text.lower()
    benchmark_norm = benchmark.benchmark_name.lower()
    if benchmark.arxiv_id in lowered:
        return True
    if benchmark.original_title_normalized and benchmark.original_title_normalized in normalize_text(bundle.combined_text):
        return True
    cite_patterns = (
        rf"\\cite[t|p]?{{[^}}]*{re.escape(benchmark_norm)}[^}}]*}}",
        rf"\\bibitem{{[^}}]*{re.escape(benchmark_norm)}[^}}]*}}",
        rf"title\s*=\s*{{[^}}]*{re.escape(benchmark_norm)}[^}}]*}}",
    )
    return any(re.search(pattern, lowered) for pattern in cite_patterns)


def count_benchmark_mentions(bundle: SourceBundle, benchmark: BenchmarkPaper) -> int:
    return bundle.combined_text.lower().count(benchmark.benchmark_name.lower())


def extract_results_from_bundle(
    paper: PaperRecord,
    benchmark: BenchmarkPaper,
    bundle: SourceBundle,
) -> PaperExtraction:
    citation_confirmed = detect_citation_signal(bundle, benchmark)
    mention_count = count_benchmark_mentions(bundle, benchmark)
    aliases = discover_method_aliases(paper, bundle)
    tables = extract_tables(bundle, benchmark.benchmark_name)

    results: list[ExtractedResult] = []
    for table in tables:
        results.extend(_extract_from_table(table, paper, aliases, citation_confirmed))

    if not results:
        llm_results = _llm_fallback(table_candidates=tables[:3], paper=paper, aliases=aliases)
        if llm_results:
            results.extend(
                _convert_llm_results(llm_results, paper=paper, citation_confirmed=citation_confirmed)
            )

    unique_results = _deduplicate_results(results)
    return PaperExtraction(
        paper=paper,
        citation_confirmed=citation_confirmed,
        benchmark_mentions=mention_count,
        results=unique_results,
        skip_reason=None if unique_results else "No verifiable benchmark table rows found.",
    )


def _extract_from_table(
    table: ParsedTable,
    paper: PaperRecord,
    aliases: list[str],
    citation_confirmed: bool,
) -> list[ExtractedResult]:
    score_columns = _score_columns(table.column_contexts, table.variant)
    if not score_columns:
        return _extract_column_oriented_results(table, paper, aliases, citation_confirmed)
    score_columns = _prefer_aggregate_columns(score_columns, table.column_contexts)

    results: list[ExtractedResult] = []
    row_matches: list[tuple[ParsedRow, str, str | None, int]] = []
    for row in table.rows:
        if row.rule or not _row_has_data(row):
            continue
        method_text, setting_text = _build_method_and_setting(row, table.column_contexts, aliases)
        row_matches.append((row, method_text, setting_text, _row_match_score(method_text, setting_text, aliases)))

    has_alias_match = any(match_score >= 2 for _, _, _, match_score in row_matches)
    for row, method_text, setting_text, match_score in row_matches:
        if has_alias_match and match_score < 2:
            continue
        if not has_alias_match and match_score <= 0:
            continue
        for column_index, metric_name, column_score in score_columns:
            if column_index >= len(row.cells):
                continue
            numeric_value = extract_first_number(row.cells[column_index])
            if numeric_value is None:
                continue
            score = _normalize_score(numeric_value, row.cells[column_index], metric_name)
            if score is None:
                continue
            score_display = format_score(score)
            results.append(
                ExtractedResult(
                    benchmark_variant=table.variant,
                    metric_name=metric_name,
                    metric_key=f"{table.variant}::{metric_name}",
                    method=method_text,
                    setting=setting_text,
                    score=score,
                    score_display=score_display,
                    paper_title=paper.title,
                    paper_arxiv_id=paper.arxiv_id,
                    year=paper.year,
                    link=paper.abs_url,
                    evidence_file=table.source_file,
                    evidence_label=table.label,
                    evidence_snippet=_row_evidence(table, row),
                    citation_confirmed=citation_confirmed,
                    extraction_mode="heuristic",
                    confidence=min(0.99, 0.55 + 0.1 * match_score + 0.04 * column_score),
                )
            )
    return results


def _extract_column_oriented_results(
    table: ParsedTable,
    paper: PaperRecord,
    aliases: list[str],
    citation_confirmed: bool,
) -> list[ExtractedResult]:
    normalized_aliases = [normalize_text(alias) for alias in aliases]
    target_columns = [
        (index, context)
        for index, context in enumerate(table.column_contexts)
        if any(alias and alias in normalize_text(context) for alias in normalized_aliases)
    ]
    if not target_columns:
        return []

    overall_rows = [
        row for row in table.rows
        if not row.rule and row.cells and any(token in normalize_text(row.cells[0]) for token in ("overall", "avg", "average", "score"))
    ]
    if not overall_rows:
        return []

    results: list[ExtractedResult] = []
    for row in overall_rows:
        row_metric_name = _column_metric_name(row.cells[0], table)
        for column_index, context in target_columns:
            if column_index >= len(row.cells):
                continue
            numeric_value = extract_first_number(row.cells[column_index])
            if numeric_value is None:
                continue
            score = _normalize_score(numeric_value, row.cells[column_index], row_metric_name)
            if score is None:
                continue
            method = next((alias for alias in aliases if normalize_text(alias) in normalize_text(context)), aliases[0] if aliases else context)
            setting = context.replace(method, "").strip(" ()|-") or None
            results.append(
                ExtractedResult(
                    benchmark_variant=table.variant,
                    metric_name=row_metric_name,
                    metric_key=f"{table.variant}::{row_metric_name}",
                    method=method,
                    setting=setting,
                    score=score,
                    score_display=format_score(score),
                    paper_title=paper.title,
                    paper_arxiv_id=paper.arxiv_id,
                    year=paper.year,
                    link=paper.abs_url,
                    evidence_file=table.source_file,
                    evidence_label=table.label,
                    evidence_snippet=_row_evidence(table, row),
                    citation_confirmed=citation_confirmed,
                    extraction_mode="heuristic-column",
                    confidence=0.78,
                )
            )
    return results


def _column_metric_name(row_label: str, table: ParsedTable) -> str:
    label = collapse_whitespace(row_label)
    label_norm = normalize_text(label)
    if label_norm.startswith("overall"):
        return label
    if "accuracy" in table.caption.lower() or "acc" in table.raw_block.lower():
        return "Accuracy"
    return "Score"


def _score_columns(column_contexts: list[str], benchmark_variant: str | None = None) -> list[tuple[int, str, int]]:
    scored: list[tuple[int, str, int]] = []
    variant_norm = normalize_text(benchmark_variant or "")
    benchmark_specific: list[tuple[int, str, int]] = []
    for index, context in enumerate(column_contexts):
        context_norm = normalize_text(context)
        if not context_norm:
            continue
        score = 0
        if any(_has_hint(context_norm, token) for token in POSITIVE_METRIC_HINTS):
            score += 5
        if any(_has_hint(context_norm, token) for token in NEGATIVE_METRIC_HINTS):
            score -= 6
        if _has_hint(context_norm, "acc") or _has_hint(context_norm, "accuracy"):
            score += 4
        if _has_hint(context_norm, "score") or _has_hint(context_norm, "avg") or _has_hint(context_norm, "overall"):
            score += 3
        if _has_hint(context_norm, "recall"):
            score += 2
        if score > 0:
            item = (index, _canonical_metric_name(context), score)
            scored.append(item)
            if variant_norm and variant_norm in context_norm:
                benchmark_specific.append(item)
    return benchmark_specific or scored


def _prefer_aggregate_columns(
    score_columns: list[tuple[int, str, int]],
    column_contexts: list[str],
) -> list[tuple[int, str, int]]:
    aggregate_tokens = ("overall", "avg", "average", "score")
    aggregate = [
        column
        for column in score_columns
        if any(_has_hint(normalize_text(column_contexts[column[0]]), token) for token in aggregate_tokens)
    ]
    return aggregate or score_columns


def _canonical_metric_name(context: str) -> str:
    lowered = context.lower()
    if "accuracy" in lowered or "acc" in lowered:
        return "Accuracy"
    if "llm judge" in lowered:
        return "LLM Judge"
    if "recall" in lowered:
        return "Recall"
    if "f1" in lowered:
        return "F1"
    if "meteor" in lowered:
        return "METEOR"
    if "bert" in lowered:
        return "BERTScore"
    if "score" in lowered:
        return "Score"
    return collapse_whitespace(context) or "Score"


def _row_has_data(row: ParsedRow) -> bool:
    return sum(1 for cell in row.cells if extract_first_number(cell) is not None) > 0


def _build_method_and_setting(
    row: ParsedRow,
    column_contexts: list[str],
    aliases: list[str] | None = None,
) -> tuple[str, str | None]:
    descriptor_indexes = _descriptor_indexes(column_contexts, len(row.cells))
    descriptors = [row.cells[idx] for idx in descriptor_indexes if idx < len(row.cells) and row.cells[idx]]
    if not descriptors:
        return ("Unknown", None)
    method_index = 0
    if aliases:
        normalized_aliases = [normalize_text(alias) for alias in aliases]
        for index, descriptor in enumerate(descriptors):
            descriptor_norm = normalize_text(descriptor)
            if any(alias and alias in descriptor_norm for alias in normalized_aliases):
                method_index = index
                break
    method = descriptors[method_index]
    extra = [value for index, value in enumerate(descriptors) if index != method_index and value and value != method]
    setting = " | ".join(extra) if extra else None
    return (method, setting)


def _descriptor_indexes(column_contexts: list[str], row_width: int) -> list[int]:
    indexes = [
        index
        for index, context in enumerate(column_contexts)
        if any(_has_hint(normalize_text(context), token) for token in DESCRIPTOR_HINTS)
    ]
    if indexes:
        return indexes
    for index, context in enumerate(column_contexts):
        context_norm = normalize_text(context)
        if any(_has_hint(context_norm, token) for token in POSITIVE_METRIC_HINTS):
            return list(range(index))
    return list(range(min(2, row_width)))


def _row_match_score(method_text: str, setting_text: str | None, aliases: list[str]) -> int:
    haystack = normalize_text(" ".join(filter(None, [method_text, setting_text])))
    score = 0
    for alias in aliases:
        alias_norm = normalize_text(alias)
        if alias_norm and alias_norm in haystack:
            score = max(score, 3 if alias_norm == haystack else 2)
    lowered = haystack.lower()
    if "ours" in lowered:
        score = max(score, 2)
    return score


def _normalize_score(value: float, raw_cell: str, metric_name: str) -> float | None:
    raw_lower = raw_cell.lower()
    if re.search(r"\d\s*s\b", raw_lower) or re.search(r"\d\s*k\b", raw_lower):
        return None
    if "%" in raw_cell:
        return value
    if value <= 1 and metric_name in {"Accuracy", "Recall", "F1", "Score", "LLM Judge", "METEOR", "BERTScore"}:
        return value * 100
    if 1 < value <= 100:
        return value
    return None


def _row_evidence(table: ParsedTable, row: ParsedRow) -> str:
    row_text = " | ".join(cell for cell in row.cells if cell)
    pieces = [piece for piece in [table.caption, row_text] if piece]
    return " :: ".join(pieces)[:800]


def _deduplicate_results(results: list[ExtractedResult]) -> list[ExtractedResult]:
    by_key: dict[tuple[str, str, str, str | None], ExtractedResult] = {}
    for result in results:
        key = (
            result.metric_key,
            result.paper_arxiv_id,
            normalize_text(result.method),
            result.setting,
        )
        existing = by_key.get(key)
        if existing is None or result.score > existing.score:
            by_key[key] = result
    return sorted(by_key.values(), key=lambda item: (item.metric_key, -item.score, item.paper_title))


def _llm_fallback(table_candidates: list[ParsedTable], paper: PaperRecord, aliases: list[str]) -> LLMResultPayload | None:
    agent = _build_llm_agent()
    if agent is None or not table_candidates:
        return None
    snippets = "\n\n".join(
        f"[{table.source_file}] {table.caption}\n{table.raw_block[:3500]}" for table in table_candidates
    )
    alias_text = ", ".join(aliases) if aliases else paper.title
    prompt = f"""
You are extracting benchmark leaderboard results from paper tables.

Target paper: {paper.title}
Target method aliases: {alias_text}

Return only rows for the target paper's own method/settings.
If you are not confident about a field, return null for that field.
Do not infer or hallucinate numbers.

Tables:
{snippets}
"""
    try:
        return asyncio.run(_run_agent(agent, prompt))
    except RuntimeError:
        return None


async def _run_agent(agent: Agent, prompt: str) -> LLMResultPayload:
    result = await agent.run(prompt)
    return result.output


def _build_llm_agent() -> Agent | None:
    model_name = None
    if os.getenv("ANTHROPIC_API_KEY"):
        model_name = os.getenv("LEADERBOARD_LLM_MODEL", "anthropic:claude-3-7-sonnet-latest")
    elif os.getenv("OPENAI_API_KEY"):
        model_name = os.getenv("LEADERBOARD_LLM_MODEL", "openai:gpt-4o-mini")
    if not model_name:
        return None
    return Agent(
        model_name,
        output_type=LLMResultPayload,
        system_prompt=(
            "Extract only benchmark results that are directly supported by the provided table text. "
            "Return null for any uncertain field instead of guessing."
        ),
    )


def _convert_llm_results(
    payload: LLMResultPayload,
    paper: PaperRecord,
    citation_confirmed: bool,
) -> list[ExtractedResult]:
    converted: list[ExtractedResult] = []
    for row in payload.rows:
        if not row.method or row.score is None:
            continue
        metric_name = row.metric_name or "Score"
        variant = row.benchmark_variant or paper.title
        score = row.score * 100 if row.score <= 1 else row.score
        converted.append(
            ExtractedResult(
                benchmark_variant=variant,
                metric_name=metric_name,
                metric_key=f"{variant}::{metric_name}",
                method=row.method,
                setting=row.setting,
                score=score,
                score_display=format_score(score),
                paper_title=paper.title,
                paper_arxiv_id=paper.arxiv_id,
                year=paper.year,
                link=paper.abs_url,
                evidence_file="llm-fallback",
                evidence_label=None,
                evidence_snippet=row.evidence or "",
                citation_confirmed=citation_confirmed,
                extraction_mode="llm",
                confidence=0.35,
            )
        )
    return converted
