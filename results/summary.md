# Pilot results

Usable tasks: **11** (human reference passes all checks).
Excluded (reference itself fails the checks): papermark-a7926ed6, papermark-bf2ac83a.

## Automatic checks

| Model | Tasks | Passed checks | Did not touch a needed layer | Failures with errors in files the model did not edit |
|---|---|---|---|---|
| gemini_gemini-3.8-flash | 11 | 8 (73%) | 1 (9%) | 0 of 3 (0%) |
| gemini_gemma-4-31b-it | 5 | 4 (80%) | 2 (40%) | 0 of 1 (0%) |
| openrouter_nvidia_nemotron-3-ultra-550b-a55b_free | 11 | 8 (73%) | 5 (45%) | 0 of 3 (0%) |

## Manual labels

Labelled failed solutions: **8**; with at least one cross-layer error: **3 (38%)**.

| Error type | Count |
|---|---|
| HALLUCINATED_API | 5 |
| SYNTAX_OR_TYPE_LOCAL | 3 |
| CONTRACT_TYPE_BROKEN | 2 |
| OTHER | 2 |
| LAYER_NOT_UPDATED | 1 |

## Sentence for your CV / proposal (check the numbers before using)

> In a pilot on 11 multi-layer pull requests from 2 open-source TypeScript web applications, 3 LLMs were asked to re-implement each feature; 38% of failed attempts broke consistency between layers, most often `CONTRACT_TYPE_BROKEN`.
