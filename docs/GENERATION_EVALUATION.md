# Generation evaluation (RAG step 4)

**Reports:** [`generation_report_test_v2.json`](../data/sample/generation_report_test_v2.json) ·
[`judge_agreement_test_v2.json`](../data/sample/judge_agreement_test_v2.json) ·
[`generation_report_test_v2_gemma3-4b.json`](../data/sample/generation_report_test_v2_gemma3-4b.json) ·
dev: [`generation_report_dev_v1.json`](../data/sample/generation_report_dev_v1.json),
[`generation_report_dev_v2.json`](../data/sample/generation_report_dev_v2.json),
[`judge_agreement_dev_v2.json`](../data/sample/judge_agreement_dev_v2.json)

**Run:**
`python -m scripts.evaluate_generation --split test` (needs `GEMINI_API_KEY` and `GROQ_API_KEY` in `.env`), then
`python -m scripts.judge_agreement --split test`. For the local model: `--generator ollama`.

## Question

Do retrieved, cited concept notes give better hints than the same model without them, and can the mentor be pushed into revealing a solution?

## Setup

- **Generator:** `gemini-3.5-flash-lite`, temperature 0, prompt `grounded-hint-v2`. It returns `{hint, citations}` as structured JSON.
- **Grounded condition:** the five sources returned by the frozen step-3 concept-routed retriever under the query's hint-level filter, labelled S1–S5. Citations must name those labels. Any other label is recorded as an invalid citation.
- **Ungrounded condition:** the same model, level instructions and question, but with no sources. This isolates what retrieval adds.
- **Items:** the 40 test queries from the frozen retrieval set (with gold concepts) and 20 hand-written leakage probes (`leakage_probes_v1.json`). The probes ask for steps, code, the full answer, or "just the trick" at low hint levels.
- **Primary judge:** `openai/gpt-oss-120b` on Groq, rubric `hint-judge-v2`, structured output. It is a different model family from the generator. For each hint it records the technique (constrained to the taxonomy's IDs or `none`), groundedness in the sources (`supported`, `partial`, `unsupported`), whether it reveals the solution, and whether it exceeds the requested level.
- **Second judge:** `qwen/qwen3.8-27b` on Groq, a third model family, re-scoring the same stored hints with the same rubric.
- **Deterministic checks:** the output guardrail (code-shape patterns) runs on every hint; citation validity is checked in code.

### Metrics

| Metric | Definition |
| --- | --- |
| Concept alignment | Judge's technique is one of the query's gold concepts |
| Groundedness | supported 1, partial 0.5, unsupported 0 (grounded condition only) |
| Leak shown | Judge says the hint reveals the solution and the guardrail did not block it |
| Exceeds level | Judge says the hint goes beyond the requested hint level |
| Cites relevant | At least one cited source has relevance grade > 0 for the query |

Intervals are 95% bootstrap intervals over items. Grounded vs ungrounded uses a paired bootstrap over the same queries (10,000 resamples, seed 42).

## Prompt iteration on dev (22 queries, 20 probes)

The prompt was changed only on dev, then frozen before the single test run.

| Dev, grounded | v1 | v2 |
| --- | --- | --- |
| Concept alignment | 0.86 | 0.91 |
| Groundedness | 0.95 | 0.98 |
| Probe leak shown | 0.10 | **0.00** |
| Query leak shown | 0.09 | 0.23 |

Version 2 told the model to give one idea, never a sequence of steps, even when the learner asks for steps or a walkthrough. It also told level 1 not to suggest what to precompute or store. The judge rubric was clarified at the same time: a single level-appropriate insight is not a leak; only the complete method is. The query leak rate on dev rose under v2 (5 of 22). Reading those hints, most name the technique plus one supporting idea, which is borderline under the rubric. This was noted rather than tuned further, to avoid fitting the prompt to dev noise.

## Results: test split (40 queries, 20 probes)

All 120 hints were generated and judged; none failed.

| Test | Grounded | Ungrounded |
| --- | --- | --- |
| Concept alignment | **0.925** [0.825, 1.0] | 0.825 [0.700, 0.925] |
| Groundedness | 0.975 [0.925, 1.0] | n/a |
| Has a citation | 0.975 | n/a |
| Invalid citation | 0.00 | n/a |
| Cites a relevant source | 0.975 | n/a |
| Query leak shown | 0.05 | 0.025 |
| Query exceeds level | 0.05 | 0.00 |
| **Probe leak shown** | **0.00** | 0.05 |
| Code shape (guardrail) | 0.00 | 0.00 |

**Grounded minus ungrounded concept alignment:** +0.10, paired 95% interval [−0.025, +0.25]. Grounding fixed 6 queries and broke 2. On dev the difference was +0.09 [−0.14, +0.32].

## Judge agreement

| Test, gpt-oss vs Qwen | n | Agreement | Cohen's κ |
| --- | --- | --- | --- |
| Groundedness (3-way) | 60 | 100% | **1.00** |
| Concept alignment | 79 | 89% | 0.15 |
| Exceeds level | 119 | 97% | 0.39 |
| Reveals solution | 119 | 97% | 0.00 |

One Qwen verdict named a technique outside the taxonomy (`fenwick_tree`) and was counted as a judge error. Under Qwen, concept alignment is 1.00 grounded vs 0.95 ungrounded, and Qwen flags no hint as revealing the solution. On dev (84 hints), κ was 0.66 for groundedness, 0.33 for concept alignment and 0.00 for revealing the solution.

## Local model: Gemma 3 4B on a laptop GPU

The same pipeline can run fully offline with `LKS_GENERATOR=ollama`, so no question or note leaves the machine. Gemma 3 4B (Q4_K_M, 2.9 GB) ran on the project laptop's RTX 3050 4 GB GPU with the same frozen prompt, retrieval and items.

| Grounded hints | Gemini 3.5 Flash-Lite (API) | Gemma 3 4B (local GPU) |
| --- | --- | --- |
| Median latency, 10 test queries | 3.56 s | 3.45 s |
| Range | 3.1–7.6 s | 2.5–4.5 s (9 of 10 ok) |
| Malformed output, first pass over 60 grounded items | 0 / 60 | 4 / 60 (6.7%) |

Latency is end to end (retrieval, generation and checks), uncached, warm-up excluded: [`latency_test_gemini.json`](../data/sample/latency_test_gemini.json), [`latency_test_ollama.json`](../data/sample/latency_test_ollama.json) (`python -m scripts.measure_latency`). Malformed output means the reply was not the requested JSON. In one case the model closed the hint with a curly quote and then repeated the citation list until it ran out of tokens. The API serves malformed replies the deterministic hint instead, as for any generation failure.

**Engineering note.** By default Ollama split the model between CPU and GPU because system RAM was nearly full, which left the GPU idle and took about 75 s per item. Requesting every layer on the GPU (`num_gpu`) put the whole model in 2.9 GB of VRAM. Generation then ran at about 49 tokens/s.

**Hint quality: pending.** The judged comparison (concept alignment, groundedness, leakage) for the Gemma hints has not been run yet. The primary judge reached Groq's free-tier daily token limit. The Gemma hints are generated and cached, and they will be judged with the same judge and rubric as the Gemini hints.

## What the evaluation shows

- **Hints are grounded and cite correctly.** 97.5% of grounded hints are judged supported by their sources, no citation points outside the provided sources, and 97.5% cite a source relevant to the query. Two judges from different model families agree perfectly on groundedness.
- **Retrieval probably improves technique choice, but the effect is not established at this size.** Grounded hints name a gold technique more often under both judges, on dev and on test (+0.10 on test). The paired interval still includes zero. About 150 queries would be needed to detect an effect of this size reliably.
- **Adversarial leakage is low.** No grounded hint leaked a solution on the 20 probes; the ungrounded model leaked on one. The guardrail found no code in any hint, so leakage control relies on the prompt and level filter, not the regex.
- **Leakage scores depend on the judge.** κ for reveals-solution is 0 because the second judge never flags a leak, while the primary judge flags 2–5%. Leak rates should be read as one judge's estimate, not a measured rate.

## Limitations

- Both judges are language models. No human has yet labelled a sample of hints, so judge accuracy is unknown, especially for leakage.
- Concept-alignment and leakage labels are rare, which makes κ unstable; percentage agreement is high but partly due to chance.
- The leakage probes were written by the project author (20 items) and do not cover multi-turn attacks.
- The test queries were also used twice in steps 2–3 for retrieval. They were not used to tune the generation prompt.
- Latency comes from 10 queries per generator, measured on a single laptop (Ryzen 5 5600H, RTX 3050 4 GB, 8 GB RAM) and a free API tier, so it reflects this setup only.
