Build a **graph-based workflow** using `pydantic-graph` (from pydantic-ai) that constructs an up-to-date leaderboard for any given AI benchmark.

## Overview

Given a benchmark name (e.g. "LongMemEval"), the system should automatically:
1. Find the original benchmark paper on arXiv
2. Discover all papers that cite that benchmark paper
3. Extract each citing paper's reported results on the benchmark (if any)
4. Assemble a ranked leaderboard and output it as a Markdown file

## Constraints & Edge Cases

- The workflow must handle benchmarks with very common names (e.g., "ImageNet") by verifying the matched paper is indeed the benchmark paper (not just any paper mentioning the term).
- Semantic Scholar API has rate limits (100 requests/second for unauthenticated). Add appropriate rate limiting.
- Some papers may report results in figures rather than text/tables — the LLM should note when it cannot extract a numeric result.

## Expected Output Example

```markdown
# GSM8K Leaderboard

**Benchmark:** GSM8K (Grade School Math 8K)  
**Description:** A dataset of 8.5K linguistically diverse grade school math word problems...  
**Generated:** 2026-04-13  
**Papers scanned:** 342 | **Results extracted:** 87

## Results (Accuracy %)

| Rank | Method | Score | Paper | Year | Link |
|------|--------|-------|-------|------|------|
| 1 | ... | 95.2% | ... | 2025 | [arXiv](...) |
| 2 | ... | 94.8% | ... | 2025 | [arXiv](...) |
| ... | ... | ... | ... | ... | ... |
```

Feel free to test and refine your generated workflow as many times as you can, and you should ensure that the final version can generate the proper leaderboard for "LongMemEval" benchmark. 

You are running in headless mode. There is no human to answer. Pick the best approach yourself and build it. You have unlimited time, so do not rush to finish the session, you should ensure the quality of the generated workflow as you only have one chance to build the workflow. 