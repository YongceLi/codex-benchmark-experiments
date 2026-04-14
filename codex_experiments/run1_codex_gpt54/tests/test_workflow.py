import asyncio
from pathlib import Path

from benchmark_leaderboard.workflow import build_workflow_graph, generate_leaderboard, make_config


def test_full_longmemeval_workflow(tmp_path: Path) -> None:
    config = make_config(
        "LongMemEval",
        output_path=tmp_path / "leaderboard.md",
        diagram_path=tmp_path / "workflow.mmd",
        fixture_dir=Path("fixtures/longmemeval"),
        max_citations=10,
    )

    state = asyncio.run(generate_leaderboard(config))

    assert state.output_path == tmp_path / "leaderboard.md"
    markdown = state.output_path.read_text()
    assert "# LongMemEval Leaderboard" in markdown
    assert "Hindsight" in markdown
    assert "91.4%" in markdown
    assert "Reflective Memory Management" in markdown

    mermaid = config.diagram_path.read_text()
    assert "ResolveBenchmarkPaper --> FetchCitations" in mermaid
    assert "ScanCitation --> ScanCitation" in mermaid or "ScanCitation --> RenderMarkdown" in mermaid
