from __future__ import annotations

from collections import defaultdict

from benchmark_leaderboard.models import BenchmarkResult, WorkflowState
from benchmark_leaderboard.utils import first_sentence, normalize_text


class MarkdownRenderer:
    def render(self, state: WorkflowState) -> str:
        assert state.benchmark_paper is not None
        grouped: dict[str, list[BenchmarkResult]] = defaultdict(list)
        for result in self._dedupe_results(state.extracted_results):
            grouped[result.metric].append(result)

        lines = [f"# {state.benchmark_name} Leaderboard", ""]
        lines.append(f"**Benchmark:** {state.benchmark_name}  ")
        lines.append(f"**Description:** {first_sentence(state.benchmark_paper.abstract)}  ")
        lines.append(f"**Generated:** {state.generated_on.isoformat()}  ")
        lines.append(
            f"**Papers scanned:** {len(state.scanned_papers)} | **Results extracted:** {sum(len(items) for items in grouped.values())}"
        )
        lines.append("")

        for metric, results in grouped.items():
            ranked = sorted(results, key=lambda item: (-item.score, item.paper_year or 0, item.method))
            lines.append(f"## Results ({metric} %)")
            lines.append("")
            lines.append("| Rank | Method | Score | Paper | Year | Link |")
            lines.append("|------|--------|-------|-------|------|------|")
            for index, result in enumerate(ranked, start=1):
                link = f"[arXiv]({result.paper_url})" if result.paper_url else ""
                lines.append(
                    f"| {index} | {result.method} | {result.score:.1f}% | {result.paper_title} | "
                    f"{result.paper_year or ''} | {link} |"
                )
            lines.append("")

        if state.scan_notes:
            lines.append("## Extraction Notes")
            lines.append("")
            for note in state.scan_notes:
                if note.paper_url:
                    lines.append(f"- [{note.paper_title}]({note.paper_url}): {note.message}")
                else:
                    lines.append(f"- {note.paper_title}: {note.message}")
            lines.append("")

        return "\n".join(lines).strip() + "\n"

    def _dedupe_results(self, results: list[BenchmarkResult]) -> list[BenchmarkResult]:
        deduped: dict[tuple[str, str], BenchmarkResult] = {}
        for result in results:
            key = (normalize_text(result.method), normalize_text(result.metric))
            current = deduped.get(key)
            if current is None or result.score > current.score:
                deduped[key] = result
        return list(deduped.values())

