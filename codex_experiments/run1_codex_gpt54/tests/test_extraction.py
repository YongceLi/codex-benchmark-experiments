from pathlib import Path

from benchmark_leaderboard.extraction import ResultExtractor
from benchmark_leaderboard.models import Paper


def test_extractor_parses_longmemeval_rows() -> None:
    text = Path("fixtures/longmemeval/papers/2601.20465.txt").read_text()
    paper = Paper(
        paper_id="2601.20465",
        title="BMAM: Brain-inspired Multi-Agent Memory Framework",
        year=2026,
        url="https://arxiv.org/abs/2601.20465",
    )

    scanned = ResultExtractor().extract(paper, "LongMemEval", text)

    methods = {result.method for result in scanned.results}
    assert "BMAM" in methods
    assert any(result.score == 67.6 for result in scanned.results)


def test_extractor_notes_missing_numeric_result() -> None:
    text = Path("fixtures/longmemeval/papers/2503.08026.txt").read_text()
    paper = Paper(
        paper_id="2503.08026",
        title="In Prospect and Retrospect: Reflective Memory Management for Long-term Personalized Dialogue Agents",
        year=2025,
        url="https://arxiv.org/abs/2503.08026",
    )

    scanned = ResultExtractor().extract(paper, "LongMemEval", text)

    assert not scanned.results
    assert scanned.notes

