"""CLI entry point for benchmark leaderboard generation."""

from __future__ import annotations

import argparse
import asyncio

from benchmark_leaderboard import run_leaderboard_generation


def parse_args() -> argparse.Namespace:
    """Parse command-line arguments."""

    parser = argparse.ArgumentParser(
        description="Generate a Markdown leaderboard for an AI benchmark.",
    )
    parser.add_argument("benchmark_name", help='Benchmark name, e.g. "LongMemEval".')
    parser.add_argument(
        "--output-dir",
        default="output",
        help="Directory where the Markdown leaderboard should be written.",
    )
    parser.add_argument(
        "--max-candidates",
        type=int,
        default=40,
        help="Maximum number of candidate papers to analyze.",
    )
    return parser.parse_args()


def main() -> None:
    """Run the async workflow from a synchronous CLI."""

    args = parse_args()
    output_path = asyncio.run(
        run_leaderboard_generation(
            benchmark_name=args.benchmark_name,
            output_dir=args.output_dir,
            max_candidates=args.max_candidates,
        )
    )
    print(output_path)


if __name__ == "__main__":
    main()
