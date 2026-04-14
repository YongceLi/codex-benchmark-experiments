## Task

Build a system that, given an AI benchmark name (e.g. "LongMemEval"), automatically generates an up-to-date leaderboard by finding all papers that report results on that benchmark and extracting their scores.

**Input:** A benchmark name string (e.g. `"LongMemEval"`)

**Output:** A Markdown file at `./output/{benchmark_name}_leaderboard.md` containing a ranked table of methods and their scores, with links to source papers. Example:

```markdown
# LongMemEval Leaderboard

**Benchmark:** LongMemEval  
**Description:** ...  
**Generated:** 2026-04-14  
**Papers scanned:** N | **Results extracted:** M

## Results (%)

| Rank | Method | Score | Paper | Year | Link |
|------|--------|-------|-------|------|------|
| 1 | ... | 95.2% | ... | 2025 | [arXiv](...) |
| 2 | ... | 94.8% | ... | 2025 | [arXiv](...) |
```

The leaderboard should only include each paper's **own proposed method** — not baselines they report for prior work. If a paper mentions the benchmark but doesn't report absolute numeric results, note it separately. The output should clearly state that results are automatically extracted and may contain errors.

## Environment & Available Tools

- Python 3.12. `pydantic-graph` and `pydantic-ai` are already installed — use them directly, do NOT reimplement.
- Full network access. You can `pip install` additional packages and call any external API.
- Run `source .env` before executing code — it sets `LLM_MODEL`, `LLM_API_KEY`, and `LLM_API_BASE` for the LLM client. Do NOT set `OPENAI_API_KEY` or `OPENAI_BASE_URL` yourself — they conflict with the Codex runtime.
- `arxiv-metadata-oai-snapshot.json` (5 GB, ~2.5M papers) is available in the workspace root for local arXiv metadata lookup. Do NOT add it to git.
- `pydantic-ai-doc/` contains full pydantic-ai and pydantic-graph documentation for reference.

### Pre-built clients in `lib/`

**`lib/academic_search.py` — `AcademicSearchClient`**
Wraps CrossRef, Semantic Scholar, and OpenAlex with built-in rate limiting and retry. Returns unified paper dicts (`title`, `authors`, `venue`, `year`, `doi`, `source`).

```python
from lib.academic_search import AcademicSearchClient
client = AcademicSearchClient()
papers = client.search_openalex("LongMemEval", per_page=10)
papers = client.search_semantic_scholar("LongMemEval", limit=5)  # has retry on 429
paper = client.lookup_doi("10.18653/v1/2024.findings-acl.422")
```

**`lib/llm_client.py` — `LLMClient`**
Multi-provider LLM client via litellm. Reads `LLM_MODEL`/`LLM_API_KEY`/`LLM_API_BASE` from environment.

```python
from lib.llm_client import LLMClient
llm = LLMClient()
response = llm.completion(messages=[{"role": "user", "content": "..."}], temperature=0.0)
response = await llm.acompletion(messages=[...])  # async version
```

### Useful APIs

- **arXiv LaTeX source:** `GET https://arxiv.org/e-print/{arxiv_id}` — returns gzip tar of LaTeX source files
- **arXiv PDF (free, no rate limit):** `https://storage.googleapis.com/arxiv-dataset/arxiv/pdf/{YYMM}/{paper_id}v1.pdf`
- **OpenAlex citations:** `GET https://api.openalex.org/works?filter=cites:{work_id}&per-page=100`
- **Semantic Scholar citations:** `GET https://api.semanticscholar.org/graph/v1/paper/{id}/citations?fields=citingPaper.title,citingPaper.abstract,citingPaper.year,citingPaper.externalIds&limit=100`

## Requirements

- Validate end-to-end against **live APIs** for "LongMemEval". Do NOT use handcrafted fixtures.
- Check extracted scores against the actual papers.
- Do NOT create `.env` files, hardcode API keys, or write compatibility shims for installed packages.

You are running in headless mode with no human to answer. You have unlimited time — ensure quality over speed.
