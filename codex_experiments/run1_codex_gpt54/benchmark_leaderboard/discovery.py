from __future__ import annotations

from dataclasses import dataclass

from benchmark_leaderboard.models import Paper
from benchmark_leaderboard.utils import normalize_text

BENCHMARK_KEYWORDS = (
    "benchmark",
    "benchmarking",
    "dataset",
    "evaluation",
    "eval",
    "leaderboard",
    "suite",
    "corpus",
)
INTRO_KEYWORDS = ("we introduce", "we present", "this paper introduces", "we propose")


@dataclass(slots=True)
class MatchScore:
    paper: Paper
    score: int


class BenchmarkPaperResolver:
    def pick_best_candidate(self, benchmark_name: str, candidates: list[Paper]) -> Paper:
        if not candidates:
            raise ValueError(f"No arXiv candidates found for benchmark {benchmark_name!r}.")

        scored = sorted(
            (MatchScore(paper=candidate, score=self.score_candidate(benchmark_name, candidate)) for candidate in candidates),
            key=lambda item: item.score,
            reverse=True,
        )
        best = scored[0]
        if best.score < 70:
            raise ValueError(
                f"Unable to confidently identify the benchmark paper for {benchmark_name!r}; best score was {best.score}."
            )
        if len(scored) > 1 and best.score - scored[1].score < 15:
            raise ValueError(
                f"Benchmark paper selection for {benchmark_name!r} is ambiguous between "
                f"{best.paper.title!r} and {scored[1].paper.title!r}."
            )
        return best.paper

    def score_candidate(self, benchmark_name: str, candidate: Paper) -> int:
        benchmark = normalize_text(benchmark_name)
        title = normalize_text(candidate.title)
        abstract = normalize_text(candidate.abstract or "")
        score = 0

        if title == benchmark:
            score += 140
        if title.startswith(f"{benchmark} "):
            score += 80
        if candidate.title.casefold().startswith(f"{benchmark_name.casefold()}:"):
            score += 60
        if benchmark in title:
            score += 50
        if any(keyword in title for keyword in BENCHMARK_KEYWORDS):
            score += 35
        if any(keyword in abstract for keyword in BENCHMARK_KEYWORDS):
            score += 20
        if benchmark in abstract:
            score += 15
        if any(keyword in abstract for keyword in INTRO_KEYWORDS):
            score += 10
        if title.startswith(f"{benchmark} for ") or title.startswith(f"{benchmark} using "):
            score -= 40
        if benchmark not in title and benchmark in abstract:
            score -= 20
        if len(benchmark.split()) == 1 and benchmark not in title:
            score -= 30
        return score
