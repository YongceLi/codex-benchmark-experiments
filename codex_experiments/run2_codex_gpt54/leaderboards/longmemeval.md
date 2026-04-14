# LongMemEval Leaderboard

**Benchmark:** LongMemEval
**Source Paper:** [LongMemEval: Benchmarking Chat Assistants on Long-Term Interactive Memory](https://arxiv.org/abs/2410.10813)
**Description:** Recent large language model (LLM)-driven chat assistant systems have integrated memory components to track user-assistant chat histories, enabling more accurate and personalized responses.
**Generated:** 2026-04-14
**Papers scanned:** 40 | **Results extracted:** 24 | **Citation signals confirmed:** 40

> Results are automatically extracted from live paper sources and may contain errors.

## LongMemEval Overall (%)

| Rank | Method | Setting | Score | Paper | Year | Link | Evidence |
|------|--------|---------|-------|-------|------|------|----------|
| 1 | Chronos High (Ours) | - | 95.6% | Chronos: Temporal-Aware Conversational Agents with Structured Event Retrieval for Long-Term Memory | 2026 | [arXiv](https://arxiv.org/abs/2603.16862) | `tab:llm_comparison` |
| 2 | Chronos Low (Ours) | - | 92.6% | Chronos: Temporal-Aware Conversational Agents with Structured Event Retrieval for Long-Term Memory | 2026 | [arXiv](https://arxiv.org/abs/2603.16862) | `tab:main_results` |
| 3 | MemReader-4B-GRPO | - | 83% | MemReader: From Passive to Active Extraction for Long-Term Agent Memory | 2026 | [arXiv](https://arxiv.org/abs/2604.07877) | `tab:compare` |
| 4 | MemReader-0.6B | - | 80.2% | MemReader: From Passive to Active Extraction for Long-Term Agent Memory | 2026 | [arXiv](https://arxiv.org/abs/2604.07877) | `tab:compare` |
| 5 | MemReader-4B-SFT | - | 80% | MemReader: From Passive to Active Extraction for Long-Term Agent Memory | 2026 | [arXiv](https://arxiv.org/abs/2604.07877) | `tab:compare` |
| 6 | blue!20 TRIM-KV_ 32768 | - | 44.8% | Cache What Lasts: Token Retention for Memory-Bounded KV Cache in LLMs | 2025 | [arXiv](https://arxiv.org/abs/2512.03324) | `tab:long_mem_full` |
| 7 | blue!20 TRIM-KV_ 16384 | - | 38.6% | Cache What Lasts: Token Retention for Memory-Bounded KV Cache in LLMs | 2025 | [arXiv](https://arxiv.org/abs/2512.03324) | `tab:long_mem_full` |
| 8 | blue!20 TRIM-KV_ 8192 | - | 34% | Cache What Lasts: Token Retention for Memory-Bounded KV Cache in LLMs | 2025 | [arXiv](https://arxiv.org/abs/2512.03324) | `tab:long_mem_full` |
| 9 | StreamingLLM_ 32768 | - | 27.8% | Cache What Lasts: Token Retention for Memory-Bounded KV Cache in LLMs | 2025 | [arXiv](https://arxiv.org/abs/2512.03324) | `tab:long_mem_full` |
| 10 | blue!20 TRIM-KV_ 4096 | - | 26.8% | Cache What Lasts: Token Retention for Memory-Bounded KV Cache in LLMs | 2025 | [arXiv](https://arxiv.org/abs/2512.03324) | `tab:long_mem_full` |
| 11 | StreamingLLM_ 16384 | - | 19% | Cache What Lasts: Token Retention for Memory-Bounded KV Cache in LLMs | 2025 | [arXiv](https://arxiv.org/abs/2512.03324) | `tab:long_mem_full` |
| 12 | StreamingLLM_ 8192 | - | 13% | Cache What Lasts: Token Retention for Memory-Bounded KV Cache in LLMs | 2025 | [arXiv](https://arxiv.org/abs/2512.03324) | `tab:long_mem_full` |
| 13 | StreamingLLM_ 4096 | - | 10.2% | Cache What Lasts: Token Retention for Memory-Bounded KV Cache in LLMs | 2025 | [arXiv](https://arxiv.org/abs/2512.03324) | `tab:long_mem_full` |

## LongMemEval Overall J (%)

| Rank | Method | Setting | Score | Paper | Year | Link | Evidence |
|------|--------|---------|-------|-------|------|------|----------|
| 1 | ENGRAM | 1.0K-1.2K tokens | 71.4% | ENGRAM: Effective, Lightweight Memory Orchestration for Conversational Agents | 2025 | [arXiv](https://arxiv.org/abs/2511.12960) | `tab:longmemeval` |
| 2 | Memory-R1-GRPO | - | 57.8% | Memory-R1: Enhancing Large Language Model Agents to Manage and Utilize Memories via Reinforcement Learning | 2025 | [arXiv](https://arxiv.org/abs/2508.19828) | `tab:longmemeval-overall-results` |
| 3 | Memory-R1-PPO | - | 55.2% | Memory-R1: Enhancing Large Language Model Agents to Manage and Utilize Memories via Reinforcement Learning | 2025 | [arXiv](https://arxiv.org/abs/2508.19828) | `tab:longmemeval-overall-results` |

## LongMemEval Accuracy (%)

| Rank | Method | Setting | Score | Paper | Year | Link | Evidence |
|------|--------|---------|-------|-------|------|------|----------|
| 1 | gray_bg Ours (Qwen3-32B) | - | 86.54% | Chain-of-Memory: Lightweight Memory Construction with Dynamic Evolution for LLM Agents | 2026 | [arXiv](https://arxiv.org/abs/2601.14287) | `tab:upper_bound` |
| 2 | gray_bg Ours (GPT-4o-mini) | - | 84.62% | Chain-of-Memory: Lightweight Memory Construction with Dynamic Evolution for LLM Agents | 2026 | [arXiv](https://arxiv.org/abs/2601.14287) | `tab:upper_bound` |

## LongMemEval F1 (%)

| Rank | Method | Setting | Score | Paper | Year | Link | Evidence |
|------|--------|---------|-------|-------|------|------|----------|
| 1 | Memory-R1-GRPO | - | 46.7% | Memory-R1: Enhancing Large Language Model Agents to Manage and Utilize Memories via Reinforcement Learning | 2025 | [arXiv](https://arxiv.org/abs/2508.19828) | `tab:longmemeval-overall-results` |
| 2 | Memory-R1-PPO | - | 43.6% | Memory-R1: Enhancing Large Language Model Agents to Manage and Utilize Memories via Reinforcement Learning | 2025 | [arXiv](https://arxiv.org/abs/2508.19828) | `tab:longmemeval-overall-results` |

## LongMemEval Overall B1 (%)

| Rank | Method | Setting | Score | Paper | Year | Link | Evidence |
|------|--------|---------|-------|-------|------|------|----------|
| 1 | Memory-R1-GRPO | - | 41.1% | Memory-R1: Enhancing Large Language Model Agents to Manage and Utilize Memories via Reinforcement Learning | 2025 | [arXiv](https://arxiv.org/abs/2508.19828) | `tab:longmemeval-overall-results` |
| 2 | Memory-R1-PPO | - | 39.5% | Memory-R1: Enhancing Large Language Model Agents to Manage and Utilize Memories via Reinforcement Learning | 2025 | [arXiv](https://arxiv.org/abs/2508.19828) | `tab:longmemeval-overall-results` |

## LongMemEval-S Overall (%)

| Rank | Method | Setting | Score | Paper | Year | Link | Evidence |
|------|--------|---------|-------|-------|------|------|----------|
| 1 | Mnemis | 98.6 | 91.6% | Mnemis: Dual-Route Retrieval on Hierarchical Graphs for Long-Term LLM Memory | 2026 | [arXiv](https://arxiv.org/abs/2602.15313) | `tab:lme_full` |
| 2 | gray!10 TiMem (Ours) | - | 78.96% | TiMem: Temporal-Hierarchical Memory Consolidation for Long-Horizon Conversational Agents | 2026 | [arXiv](https://arxiv.org/abs/2601.02845) | `tab:longmemeval_detailed` |

## Coverage Notes

- Candidate papers discovered: 40
- Papers with no extracted rows: 32
- Discovery combines the local arXiv metadata snapshot with live OpenAlex search results.
- Extraction uses live arXiv source downloads and table parsing; scores are grouped into metric-specific sections to avoid mixing incompatible metrics.

## Verification Samples

- `Chronos High (Ours)` in *Chronos: Temporal-Aware Conversational Agents with Structured Event Retrieval for Long-Term Memory* -> 95.6% from `tab:llm_comparison`: Comparison of systems with more advanced LLMs on LongMemEval. :: Chronos High (Ours) | 95.60 | 100.00 | 88.72 | 100.00 | 100.00 | 98.57 | 95.50
- `Chronos Low (Ours)` in *Chronos: Temporal-Aware Conversational Agents with Structured Event Retrieval for Long-Term Memory* -> 92.6% from `tab:main_results`: Comparison of Chronos Low with state-of-the-art conversational memory systems on LongMemEval. :: Chronos Low (Ours) | 92.60 | 96.15 | 91.73 | 100.00 | 80.00 | 94.29 | 90.23
- `MemReader-4B-GRPO` in *MemReader: From Passive to Active Extraction for Long-Term Agent Memory* -> 83% from `tab:compare`: Main accuracy and average token consumption per extraction on LongMemEval. SS denotes single-session tasks. :: MemReader-4B-GRPO | 922 | 94.29% | 73.21% | 90.00% | 73.68% | 91.03% | 84.21% | 83.00%
- `ENGRAM` in *ENGRAM: Effective, Lightweight Memory Orchestration for Conversational Agents* -> 71.4% from `tab:longmemeval`: Performance comparison on the LongMemEval benchmark. :: Overall J | 56.20% | 71.40%
- `Memory-R1-GRPO` in *Memory-R1: Enhancing Large Language Model Agents to Manage and Utilize Memories via Reinforcement Learning* -> 57.8% from `tab:longmemeval-overall-results`: Overall results on the LongMemEval benchmark. We report the mean scores across all six evaluation dimensions. The best results are marked in bold :: Memory-R1-GRPO | 46.70 | 41.10 | 57.80
- `Memory-R1-PPO` in *Memory-R1: Enhancing Large Language Model Agents to Manage and Utilize Memories via Reinforcement Learning* -> 55.2% from `tab:longmemeval-overall-results`: Overall results on the LongMemEval benchmark. We report the mean scores across all six evaluation dimensions. The best results are marked in bold :: Memory-R1-PPO | 43.60 | 39.50 | 55.20
