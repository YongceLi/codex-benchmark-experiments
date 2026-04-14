# Benchmark Leaderboard Graph

This project builds benchmark leaderboards with a graph-based workflow modeled after `pydantic-graph`.

The environment in this workspace does not ship with `pydantic_graph`, so the workflow imports the real package when available and otherwise falls back to a small local compatibility layer that implements the class-based API used here:

- `BaseNode`
- `Graph`
- `GraphRunContext`
- `End`

## What It Does

Given a benchmark name, the workflow:

1. Resolves the original benchmark paper on arXiv.
2. Fetches papers that cite the benchmark paper via Semantic Scholar.
3. Extracts benchmark results from each citing paper.
4. Renders a ranked Markdown leaderboard.

The live path is designed for real arXiv and Semantic Scholar APIs. For this sandboxed environment, the repository also includes a curated LongMemEval fixture set so the full workflow can be validated headlessly.

## Run

```bash
python -m benchmark_leaderboard.cli LongMemEval --fixture-dir fixtures/longmemeval
```

Outputs:

- `outputs/longmemeval_leaderboard.md`
- `outputs/longmemeval_workflow.mmd`

## Test

```bash
pytest
```

