"""Pydantic Graph workflow for benchmark leaderboard generation."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from pathlib import Path

import httpx
from pydantic_graph.beta import GraphBuilder, StepContext
from pydantic_graph.beta.join import reduce_list_append

from .agents import PaperExtractionService
from .models import (
    BenchmarkSeed,
    LeaderboardRow,
    MarkdownReport,
    MentionOnlyPaper,
    PaperAnalysis,
    PaperMetadata,
    PipelineState,
)
from .sources import PaperSourceService, best_source_link, normalize_whitespace, slugify


@dataclass
class WorkflowDeps:
    """Dependencies shared across graph steps."""

    source_service: PaperSourceService
    extraction_service: PaperExtractionService
    output_dir: Path
    max_candidates: int = 40


def escape_markdown_table_cell(text: str) -> str:
    """Keep table cells readable and structurally valid."""

    cleaned = normalize_whitespace(text)
    return cleaned.replace("|", "\\|")


def build_leaderboard_rows(analyses: list[PaperAnalysis]) -> tuple[list[LeaderboardRow], list[MentionOnlyPaper]]:
    """Flatten paper analyses into leaderboard rows and note-only mentions."""

    rows: list[LeaderboardRow] = []
    mention_only: list[MentionOnlyPaper] = []
    for analysis in analyses:
        source_link = analysis.source_link
        if analysis.extraction.entries:
            for entry in analysis.extraction.entries:
                method_name = entry.method_name
                if entry.setting_notes:
                    method_name = f"{method_name} [{entry.setting_notes}]"
                rows.append(
                    LeaderboardRow(
                        method_name=method_name,
                        benchmark_label=entry.benchmark_label,
                        score=entry.score,
                        score_display=entry.score_display,
                        metric_name=entry.metric_name,
                        unit=entry.unit,
                        higher_is_better=entry.higher_is_better,
                        setting_notes=entry.setting_notes,
                        paper_title=analysis.paper.title,
                        paper_year=analysis.paper.year,
                        paper_link=source_link,
                    )
                )
            continue

        if analysis.extraction.paper_mentions_benchmark:
            reason = (
                analysis.extraction.mention_without_numeric_result_reason
                or "The paper mentions the benchmark but no absolute numeric result for its own method was validated."
            )
            mention_only.append(
                MentionOnlyPaper(
                    title=analysis.paper.title,
                    year=analysis.paper.year,
                    link=source_link,
                    reason=reason,
                )
            )
    return rows, mention_only


def group_leaderboard_rows(rows: list[LeaderboardRow]) -> list[tuple[str, str | None, bool | None, list[LeaderboardRow]]]:
    """Group rows by benchmark setting and metric so incomparable settings stay separate."""

    grouped: dict[tuple[str, str | None, bool | None], list[LeaderboardRow]] = {}
    order: list[tuple[str, str | None, bool | None]] = []
    for row in rows:
        key = (
            row.benchmark_label.strip() or "Results",
            (row.metric_name or "").strip() or None,
            row.higher_is_better,
        )
        if key not in grouped:
            grouped[key] = []
            order.append(key)
        grouped[key].append(row)

    grouped_rows: list[tuple[str, str | None, bool | None, list[LeaderboardRow]]] = []
    for key in order:
        benchmark_label, metric_name, higher_is_better = key
        items = grouped[key]
        reverse = higher_is_better is not False
        items.sort(
            key=lambda row: (
                row.score,
                -(row.paper_year or 0),
                row.method_name.lower(),
            ),
            reverse=reverse,
        )
        grouped_rows.append((benchmark_label, metric_name, higher_is_better, items))
    return grouped_rows


def render_markdown_report(
    benchmark_name: str,
    benchmark_seed: BenchmarkSeed | None,
    analyses: list[PaperAnalysis],
    output_path: Path,
) -> MarkdownReport:
    """Render the final leaderboard Markdown."""

    rows, mention_only = build_leaderboard_rows(analyses)
    grouped_rows = group_leaderboard_rows(rows)

    lines = [
        f"# {benchmark_name} Leaderboard",
        "",
        f"**Benchmark:** {benchmark_name}  ",
        f"**Description:** {benchmark_seed.description if benchmark_seed and benchmark_seed.description else 'No benchmark description was recovered automatically.'}  ",
        f"**Generated:** {date.today().isoformat()}  ",
        f"**Papers scanned:** {len(analyses)} | **Results extracted:** {len(rows)}  ",
        "**Important:** Results are automatically extracted from papers and may contain errors. Please verify important numbers against the source papers.",
        "",
    ]

    if benchmark_seed and benchmark_seed.canonical_paper_title:
        link = benchmark_seed.canonical_paper_link or ""
        reference = benchmark_seed.canonical_paper_title
        if link:
            reference = f"[{benchmark_seed.canonical_paper_title}]({link})"
        lines.append(f"**Canonical benchmark paper:** {reference}")
        lines.append("")

    if grouped_rows:
        for benchmark_label, metric_name, higher_is_better, items in grouped_rows:
            title = f"## Results: {benchmark_label}"
            if metric_name:
                direction = ""
                if higher_is_better is True:
                    direction = ", higher is better"
                elif higher_is_better is False:
                    direction = ", lower is better"
                title = f"{title} ({metric_name}{direction})"
            lines.append(title)
            lines.append("")
            lines.append("| Rank | Method | Score | Paper | Year | Link |")
            lines.append("|------|--------|-------|-------|------|------|")
            for rank, row in enumerate(items, start=1):
                paper_title = escape_markdown_table_cell(row.paper_title)
                method_name = escape_markdown_table_cell(row.method_name)
                year = str(row.paper_year or "")
                link_cell = f"[source]({row.paper_link})" if row.paper_link else ""
                lines.append(
                    f"| {rank} | {method_name} | {escape_markdown_table_cell(row.score_display)} | {paper_title} | {year} | {link_cell} |"
                )
            lines.append("")
    else:
        lines.append("## Results")
        lines.append("")
        lines.append("No validated numeric leaderboard entries were extracted.")
        lines.append("")

    if mention_only:
        lines.append("## Mentioned Without Absolute Numeric Results")
        lines.append("")
        lines.append("| Paper | Year | Note | Link |")
        lines.append("|-------|------|------|------|")
        for paper in mention_only:
            link_cell = f"[source]({paper.link})" if paper.link else ""
            lines.append(
                f"| {escape_markdown_table_cell(paper.title)} | {paper.year or ''} | {escape_markdown_table_cell(paper.reason)} | {link_cell} |"
            )
        lines.append("")

    warnings = [warning for analysis in analyses for warning in analysis.validation_warnings]
    if warnings:
        lines.append("## Extraction Notes")
        lines.append("")
        for warning in warnings:
            lines.append(f"- {warning}")
        lines.append("")

    markdown = "\n".join(lines).rstrip() + "\n"
    return MarkdownReport(output_path=output_path, markdown=markdown)


def build_workflow():
    """Construct the pydantic-graph workflow once."""

    graph_builder = GraphBuilder(
        name="benchmark_leaderboard",
        state_type=PipelineState,
        deps_type=WorkflowDeps,
        input_type=str,
        output_type=str,
    )

    @graph_builder.step
    async def discover_benchmark(
        ctx: StepContext[PipelineState, WorkflowDeps, str],
    ) -> BenchmarkSeed:
        ctx.state.benchmark_name = ctx.inputs
        seed = await ctx.deps.source_service.discover_benchmark_seed(ctx.inputs)
        ctx.state.benchmark_seed = seed
        return seed

    @graph_builder.step
    async def collect_candidates(
        ctx: StepContext[PipelineState, WorkflowDeps, BenchmarkSeed],
    ) -> list[PaperMetadata]:
        candidates = await ctx.deps.source_service.collect_candidates(
            ctx.state.benchmark_name,
            benchmark_seed=ctx.inputs,
            max_candidates=ctx.deps.max_candidates,
        )
        ctx.state.candidates = candidates
        return candidates

    @graph_builder.step
    async def analyze_paper(
        ctx: StepContext[PipelineState, WorkflowDeps, PaperMetadata],
    ) -> PaperAnalysis:
        paper = ctx.inputs
        content = await ctx.deps.source_service.fetch_paper_content(
            paper,
            ctx.state.benchmark_name,
        )
        extraction, warnings = await ctx.deps.extraction_service.extract(
            ctx.state.benchmark_name,
            paper,
            content,
        )
        analysis = PaperAnalysis(
            paper=paper,
            content_source=content.source_kind,
            source_link=best_source_link(paper),
            extraction=extraction,
            validation_warnings=warnings,
        )
        ctx.state.analyses.append(analysis)
        return analysis

    collect_analyses = graph_builder.join(
        reduce_list_append,
        initial_factory=list[PaperAnalysis],
        node_id="collect_analyses",
    )

    @graph_builder.step
    async def render_report(
        ctx: StepContext[PipelineState, WorkflowDeps, list[PaperAnalysis]],
    ) -> MarkdownReport:
        output_dir = ctx.deps.output_dir
        output_dir.mkdir(parents=True, exist_ok=True)
        output_path = output_dir / f"{slugify(ctx.state.benchmark_name)}_leaderboard.md"
        report = render_markdown_report(
            benchmark_name=ctx.state.benchmark_name,
            benchmark_seed=ctx.state.benchmark_seed,
            analyses=ctx.inputs,
            output_path=output_path,
        )
        return report

    @graph_builder.step
    async def write_report(
        ctx: StepContext[PipelineState, WorkflowDeps, MarkdownReport],
    ) -> str:
        report = ctx.inputs
        report.output_path.write_text(report.markdown)
        ctx.state.generated_report_path = report.output_path
        return str(report.output_path)

    graph_builder.add(
        graph_builder.edge_from(graph_builder.start_node).to(discover_benchmark),
        graph_builder.edge_from(discover_benchmark).to(collect_candidates),
        graph_builder.edge_from(analyze_paper).to(collect_analyses),
        graph_builder.edge_from(collect_analyses).to(render_report),
        graph_builder.edge_from(render_report).to(write_report),
        graph_builder.edge_from(write_report).to(graph_builder.end_node),
    )
    graph_builder.add_mapping_edge(
        collect_candidates,
        analyze_paper,
        downstream_join_id=collect_analyses.id,
    )
    return graph_builder.build()


async def run_leaderboard_generation(
    benchmark_name: str,
    output_dir: str | Path = "output",
    max_candidates: int = 40,
) -> Path:
    """Run the full leaderboard workflow and return the generated file path."""

    output_dir = Path(output_dir)
    cache_dir = Path(".cache") / "benchmark_leaderboard"
    snapshot_path = Path("arxiv-metadata-oai-snapshot.json")

    async with httpx.AsyncClient(
        headers={"User-Agent": "benchmark-leaderboard/1.0"},
    ) as http_client:
        source_service = PaperSourceService(
            http_client=http_client,
            cache_dir=cache_dir,
            snapshot_path=snapshot_path,
        )
        extraction_service = PaperExtractionService()
        deps = WorkflowDeps(
            source_service=source_service,
            extraction_service=extraction_service,
            output_dir=output_dir,
            max_candidates=max_candidates,
        )
        graph = build_workflow()
        state = PipelineState(benchmark_name=benchmark_name)
        result = await graph.run(state=state, deps=deps, inputs=benchmark_name)
    return Path(result)
