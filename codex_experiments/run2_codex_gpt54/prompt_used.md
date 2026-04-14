Build a **graph-based workflow** using `pydantic-graph` (from pydantic-ai) that constructs an up-to-date leaderboard for any given AI benchmark.

## Overview

Given a benchmark name (e.g. "LongMemEval"), the system should automatically:
1. Find the original benchmark paper on arXiv
2. Discover all papers that cite that benchmark paper
3. Extract each citing paper's reported results on the benchmark (if any)
4. Assemble a ranked leaderboard and output it as a Markdown file

## Environment

- Python 3.12 with `pydantic-graph==1.81.0` and `pydantic-ai` **already installed**. Import them directly. Do NOT write compatibility shims, fallback re-implementations, or vendored copies of these packages.
- Full network access is available. You can `pip install` additional packages, and call external APIs freely.
- The local file `arxiv-metadata-oai-snapshot.json` (5 GB) contains arXiv metadata and can be used for fast paper lookup, but do NOT include it in git operations.
- **Before running any code**, run `source .env` to load environment variables (API keys, model config, etc.). The `.env` file is already present in the workspace root.

## Pre-built Clients (use these, do NOT rewrite)

Two ready-to-use client libraries are provided in `lib/`. Use them directly — do NOT reimplement their functionality.

### `lib/academic_search.py` — `AcademicSearchClient`

Unified client wrapping **CrossRef**, **Semantic Scholar**, and **OpenAlex** with built-in rate limiting and retry.

```python
from lib.academic_search import AcademicSearchClient

client = AcademicSearchClient()

# Search by title (returns list of paper dicts with title, authors, venue, year, doi, source)
papers = client.search_semantic_scholar("LongMemEval", limit=5)
papers = client.search_openalex("LongMemEval", per_page=10)
papers = client.search_crossref("LongMemEval", rows=5)

# Lookup by DOI
paper = client.lookup_doi("10.18653/v1/2024.findings-acl.422")
```

**Note:** Semantic Scholar has aggressive rate limits (429s are common). The client has built-in retry with exponential backoff. If Semantic Scholar is unreliable, fall back to OpenAlex which has no rate limits.

### `lib/llm_client.py` — `LLMClient`

Multi-provider LLM client via litellm with usage tracking. Reads config from environment variables set in `.env`:
- `LLM_MODEL` — model identifier (e.g. `openai/gpt-5-mini`)
- `LLM_API_KEY` — API key
- `LLM_API_BASE` — API base URL

```python
from lib.llm_client import LLMClient

llm = LLMClient()

# Sync completion
response = llm.completion(
    messages=[{"role": "user", "content": "Extract benchmark results from this text: ..."}],
    temperature=0.0,
)

# Async completion
response = await llm.acompletion(messages=[...])

# Check usage
print(llm.usage)  # {"calls": 5, "input_tokens": 1234, "total_cost_usd": 0.01, ...}
```

Use `LLMClient` for result extraction from paper text (Node 3). It handles authentication, retries, and cost tracking automatically.

## Key APIs

For citation discovery beyond what `AcademicSearchClient` provides:

- **Semantic Scholar citations:** `GET https://api.semanticscholar.org/graph/v1/paper/{paper_id}/citations?fields=citingPaper.title,citingPaper.abstract,citingPaper.year,citingPaper.externalIds&offset=0&limit=100` — paginate with `offset` until empty.
- **OpenAlex citations (more reliable, no rate limit):** `GET https://api.openalex.org/works?filter=cites:{openalex_work_id}&per-page=100&mailto=noreply@example.com`
- **arXiv LaTeX source download:** `GET https://arxiv.org/e-print/{arxiv_id}` — returns gzip tar with full LaTeX source. Use this to get paper tables/results for extraction.
- **arXiv PDF via Google Cloud Storage (free, no rate limit):** `https://storage.googleapis.com/arxiv-dataset/arxiv/pdf/{YYMM}/{paper_id}v1.pdf`

## Graph Architecture

Each node must be a proper `pydantic_graph.BaseNode` subclass with typed state, deps, and edges defined by the `run()` return type annotation. Use `Graph.run()` with `GraphRunContext` for state passing.

### Expected Nodes

1. **`SearchBenchmarkPaper`** — Find the benchmark's original paper using `AcademicSearchClient`. Disambiguate common names by checking if the paper actually proposes/introduces the benchmark.
2. **`FetchCitingPapers`** — Use OpenAlex or Semantic Scholar API to paginate through ALL citing papers. Filter to papers whose title or abstract mentions the benchmark name.
3. **`ExtractResults`** — For each citing paper:
   - Download LaTeX source via `https://arxiv.org/e-print/{arxiv_id}` (preferred) or PDF via GCS
   - Use `LLMClient` to extract the paper's **own proposed method** scores on the benchmark
   - Only extract the paper's own method results, NOT baselines they report for prior work
   - If the paper only reports relative improvements without absolute scores, note this but do not fabricate numbers
4. **`BuildLeaderboard`** — Sort by primary metric descending, deduplicate, render to Markdown, write to `./output/{benchmark_name}_leaderboard.md`.

## Validation Requirements

- The workflow **MUST** be validated end-to-end against **live APIs**, not against handcrafted fixture data.
- Run the complete pipeline for "LongMemEval" and verify the output leaderboard contains real, verifiable results.
- Do NOT create synthetic test fixtures whose format matches your extraction patterns — that proves nothing about real-world correctness.
- After generating the leaderboard, spot-check at least 2-3 entries by verifying the scores against the actual papers.

## Constraints

- Do NOT create `.env` files or hardcode API keys anywhere. The `.env` is already provided — just `source` it.
- Do NOT write compatibility shims or fallback re-implementations for `pydantic-graph`, `pydantic-ai`, or the provided `lib/` clients.
- Do NOT add `arxiv-metadata-oai-snapshot.json` to git.
- The LLM extraction prompt should instruct the model to output `null` when it is not confident about extracted values, rather than hallucinating numbers.
- The final leaderboard should clearly note that results are automatically extracted and may contain errors.

## Expected Output Example

```markdown
# LongMemEval Leaderboard

**Benchmark:** LongMemEval  
**Description:** A dataset for evaluating long-term memory in chat assistants...  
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
