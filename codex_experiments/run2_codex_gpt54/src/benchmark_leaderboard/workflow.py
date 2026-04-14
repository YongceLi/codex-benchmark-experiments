from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import httpx
from pydantic_graph import BaseNode, End, Graph, GraphRunContext

from .arxiv import (
    choose_benchmark_paper,
    fetch_live_metadata,
    normalize_text,
    search_openalex,
    search_snapshot,
    slugify,
    download_source_bundle,
)
from .extract import extract_results_from_bundle
from .models import (
    BenchmarkPaper,
    LeaderboardSection,
    PaperExtraction,
    PaperRecord,
    WorkflowDeps,
    WorkflowRunResult,
    WorkflowState,
)


def build_graph() -> Graph[WorkflowState, WorkflowDeps, WorkflowRunResult]:
    return Graph(
        nodes=[ResolveBenchmarkNode, DiscoverCandidatesNode, ExtractResultsNode, CompileMarkdownNode],
        name="benchmark_leaderboard_workflow",
    )


async def run_workflow(
    benchmark_name: str,
    *,
    snapshot_path: Path,
    output_dir: Path,
    cache_dir: Path,
    max_candidates: int = 80,
    max_openalex_results: int = 50,
    concurrency: int = 6,
) -> WorkflowRunResult:
    graph = build_graph()
    state = WorkflowState(benchmark_name=benchmark_name)
    deps = WorkflowDeps(
        snapshot_path=snapshot_path,
        output_dir=output_dir,
        cache_dir=cache_dir,
        max_candidates=max_candidates,
        max_openalex_results=max_openalex_results,
        concurrency=concurrency,
    )
    result = await graph.run(ResolveBenchmarkNode(), state=state, deps=deps)
    return result.output


@dataclass
class ResolveBenchmarkNode(BaseNode[WorkflowState, WorkflowDeps, WorkflowRunResult]):
    async def run(self, ctx: GraphRunContext[WorkflowState, WorkflowDeps]) -> DiscoverCandidatesNode:
        state = ctx.state
        deps = ctx.deps
        matches = search_snapshot(deps.snapshot_path, state.benchmark_name)
        if not matches:
            raise RuntimeError(f"Could not find any arXiv papers matching {state.benchmark_name!r} in the metadata snapshot.")

        benchmark = choose_benchmark_paper(state.benchmark_name, matches)
        async with httpx.AsyncClient(
            timeout=httpx.Timeout(60.0, connect=30.0),
            headers={"User-Agent": "benchmark-leaderboard/0.1"},
            follow_redirects=True,
        ) as client:
            live = await fetch_live_metadata(benchmark.arxiv_id, client)
        state.benchmark_paper = BenchmarkPaper(
            benchmark_name=benchmark.benchmark_name,
            arxiv_id=benchmark.arxiv_id,
            title=live["title"] or benchmark.title,
            abstract=live["abstract"] or benchmark.abstract,
            description=(live["abstract"] or benchmark.abstract).split(". ", 1)[0].strip() + ".",
            year=benchmark.year,
            abs_url=benchmark.abs_url,
            pdf_url=benchmark.pdf_url,
            source_url=benchmark.source_url,
            aliases=benchmark.aliases,
            original_title_normalized=normalize_text(live["title"] or benchmark.title),
        )
        return DiscoverCandidatesNode()


@dataclass
class DiscoverCandidatesNode(BaseNode[WorkflowState, WorkflowDeps, WorkflowRunResult]):
    async def run(self, ctx: GraphRunContext[WorkflowState, WorkflowDeps]) -> ExtractResultsNode:
        state = ctx.state
        deps = ctx.deps
        assert state.benchmark_paper is not None

        snapshot_matches = search_snapshot(deps.snapshot_path, state.benchmark_name)
        async with httpx.AsyncClient(
            timeout=httpx.Timeout(60.0, connect=30.0),
            headers={
                "User-Agent": f"benchmark-leaderboard/0.1 (mailto:{deps.openalex_mailto})",
            },
            follow_redirects=True,
        ) as client:
            openalex_matches = await search_openalex(
                state.benchmark_name,
                client,
                deps.max_openalex_results,
                deps.openalex_mailto,
            )

        state.candidate_papers = _deduplicate_candidates(
            benchmark=state.benchmark_paper,
            candidates=snapshot_matches + openalex_matches,
            max_candidates=deps.max_candidates,
        )
        return ExtractResultsNode()


@dataclass
class ExtractResultsNode(BaseNode[WorkflowState, WorkflowDeps, WorkflowRunResult]):
    async def run(self, ctx: GraphRunContext[WorkflowState, WorkflowDeps]) -> CompileMarkdownNode:
        state = ctx.state
        deps = ctx.deps
        assert state.benchmark_paper is not None

        semaphore = asyncio.Semaphore(deps.concurrency)
        async with httpx.AsyncClient(
            timeout=httpx.Timeout(90.0, connect=30.0),
            headers={"User-Agent": "benchmark-leaderboard/0.1"},
            follow_redirects=True,
        ) as client:
            tasks = [
                _extract_single_paper(
                    paper=paper,
                    benchmark=state.benchmark_paper,
                    client=client,
                    cache_dir=deps.cache_dir / "arxiv",
                    semaphore=semaphore,
                )
                for paper in state.candidate_papers
            ]
            state.paper_extractions = [result for result in await asyncio.gather(*tasks) if result is not None]
        return CompileMarkdownNode()


@dataclass
class CompileMarkdownNode(BaseNode[WorkflowState, WorkflowDeps, WorkflowRunResult]):
    async def run(self, ctx: GraphRunContext[WorkflowState, WorkflowDeps]) -> End[WorkflowRunResult]:
        state = ctx.state
        deps = ctx.deps
        assert state.benchmark_paper is not None

        all_results = [result for extraction in state.paper_extractions for result in extraction.results]
        state.leaderboard_sections = _build_sections(all_results)

        deps.output_dir.mkdir(parents=True, exist_ok=True)
        output_path = deps.output_dir / f"{slugify(state.benchmark_name)}.md"
        output_path.write_text(_render_markdown(state), encoding="utf-8")
        state.output_path = output_path

        return End(
            WorkflowRunResult(
                benchmark_name=state.benchmark_name,
                benchmark_paper=state.benchmark_paper,
                candidate_count=len(state.candidate_papers),
                scanned_count=len(state.paper_extractions),
                extracted_count=len(all_results),
                output_path=output_path,
            )
        )


async def _extract_single_paper(
    *,
    paper: PaperRecord,
    benchmark: BenchmarkPaper,
    client: httpx.AsyncClient,
    cache_dir: Path,
    semaphore: asyncio.Semaphore,
) -> PaperExtraction | None:
    async with semaphore:
        bundle = await download_source_bundle(paper.arxiv_id, client, cache_dir)
    if bundle is None:
        return PaperExtraction(
            paper=paper,
            citation_confirmed=False,
            benchmark_mentions=0,
            results=[],
            skip_reason="Could not download arXiv source bundle.",
        )
    return extract_results_from_bundle(paper, benchmark, bundle)


def _deduplicate_candidates(
    *,
    benchmark: BenchmarkPaper,
    candidates: list[PaperRecord],
    max_candidates: int,
) -> list[PaperRecord]:
    seen: dict[str, PaperRecord] = {}
    benchmark_norm = normalize_text(benchmark.benchmark_name)
    for paper in candidates:
        if paper.arxiv_id == benchmark.arxiv_id:
            continue
        if paper.year is not None and benchmark.year is not None and paper.year < benchmark.year:
            continue
        combined = normalize_text(f"{paper.title} {paper.abstract}")
        if benchmark_norm not in combined:
            continue
        seen.setdefault(paper.arxiv_id, paper)
    ordered = sorted(seen.values(), key=lambda paper: (paper.year or 0, paper.arxiv_id), reverse=True)
    return ordered[:max_candidates]


def _build_sections(results: list) -> list[LeaderboardSection]:
    grouped: dict[str, list] = {}
    for result in results:
        grouped.setdefault(result.metric_key, []).append(result)
    sections: list[LeaderboardSection] = []
    for metric_key, entries in grouped.items():
        ranked = sorted(entries, key=lambda item: (-item.score, item.paper_title, item.method))
        variant, metric_name = metric_key.split("::", 1)
        sections.append(
            LeaderboardSection(
                title=f"{variant} {metric_name} (%)",
                metric_key=metric_key,
                variant=variant,
                metric_name=metric_name,
                entries=ranked,
            )
        )
    sections.sort(key=lambda section: (-len(section.entries), section.title))
    return sections


def _render_markdown(state: WorkflowState) -> str:
    assert state.benchmark_paper is not None
    all_results = [result for extraction in state.paper_extractions for result in extraction.results]
    citation_confirmed = sum(1 for extraction in state.paper_extractions if extraction.citation_confirmed)
    skipped = sum(1 for extraction in state.paper_extractions if not extraction.results)
    lines = [
        f"# {state.benchmark_name} Leaderboard",
        "",
        f"**Benchmark:** {state.benchmark_name}",
        f"**Source Paper:** [{state.benchmark_paper.title}]({state.benchmark_paper.abs_url})",
        f"**Description:** {state.benchmark_paper.description}",
        f"**Generated:** {datetime.now(UTC).date().isoformat()}",
        f"**Papers scanned:** {len(state.paper_extractions)} | **Results extracted:** {len(all_results)} | **Citation signals confirmed:** {citation_confirmed}",
        "",
        "> Results are automatically extracted from live paper sources and may contain errors.",
        "",
    ]

    if not state.leaderboard_sections:
        lines.extend(["No benchmark results were extracted from the scanned papers.", ""])
    else:
        for section in state.leaderboard_sections:
            lines.extend(
                [
                    f"## {section.title}",
                    "",
                    "| Rank | Method | Setting | Score | Paper | Year | Link | Evidence |",
                    "|------|--------|---------|-------|-------|------|------|----------|",
                ]
            )
            for rank, entry in enumerate(section.entries, start=1):
                setting = entry.setting or "-"
                evidence = entry.evidence_label or entry.evidence_file
                lines.append(
                    f"| {rank} | {entry.method} | {setting} | {entry.score_display} | {entry.paper_title} | {entry.year or '-'} | [arXiv]({entry.link}) | `{evidence}` |"
                )
            lines.append("")

    lines.extend(
        [
            "## Coverage Notes",
            "",
            f"- Candidate papers discovered: {len(state.candidate_papers)}",
            f"- Papers with no extracted rows: {skipped}",
            "- Discovery combines the local arXiv metadata snapshot with live OpenAlex search results.",
            "- Extraction uses live arXiv source downloads and table parsing; scores are grouped into metric-specific sections to avoid mixing incompatible metrics.",
            "",
            "## Verification Samples",
            "",
        ]
    )
    for section in state.leaderboard_sections[:2]:
        for entry in section.entries[:3]:
            lines.append(
                f"- `{entry.method}` in *{entry.paper_title}* -> {entry.score_display} from `{entry.evidence_label or entry.evidence_file}`: {entry.evidence_snippet}"
            )
    lines.append("")
    return "\n".join(lines)
