from __future__ import annotations

import argparse
import asyncio
import os
from pathlib import Path

from benchmark_leaderboard.workflow import generate_leaderboard, make_config


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Build a benchmark leaderboard from citing papers.")
    parser.add_argument("benchmark", help="Benchmark name, e.g. LongMemEval")
    parser.add_argument("--output", type=Path, help="Markdown output path")
    parser.add_argument("--diagram", type=Path, help="Mermaid diagram output path")
    parser.add_argument("--fixture-dir", type=Path, help="Use curated offline fixtures instead of live APIs")
    parser.add_argument("--max-citations", type=int, default=200, help="Maximum citing papers to scan")
    parser.add_argument("--requests-per-second", type=int, default=20, help="Semantic Scholar rate limit budget")
    parser.add_argument("--timeout-seconds", type=float, default=30.0, help="HTTP timeout")
    parser.add_argument("--llm-model", help="Optional OpenAI-compatible model for extraction fallback")
    return parser


def main() -> int:
    args = build_parser().parse_args()
    config = make_config(
        args.benchmark,
        output_path=args.output,
        diagram_path=args.diagram,
        fixture_dir=args.fixture_dir,
        max_citations=args.max_citations,
        requests_per_second=args.requests_per_second,
        timeout_seconds=args.timeout_seconds,
        llm_model=args.llm_model,
        openai_api_key=os.getenv("OPENAI_API_KEY"),
    )
    state = asyncio.run(generate_leaderboard(config))
    if state.output_path is not None:
        print(state.output_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

