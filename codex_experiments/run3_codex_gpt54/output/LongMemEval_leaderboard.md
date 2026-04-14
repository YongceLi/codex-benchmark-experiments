# LongMemEval Leaderboard

**Benchmark:** LongMemEval  
**Description:** Recent large language model (LLM)-driven chat assistant systems have integrated memory components to track user-assistant chat histories, enabling more accurate and personalized responses. However, their long-term memory capabilities in sustained interactions remain underexplored.  
**Generated:** 2026-04-14  
**Papers scanned:** 15 | **Results extracted:** 22  
**Important:** Results are automatically extracted from papers and may contain errors. Please verify important numbers against the source papers.

**Canonical benchmark paper:** [LongMemEval: Benchmarking Chat Assistants on Long-Term Interactive Memory](http://arxiv.org/abs/2410.10813)

## Results: LongMemEval

| Rank | Method | Score | Paper | Year | Link |
|------|--------|-------|-------|------|------|
| 1 | Reverie [n=500, GPT-4o judge; force_cortex=True (layered retrieval) per experimental protocol] | 94.6% (473/500) | Reverie: A Two-Layer Architecture for Persistent AI Memory and the Saturation of LongMemEval | 2026 | [source](https://doi.org/10.5281/zenodo.18943822) |

## Results: LongMemEval-S (accuracy (%), higher is better)

| Rank | Method | Score | Paper | Year | Link |
|------|--------|-------|-------|------|------|
| 1 | SmartSearch (index-free) [All systems use gpt-4.1-mini as answer LLM and gpt-4o-mini as judge. Tok.: 3,392] | 88.4 | SmartSearch: How Ranking Beats Structure for Conversational Memory Retrieval | 2026 | [source](https://arxiv.org/abs/2603.15599) |
| 2 | SmartSearch (indexed) [All systems use gpt-4.1-mini as answer LLM and gpt-4o-mini as judge. Tok.: 3,393] | 87.6 | SmartSearch: How Ranking Beats Structure for Conversational Memory Retrieval | 2026 | [source](https://arxiv.org/abs/2603.15599) |

## Results: LongMemEval (F1, higher is better)

| Rank | Method | Score | Paper | Year | Link |
|------|--------|-------|-------|------|------|
| 1 | Entropic Context Shaping (ECS) [Qwen2.5-7B-Instruct] [Session-level selection; model: Qwen2.5-7B-Instruct] | F1=0.152 | Entropic Context Shaping: Information-Theoretic Filtering for Context-Aware LLM Agents | 2026 | [source](https://arxiv.org/abs/2601.11585) |
| 2 | Entropic Context Shaping (ECS) [Llama-3.1-8B-Instruct] [Session-level selection; model: Llama-3.1-8B-Instruct] | F1=0.139 | Entropic Context Shaping: Information-Theoretic Filtering for Context-Aware LLM Agents | 2026 | [source](https://arxiv.org/abs/2601.11585) |

## Results: LongMemEval$_ s $ (Score, higher is better)

| Rank | Method | Score | Paper | Year | Link |
|------|--------|-------|-------|------|------|
| 1 | Zep [Model: gpt-4o] | 71.2% | Zep: A Temporal Knowledge Graph Architecture for Agent Memory | 2025 | [source](https://arxiv.org/abs/2501.13956) |
| 2 | Zep [Model: gpt-4o-mini] | 63.8% | Zep: A Temporal Knowledge Graph Architecture for Agent Memory | 2025 | [source](https://arxiv.org/abs/2501.13956) |

## Results: LongMemEval (Session granularity) (Hit@5, higher is better)

| Rank | Method | Score | Paper | Year | Link |
|------|--------|-------|-------|------|------|
| 1 | MemX [FTS5 keyword index; 19,195 records] | 24.6% | MemX: A Local-First Long-Term Memory System for AI Assistants | 2026 | [source](https://arxiv.org/abs/2603.16171) |

## Results: LongMemEval (Session granularity) (MRR, higher is better)

| Rank | Method | Score | Paper | Year | Link |
|------|--------|-------|-------|------|------|
| 1 | MemX [FTS5 keyword index; 19,195 records] | 0.183 | MemX: A Local-First Long-Term Memory System for AI Assistants | 2026 | [source](https://arxiv.org/abs/2603.16171) |

## Results: LongMemEval (Round granularity) (Hit@5, higher is better)

| Rank | Method | Score | Paper | Year | Link |
|------|--------|-------|-------|------|------|
| 1 | MemX [FTS5 keyword index; 100,486 records] | 27.0% | MemX: A Local-First Long-Term Memory System for AI Assistants | 2026 | [source](https://arxiv.org/abs/2603.16171) |

## Results: LongMemEval (Round granularity) (MRR, higher is better)

| Rank | Method | Score | Paper | Year | Link |
|------|--------|-------|-------|------|------|
| 1 | MemX [FTS5 keyword index; 100,486 records] | 0.207 | MemX: A Local-First Long-Term Memory System for AI Assistants | 2026 | [source](https://arxiv.org/abs/2603.16171) |

## Results: LongMemEval (Fact granularity) (Hit@5, higher is better)

| Rank | Method | Score | Paper | Year | Link |
|------|--------|-------|-------|------|------|
| 1 | MemX [FTS5 keyword index; 220,349 records] | 51.6% | MemX: A Local-First Long-Term Memory System for AI Assistants | 2026 | [source](https://arxiv.org/abs/2603.16171) |

## Results: LongMemEval (Fact granularity) (MRR, higher is better)

| Rank | Method | Score | Paper | Year | Link |
|------|--------|-------|-------|------|------|
| 1 | MemX [FTS5 keyword index; 220,349 records] | 0.380 | MemX: A Local-First Long-Term Memory System for AI Assistants | 2026 | [source](https://arxiv.org/abs/2603.16171) |

## Results: LongMemEval (Multi-session) (F1, higher is better)

| Rank | Method | Score | Paper | Year | Link |
|------|--------|-------|-------|------|------|
| 1 | FieldMem [Question type: Multi-session reasoning] | 0.042 | Field-Theoretic Memory for AI Agents: Continuous Dynamics for Context Preservation | 2026 | [source](https://arxiv.org/abs/2602.21220) |

## Results: LongMemEval (Temporal-reasoning) (F1, higher is better)

| Rank | Method | Score | Paper | Year | Link |
|------|--------|-------|-------|------|------|
| 1 | FieldMem [Question type: Temporal reasoning] | 0.120 | Field-Theoretic Memory for AI Agents: Continuous Dynamics for Context Preservation | 2026 | [source](https://arxiv.org/abs/2602.21220) |

## Results: LongMemEval (Retrieval Recall - Multi-session) (Retrieval Recall, higher is better)

| Rank | Method | Score | Paper | Year | Link |
|------|--------|-------|-------|------|------|
| 1 | FieldMem [Question type: Multi-session retrieval recall] | 0.230 | Field-Theoretic Memory for AI Agents: Continuous Dynamics for Context Preservation | 2026 | [source](https://arxiv.org/abs/2602.21220) |

## Results: LongMemEval (Retrieval Recall - Knowledge-update) (Retrieval Recall, higher is better)

| Rank | Method | Score | Paper | Year | Link |
|------|--------|-------|-------|------|------|
| 1 | FieldMem [Question type: Knowledge-update retrieval recall] | 0.147 | Field-Theoretic Memory for AI Agents: Continuous Dynamics for Context Preservation | 2026 | [source](https://arxiv.org/abs/2602.21220) |

## Results: LongMemEval$_S$ (LLM judge (%), higher is better)

| Rank | Method | Score | Paper | Year | Link |
|------|--------|-------|-------|------|------|
| 1 | ENGRAM-R [Overall (multi-session + temporal) slice] | 59.8 | Reuse, Don't Recompute: Efficient Large Reasoning Model Inference via Memory Orchestration | 2025 | [source](https://arxiv.org/abs/2511.12987) |

## Results: LongMemEval_O (Accuracy, higher is better)

| Rank | Method | Score | Paper | Year | Link |
|------|--------|-------|-------|------|------|
| 1 | STITCH [Average Accuracy on LongMemEval_O (N = 50). Following LongMemEval, accuracy is reported as the metric.] | 0.860 | Grounding Agent Memory in Contextual Intent | 2026 | [source](https://arxiv.org/abs/2601.10702) |

## Results: LongMemEvalS (Accuracy, higher is better)

| Rank | Method | Score | Paper | Year | Link |
|------|--------|-------|-------|------|------|
| 1 | Chronos High [Uses Claude Opus 4.6 as the generation model.] | 95.60% | Chronos: Temporal-Aware Conversational Agents with Structured Event Retrieval for Long-Term Memory | 2026 | [source](https://arxiv.org/abs/2603.16862) |
| 2 | Chronos Low [Uses GPT-4o as the generation model.] | 92.60% | Chronos: Temporal-Aware Conversational Agents with Structured Event Retrieval for Long-Term Memory | 2026 | [source](https://arxiv.org/abs/2603.16862) |

## Results: LongMemEval-S (LLJ accuracy, higher is better)

| Rank | Method | Score | Paper | Year | Link |
|------|--------|-------|-------|------|------|
| 1 | TiMem [Reported with gpt-4o-mini-2024-07-18 as the answer model; also reports 78.96% ± 0.26% with gpt-4o-2024-11-20.] | 76.88% ± 0.30% | TiMem: Temporal-Hierarchical Memory Consolidation for Long-Horizon Conversational Agents | 2026 | [source](https://arxiv.org/abs/2601.02845) |

## Mentioned Without Absolute Numeric Results

| Paper | Year | Note | Link |
|-------|------|------|------|
| SelRoute: Query-Type-Aware Routing for Long-Term Conversational Memory Retrieval | 2026 | No validated absolute numeric result for the paper's own method was found in the fetched snippets. | [source](https://arxiv.org/abs/2604.02431) |
| LongMemEval: Benchmarking Chat Assistants on Long-Term Interactive Memory | 2024 | The provided snippets describe the benchmark and proposed memory design optimizations but do not contain any absolute numeric benchmark scores. They only state that "Extensive experiments show that these optimizations greatly improve both memory recall and downstream question answering on ." (the benchmark name appears truncated) and mention a relative "30% accuracy drop" experienced by other systems, but no absolute results for the paper's own methods are present in the snippets. | [source](https://arxiv.org/abs/2410.10813) |
| Chain-of-Memory: Lightweight Memory Construction with Dynamic Evolution for LLM Agents | 2026 | No validated absolute numeric result for the paper's own method was found in the fetched snippets. | [source](https://arxiv.org/abs/2601.14287) |
| Beyond Dialogue Time: Temporal Semantic Memory for Personalized LLM Agents | 2026 | The provided snippets reference LongMemEval and tables (e.g., table/main_results_longmemeval, tab:catwise_acc_longmemeval) but do not include any absolute numeric accuracy scores for the paper's proposed method. The only numeric claim present is a relative statement of improvement ("up to 12.2% absolute improvement in accuracy") without giving the actual LongMemEval accuracy values. According to the extraction rules, we must not create leaderboard entries when only relative improvements are provided and no absolute scores are shown. | [source](https://arxiv.org/abs/2601.07468) |
| Query-Focused Retrieval Heads Improve Long-Context Reasoning and Re-ranking | 2025 | The provided paper snippets mention evaluation on LongMemEval and claim relative improvements (e.g., "improves performance by over 10% on both datasets"), but the snippets do not contain any absolute numeric scores (accuracy, recall, or other metrics) for LongMemEval. Because the instructions require absolute numeric results to create leaderboard rows, no entries can be extracted from the given text. | [source](https://arxiv.org/abs/2506.09944) |

## Extraction Notes

- Dropped 'SelRoute (bge-base-en-v1.5)' from 'SelRoute: Query-Type-Aware Routing for Long-Term Conversational Memory Retrieval' because the evidence quote was not found in the fetched snippets.
- Dropped 'SelRoute (bge-small-en-v1.5)' from 'SelRoute: Query-Type-Aware Routing for Long-Term Conversational Memory Retrieval' because the evidence quote was not found in the fetched snippets.
- Dropped 'Ours (GPT-4o-mini)' from 'Chain-of-Memory: Lightweight Memory Construction with Dynamic Evolution for LLM Agents' because it does not match the paper's proposed method names.
- Dropped 'Ours (Qwen3-32B)' from 'Chain-of-Memory: Lightweight Memory Construction with Dynamic Evolution for LLM Agents' because it does not match the paper's proposed method names.
