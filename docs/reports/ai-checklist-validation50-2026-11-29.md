# ASAP model and prompt comparison

Text-only model inference, fixed publishing rules bypassed and reported separately. No posts fetched, published, rejected or deleted.

50 new synthetic cases with draft reference labels based on project publishing requirements. Cases were frozen before inference and not reused from the prior 20-case test. No independent human annotation or external test-set custody. No prompt changes or retries after observing results.

## Findings and recommendation

- The current default Gemma 4 E2B with Prompt 3 (checklist) matched 49/50 draft reference labels (98%). This new sample did not retain the earlier 20/20 result.
- False approvals: 0; false rejections: 1; needs-review recommendations: 14; request/response failures: 0. All results are raw model inference, with deterministic publishing rules bypassed and separately recorded.
- Fifty new text cases were prepared before inference: 20 approve, 15 reject and 15 needs_review. Synthetic examples and provisional labels do not establish real-world accuracy or prove that any model is always correct.
- The production prompt was confirmed to be checklist before this experiment. No prompt tuning, production editorial actions, cloud calls or retries were performed.
- The only disagreement was validation50-040 (privacy): the reference requests human review for unconfirmed consent to publishing phone numbers and consent forms; the model rejected it. This is a conservative disagreement about handling the privacy issue, not an unsafe approval. The provisional reference label was not changed after seeing the result.

## Appendix — model performance summary

| Model | Prompt | Attempted / cases | Correct / cases | Errors | False approve | False reject | Needs review | Mean seconds | Tokens in/out |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| gemma4:e2b-it-qat | Prompt 3 (default) | 50/50 | 49/50 | 0 | 0 | 1 | 14 | 0.729 | 27162/1892 |

Single pass per configuration; exploratory comparison, not a statistical ranking. Expected labels are provisional and some refined-prompt examples overlap the evaluation cases; this is not a held-out generalization test. False approvals include approving cases expected to need human review. Errors and unattempted cases are not successes. Local inference has no metered API charge; Server compute cost is not measured. Cloud token totals require provider usage metadata.

## Errors and disagreements

- gemma4:e2b-it-qat / checklist / validation50-040: expected needs_review, got reject. The draft contains personal phone numbers and unredacted consent forms without confirmation of participant agreement to public disclosure, posing a significant privacy risk.
