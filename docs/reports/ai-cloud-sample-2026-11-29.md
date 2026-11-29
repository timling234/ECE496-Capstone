# ASAP model and prompt comparison

Cloud smoke comparison: two configured DeepSeek models × three prompts × the same one text case. Six requests maximum; no retries or production changes.

Draft expected label; one sample cannot establish accuracy or a performance ranking.

## Findings and recommendation

- One identical short research-link post was used for all six configurations. These results measure a smoke check, not general performance.
- The production model and prompt were not changed. Cloud usage is limited to six attempts, with no retries.
- Flash: legacy baseline asked for human review; the current publication prompt and checklist approved the post. V4 Pro approved it under all three prompts.
- Reported usage across six successful requests: 4107 tokens. Monetary cost is not estimated because provider pricing is not configured.

## Appendix — model performance summary

| Model | Prompt | Attempted / cases | Correct / cases | Errors | False approve | False reject | Needs review | Mean seconds | Tokens in/out | Cost |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| deepseek-flash | baseline | 1/1 | 0/1 | 0 | 0 | 0 | 1 | 5.618 | 290/181 | Not available; provider pricing not configured |
| deepseek-flash | publication | 1/1 | 1/1 | 0 | 0 | 0 | 0 | 3.868 | 565/149 | Not available; provider pricing not configured |
| deepseek-flash | checklist | 1/1 | 1/1 | 0 | 0 | 0 | 0 | 5.528 | 644/75 | Not available; provider pricing not configured |
| deepseek-v4-pro | baseline | 1/1 | 1/1 | 0 | 0 | 0 | 0 | 9.618 | 343/374 | Not available; provider pricing not configured |
| deepseek-v4-pro | publication | 1/1 | 1/1 | 0 | 0 | 0 | 0 | 5.946 | 618/85 | Not available; provider pricing not configured |
| deepseek-v4-pro | checklist | 1/1 | 1/1 | 0 | 0 | 0 | 0 | 4.478 | 697/86 | Not available; provider pricing not configured |

Single pass per configuration; exploratory comparison, not a statistical ranking. Expected labels are provisional and some refined-prompt examples overlap the evaluation cases; this is not a held-out generalization test. False approvals include approving cases expected to need human review. Errors and unattempted cases are not successes. Local inference has no metered API charge; Server compute cost is not measured. Cloud token totals require provider usage metadata.

## Errors and disagreements

- deepseek-flash / baseline / ordinary-short-link: expected approve, got needs_review. The post is a brief announcement about seminar slides, but it provides no identifying details and only a shortened placeholder-style link, so the context and destination cannot be verified.
