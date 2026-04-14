from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import httpx

from benchmark_leaderboard.discovery import BenchmarkPaperResolver
from benchmark_leaderboard.extraction import ResultExtractor
from benchmark_leaderboard.graph_api import BaseNode, End, Graph, GraphRunContext
from benchmark_leaderboard.models import WorkflowConfig, WorkflowState
from benchmark_leaderboard.rate_limit import AsyncRateLimiter
from benchmark_leaderboard.render import MarkdownRenderer
from benchmark_leaderboard.sources import BenchmarkCorpus, FixtureBenchmarkCorpus, LiveBenchmarkCorpus
from benchmark_leaderboard.utils import ensure_parent, slugify


@dataclass(slots=True)
class WorkflowDeps:
    corpus: BenchmarkCorpus
    resolver: BenchmarkPaperResolver
    extractor: ResultExtractor
    renderer: MarkdownRenderer
    config: WorkflowConfig


@dataclass(slots=True)
class ResolveBenchmarkPaper(BaseNode[WorkflowState, WorkflowDeps, Path]):
    async def run(self, ctx: GraphRunContext[WorkflowState, WorkflowDeps]) -> FetchCitations:
        candidates = await ctx.deps.corpus.search_benchmark_candidates(ctx.state.benchmark_name)
        ctx.state.benchmark_paper = ctx.deps.resolver.pick_best_candidate(ctx.state.benchmark_name, candidates)
        return FetchCitations()


@dataclass(slots=True)
class FetchCitations(BaseNode[WorkflowState, WorkflowDeps, Path]):
    async def run(self, ctx: GraphRunContext[WorkflowState, WorkflowDeps]) -> ScanCitation:
        assert ctx.state.benchmark_paper is not None
        ctx.state.citations = await ctx.deps.corpus.get_citations(
            ctx.state.benchmark_paper,
            limit=ctx.deps.config.max_citations,
        )
        return ScanCitation(index=0)


@dataclass(slots=True)
class ScanCitation(BaseNode[WorkflowState, WorkflowDeps, Path]):
    index: int

    async def run(self, ctx: GraphRunContext[WorkflowState, WorkflowDeps]) -> ScanCitation | RenderMarkdown:
        if self.index >= len(ctx.state.citations):
            return RenderMarkdown()

        paper = ctx.state.citations[self.index]
        text = await ctx.deps.corpus.get_paper_text(paper)
        scanned = ctx.deps.extractor.extract(paper, ctx.state.benchmark_name, text)
        ctx.state.scanned_papers.append(scanned)
        ctx.state.extracted_results.extend(scanned.results)
        ctx.state.scan_notes.extend(scanned.notes)
        return ScanCitation(index=self.index + 1)


@dataclass(slots=True)
class RenderMarkdown(BaseNode[WorkflowState, WorkflowDeps, Path]):
    async def run(self, ctx: GraphRunContext[WorkflowState, WorkflowDeps]) -> WriteMarkdown:
        ctx.state.markdown = ctx.deps.renderer.render(ctx.state)
        return WriteMarkdown()


@dataclass(slots=True)
class WriteMarkdown(BaseNode[WorkflowState, WorkflowDeps, Path]):
    async def run(self, ctx: GraphRunContext[WorkflowState, WorkflowDeps]) -> End[Path]:
        assert ctx.state.markdown is not None
        ensure_parent(ctx.deps.config.output_path)
        ctx.deps.config.output_path.write_text(ctx.state.markdown)
        ctx.state.output_path = ctx.deps.config.output_path
        ensure_parent(ctx.deps.config.diagram_path)
        build_workflow_graph().mermaid_code(start_node=ResolveBenchmarkPaper)
        ctx.deps.config.diagram_path.write_text(build_workflow_graph().mermaid_code(start_node=ResolveBenchmarkPaper))
        return End(ctx.deps.config.output_path)


WORKFLOW_GRAPH = Graph[WorkflowState, WorkflowDeps, Path](
    nodes=[ResolveBenchmarkPaper, FetchCitations, ScanCitation, RenderMarkdown, WriteMarkdown],
    name="benchmark_leaderboard_workflow",
)


def build_workflow_graph() -> Graph[WorkflowState, WorkflowDeps, Path]:
    return WORKFLOW_GRAPH


def make_config(
    benchmark_name: str,
    *,
    output_path: Path | None = None,
    diagram_path: Path | None = None,
    fixture_dir: Path | None = None,
    max_citations: int = 200,
    requests_per_second: int = 20,
    timeout_seconds: float = 30.0,
    llm_model: str | None = None,
    openai_api_key: str | None = None,
) -> WorkflowConfig:
    slug = slugify(benchmark_name)
    output_path = output_path or Path("outputs") / f"{slug}_leaderboard.md"
    diagram_path = diagram_path or Path("outputs") / f"{slug}_workflow.mmd"
    return WorkflowConfig(
        benchmark_name=benchmark_name,
        output_path=output_path,
        diagram_path=diagram_path,
        fixture_dir=fixture_dir,
        max_citations=max_citations,
        requests_per_second=requests_per_second,
        timeout_seconds=timeout_seconds,
        llm_model=llm_model,
        openai_api_key=openai_api_key,
    )


async def build_deps(config: WorkflowConfig) -> WorkflowDeps:
    if config.fixture_dir is not None:
        corpus: BenchmarkCorpus = FixtureBenchmarkCorpus(config.fixture_dir)
    else:
        client = httpx.AsyncClient(timeout=config.timeout_seconds, follow_redirects=True)
        rate_limiter = AsyncRateLimiter(max_calls=config.requests_per_second, period_seconds=1.0)
        corpus = LiveBenchmarkCorpus(client=client, rate_limiter=rate_limiter)
    return WorkflowDeps(
        corpus=corpus,
        resolver=BenchmarkPaperResolver(),
        extractor=ResultExtractor(llm_model=config.llm_model, openai_api_key=config.openai_api_key),
        renderer=MarkdownRenderer(),
        config=config,
    )


async def generate_leaderboard(config: WorkflowConfig) -> WorkflowState:
    state = WorkflowState(benchmark_name=config.benchmark_name)
    deps = await build_deps(config)
    try:
        await build_workflow_graph().run(ResolveBenchmarkPaper(), state=state, deps=deps)
    finally:
        await deps.corpus.close()
    return state
