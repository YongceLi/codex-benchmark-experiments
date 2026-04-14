from __future__ import annotations

import argparse
import asyncio
from pathlib import Path

from .workflow import run_workflow


def main() -> None:
    parser = argparse.ArgumentParser(description="Build a benchmark leaderboard from live paper sources.")
    parser.add_argument("benchmark_name", help="Benchmark name, for example: LongMemEval")
    parser.add_argument(
        "--snapshot-path",
        type=Path,
        default=Path("arxiv-metadata-oai-snapshot.json"),
        help="Path to the local arXiv metadata snapshot JSONL file.",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("leaderboards"),
        help="Directory where Markdown output is written.",
    )
    parser.add_argument(
        "--cache-dir",
        type=Path,
        default=Path(".cache/benchmark_leaderboard"),
        help="Directory used for downloaded arXiv source bundles.",
    )
    parser.add_argument("--max-candidates", type=int, default=80)
    parser.add_argument("--max-openalex-results", type=int, default=50)
    parser.add_argument("--concurrency", type=int, default=6)
    args = parser.parse_args()

    result = asyncio.run(
        run_workflow(
            args.benchmark_name,
            snapshot_path=args.snapshot_path,
            output_dir=args.output_dir,
            cache_dir=args.cache_dir,
            max_candidates=args.max_candidates,
            max_openalex_results=args.max_openalex_results,
            concurrency=args.concurrency,
        )
    )
    print(result.output_path)


if __name__ == "__main__":
    main()
