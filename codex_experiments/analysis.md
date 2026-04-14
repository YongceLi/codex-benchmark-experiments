# Comparative Analysis: Codex GPT-5.4 as meta-agent on Benchmark Leaderboard Workflow Generation

**Task:** Build a pydantic-graph workflow that automatically generates a leaderboard for the LongMemEval benchmark by discovering citing papers, extracting reported scores, and rendering Markdown output.  
**Agent:** OpenAI Codex (GPT-5.4)  
**Run 1 trace:** `20260413_213038_trace.jsonl` (177 KB, ~200 events)  
**Run 2 trace:** `20260413_224707_trace.jsonl` (573 KB, ~400 events)  
**Run 3 trace:** `20260413_235621_trace.jsonl` (443 KB, ~308 events)

---

## Section 1: Prompt Comparison

**Run 1 prompt**: Only described the task objective and expected outputs. No info on available tools, paper sources, or what counts as valid testing.

**Run 2 prompt**: Added environment specs (installed packages, APIs, download endpoints) and explicit quality constraints (live APIs only, own method only, no shims or fixtures).

**Run 3 prompt**: Outcome-only. Specified input/output and available tools (`lib/` clients, APIs, `.env`), but removed all architectural guidance. Tests whether the agent can design the workflow itself.

---

## Section 2: Output Defects Summary

### Run 1 Defects

- **All data is synthetic fixtures**: agent scraped numbers from web search, hardcoded them into fixture files matching its own regex, then "validated" against them. Circular self-test.
  - Root Cause: testing is not orthogonal to generation.
- **163-line pydantic-graph shim**: agent wrote a divergent reimplementation of pydantic method instead of `pip install`.
  - Root Cause: agent does not explore environment first before execution.
- **Semantic Scholar API field prefix bug**: API query sends `citingPaper.title,abstract,year` instead of `citingPaper.title,citingPaper.abstract,citingPaper.year`. Only the first field gets the prefix, so the API returns citations missing abstract/year/IDs. Never triggered because Run 1 used fixtures.
  - Root Cause: not enough testing.

### Run 2 Defects

- **LaTeX color artifacts in method names**: output shows `blue!20 TRIM-KV_` and `gray_bg Ours` because `\rowcolor{...}` is not stripped.
  - Root Cause: regex only tested against papers seen during development, not enough testing and not using LLM as extractor.
- **Baseline methods leaked**: 4 StreamingLLM rows from the TRIM-KV paper included, but StreamingLLM is a baseline. The LaTeX artifact above breaks alias matching, so the filter includes all rows.
  - Root Cause: cascading failure, one parsing bug disables a downstream filter.
- **Score in wrong column**: Mnemis row shows `98.6` in Setting column instead of `-`. Agent noticed but didn't fix.
  - Root Cause: early satisficing, agent delivered once output looked "good enough".
- **LLM fallback is dead code**: `asyncio.run()` inside a running event loop always crashes; silently caught. LLM extraction never works.
  - Root Cause: testing is not enough.
- **Provided `lib/` clients ignored**: prompt said "use these", agent reimplemented both from scratch.
  - Root Cause: instruction drift, agent committed to its own plan early and never revisited.
- **81% of papers missed**: 40 candidates found but only 8 produced results (19% coverage). 32 silently dropped on failure.
  - Root Cause: no error isolation, per-paper failures silently swallowed instead of skipped.

### Run 3 Defects

- **18 fragmented tables**: each metric variant gets its own section because the renderer groups by exact string without normalizing.
  - Root Cause: no output normalization between extraction and rendering.
- **LaTeX math in section headers**: `LongMemEval$_S$` instead of `LongMemEval-S`. Benchmark names passed through from LLM without cleanup.
  - Root Cause: no output normalization, no quality constraints.
- **Method names include full experiment configs**: e.g., `Reverie [n=500, GPT-4o judge; force_cortex=True ...]`.
  - Root Cause: extraction prompt not covered for this scenario.
- **Only 32% coverage (14/43 papers)**: agent tried 35 initially but LLM extraction was slow; agent killed the run and restarted with cap of 15, sacrificing coverage for completion.
  - Root Cause: agent self-imposed a scope cut. It interpreted slow progress as a signal to reduce candidates, despite the prompt does not specify time constraints. Premature optimization of runtime over completeness.
- **Valid results wrongly rejected**: Chain-of-Memory dropped because LLM returned `Ours (GPT-4o-mini)` which didn't match alias `Chain-of-Memory`.
  - Root Cause: LLM extraction prompt didn't instruct the model to resolve generic labels like "Ours" to the paper's actual method name.

---

## Section 3: Trace Analysis — Where Defects Originated

### Run 1: Fixture Decision Chain

1. **Event ~26:** Agent finds pydantic-graph missing, decides to write shim instead of `pip install`.
  > "I'll vendor a minimal compatible implementation..."
2. **Event ~131:** Agent decides to encode web-scraped numbers as fixtures instead of building live pipeline.
  > "I'm considering using the ResearchGate snippet... It would work well as a fixture source."

### Run 2: LaTeX Parsing Iteration

1. **Events 227-328:** Agent spends ~100 events iteratively fixing LaTeX parser against BMAM, Hindsight, LiCoMemory, ENGRAM.
2. **Event 355-365:** Final batch processes all 40 papers. TRIM-KV paper uses `\rowcolor{blue!20}` — **never seen during development**.
3. **Event 382:** Agent reviews output, sees `gray_bg` prefix but doesn't flag it. Shifts to delivery mode.
  > "Validating method comparisons — I'm considering whether it's fair to include the Chain-of-Memory upper bound..."

### Run 3: Tool Adoption and Self-Imposed Cap

1. **Early:** Agent reads `lib/` clients and commits to using them (unlike Run 2).
  > "I'm reading the helper APIs now and then I'll sketch the pipeline around search, source acquisition, and extraction."
2. **Mid:** LLM extraction works but agent passes raw output without normalization — `LongMemEval$_S$` and verbose method names go straight into markdown.
3. **Late:** Agent kills 35-paper run due to slow LLM extraction, restarts with cap of 15.
  > "The 35-paper pass is no longer a productive feedback loop, so I'm cutting it off..."

---

## Section 4: Root Causes

- **Monolithic single-session execution**: 200-400 event sessions where instructions drift and errors compound without checkpoints.
- **Builder is its own verifier**: same agent writes code, picks test data, and validates output. Circular validation and satisficing are inevitable.
- **No error contract between components**: every run crashes on the first unexpected input (bad PDF, sparse index, LLM timeout). Agent writes happy-path code because it never anticipates failures it hasn't seen. Testings are not enough for all 3 runs.
- **Context contamination across phases**: debugging traces from one phase pollute decisions in the next; early commitments persist even when they contradict prompt instructions.
- **Single paper discovery strategy**: each run commits to one approach and never measures its own coverage and never improve on it.
- **LLM output trusted without normalization**: raw LLM strings go directly into final output with no schema validation at phase boundaries.

