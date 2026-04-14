from benchmark_leaderboard.discovery import BenchmarkPaperResolver
from benchmark_leaderboard.models import Paper


def test_common_name_prefers_benchmark_paper() -> None:
    resolver = BenchmarkPaperResolver()
    candidates = [
        Paper(
            paper_id="imagenet",
            title="ImageNet: A Large-Scale Hierarchical Image Database",
            abstract="We introduce ImageNet, a large-scale image dataset and benchmark.",
            year=2009,
        ),
        Paper(
            paper_id="revisit",
            title="Revisiting transfer learning from ImageNet features",
            abstract="We analyze training dynamics and mention ImageNet as a source dataset.",
            year=2021,
        ),
    ]

    selected = resolver.pick_best_candidate("ImageNet", candidates)

    assert selected.paper_id == "imagenet"

