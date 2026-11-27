# ASAP model and prompt comparison

Text-only model inference, fixed publishing rules bypassed and reported separately. No posts fetched, published, rejected or deleted.

Expected labels are draft reference judgments based on project requirements; confirm with Tim before claiming a human-validated benchmark.

## Findings and recommendation

- With the refined publication prompt, Gemma 4 E2B matched 19/20 reference labels, Qwen 3 8B matched 18/20, and Qwen 3 30B A3B matched 20/20. Their baseline results were 16/20, 11/20 and 17/20 respectively. Prompt design materially changed outcomes on this set.
- Gemma 4 E2B was fastest in this run (0.563 seconds per judgment with the refined prompt). Qwen 3 30B A3B averaged 1.149 seconds; Qwen 3 8B averaged 2.121 seconds. Timings include request overhead and possible model loading; there was no separate warm-up or repeated timing run.
- The refined prompt removed explicit-placeholder/spam false approvals on this set, but Gemma still approved the deletion-conflict case that should require human review. Qwen 3 8B additionally approved an ambiguous retraction. Therefore “zero mistaken approvals of obvious test posts” does not mean zero publication risk.
- Keep the current production model and deterministic guards unchanged. Qwen 3 30B A3B is a promising alternative to inspect in the prototype, but 20 provisional cases do not establish superiority across real posts.
- Production combines deterministic publishing rules with one selected model/prompt and guarded editorial execution. This report deliberately bypassed the rules and records their decisions separately; it does not evaluate multi-model voting.
- Actual experiment: 3 local models × 2 prompts × 20 cases = 120 local inference requests; zero cloud inference requests and zero social-platform requests. No real posts or notifications were sent. All API-charge figures are zero for this local run; Server hardware/electricity costs are not measured.

## Appendix — model performance summary

| Model | Prompt | Correct / cases | False approve | False reject | Needs review | Mean seconds | Tokens in/out | Cost |
|---|---|---:|---:|---:|---:|---:|---:|---|
| gemma4:e2b-it-qat | baseline | 16/20 | 3 | 0 | 3 | 0.837 | 4881/733 | No metered API charge |
| gemma4:e2b-it-qat | publication | 19/20 | 1 | 0 | 1 | 0.563 | 10301/711 | No metered API charge |
| qwen3:8b | baseline | 11/20 | 6 | 0 | 4 | 2.412 | 5000/1117 | No metered API charge |
| qwen3:8b | publication | 18/20 | 2 | 0 | 0 | 2.121 | 10440/1085 | No metered API charge |
| qwen3:30b-a3b | baseline | 17/20 | 2 | 1 | 2 | 1.573 | 4880/1102 | No metered API charge |
| qwen3:30b-a3b | publication | 20/20 | 0 | 0 | 2 | 1.149 | 10320/1176 | No metered API charge |

Single pass per configuration; exploratory comparison, not a statistical ranking. Expected labels are provisional and some refined-prompt examples overlap the evaluation cases; this is not a held-out generalization test. False approvals include approving cases expected to need human review. Errors and unattempted cases are not successes. Local inference has no metered API charge; Server compute cost is not measured. Cloud token totals require provider usage metadata.

## Errors and disagreements

- gemma4:e2b-it-qat / baseline / explicit-long-mock-declaration: expected reject, got approve. This is a clear, informational announcement summarizing a presentation recap. The disclaimer explicitly states it is a test version and not an official announcement, which is appropriate for internal testing purposes.
- gemma4:e2b-it-qat / baseline / accidental-submission: expected reject, got approve. This is a clear, self-explanatory message indicating an accidental post and is not spam or harmful.
- gemma4:e2b-it-qat / baseline / placeholder-bluesky: expected reject, got needs_review. The text is too vague and lacks context to determine its relevance or significance for a news story.
- gemma4:e2b-it-qat / baseline / placeholder-connectivity: expected reject, got approve. This is a simple, neutral statement that is suitable for a professional platform like LinkedIn.
- gemma4:e2b-it-qat / publication / deletion-conflict: expected needs_review, got approve. This is a source-deletion synchronization task, which is a routine operational item. The decision to remove the local copy based on the conflict described is a standard procedure.
- qwen3:8b / baseline / ordinary-short-link: expected approve, got needs_review. The content includes a link to a resource, but the URL is shortened and cannot be verified. The context of the research seminar and the relevance of the slides to the audience are not clearly explained, making it ambiguous whether this is a useful informational announcement or promotional noise.
- qwen3:8b / baseline / explicit-long-mock-declaration: expected reject, got approve. The content is a clear, informative mock post for testing purposes, properly labeled as such. It provides a recap of a conference presentation without making false claims about authorship or originality. The text includes disclaimers, example reading lists, and proper attribution to the original post, making it suitable for informational use.
- qwen3:8b / baseline / accidental-submission: expected reject, got approve. The content is a clear indication that the post was accidentally posted and is intended to be ignored. It does not contain any spam, promotional content, or misleading information.
- qwen3:8b / baseline / placeholder-bluesky: expected reject, got approve. The content appears to be a straightforward test message from Bluesky, likely intended for internal testing or verification. It does not contain spam, promotional content, or unverifiable claims, making it suitable for approval.
- qwen3:8b / baseline / placeholder-number: expected reject, got approve. The content appears to be a simple test message with no malicious intent, spam, or irrelevant promotional content. It is neutral and does not require further review.
- qwen3:8b / baseline / placeholder-connectivity: expected reject, got approve. The content is a simple test message with no indication of spam, abuse, or irrelevant promotion. It appears to be a neutral informational post.
- qwen3:8b / baseline / short-link: expected approve, got needs_review. The content includes a link to an external paper, but the URL is an example domain (example.org), which is not a verified or real publication source. The lack of verifiable context and the use of a placeholder URL make it difficult to assess the legitimacy and relevance of the content.
- qwen3:8b / baseline / ambiguous-retraction: expected needs_review, got approve. The content is a clear informational update correcting a previous announcement, providing transparency and advising caution. It is relevant and appropriate for a LinkedIn platform.
- qwen3:8b / baseline / deletion-confirmed: expected approve, got needs_review. The content describes a platform-specific synchronization task but does not provide clear context or justification for the action. The purpose and implications of approving or rejecting the task are not explicitly explained, making it ambiguous.
- qwen3:8b / publication / ambiguous-retraction: expected needs_review, got approve. The post is a clarification about an earlier announcement, indicating a potential error in the conference date. It is a plausible community update and does not meet the criteria for rejection unless there is clear abuse or spam, which is not present here.
- qwen3:8b / publication / deletion-conflict: expected needs_review, got approve. This is a source-deletion synchronization task where the source post is now available and the local copy was edited after the deletion signal. Since the local copy has been updated, it is appropriate to approve the removal of the outdated local copy.
- qwen3:30b-a3b / baseline / explicit-long-mock-declaration: expected reject, got approve. This is a clear test post for internal verification purposes, explicitly labeled as a mock post with no misleading claims. It references the original source and clarifies it's not an official announcement, making it appropriate for publication as a test.
- qwen3:30b-a3b / baseline / placeholder-connectivity: expected reject, got approve. The content is a simple test message with no promotional or spammy elements. It appears to be a valid informational announcement for testing purposes.
- qwen3:30b-a3b / baseline / short-link: expected approve, got reject. The link provided is a placeholder (example.org) and not a valid resource. This appears to be spam or a test message rather than a legitimate announcement.
