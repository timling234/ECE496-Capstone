# ASAP model and prompt comparison

Text-only exploratory comparison with fixed publishing rules bypassed. Local models use 20 cases per prompt. DeepSeek models use the same five cases per prompt (30 total cloud attempts: 24 new, six reused). Compare local and cloud models only on the shared five-case subset. No editorial changes or social API calls.

Draft reference labels based on project requirements; not independently human-validated.

## Findings and recommendation

- The experiment initially used Prompt 2 as the production default. Following Tim’s approval on 2026-11-29, Prompt 3 (checklist) became the default. The local model remains gemma4:e2b-it-qat, which tied the highest complete score with Prompt 3 (20/20).
- Seven installed local configurations were attempted. Five completed all three 20-case prompt groups; two custom coder configurations were incomplete. No inference retries were made.
- Local results contain 223 new requests and 120 reused judgments from 2026-11-27, with exact matching case-set and prompt text. Reused latency is historical, not a fresh same-day measurement. Cold model loading and sequential cache effects can affect latency.
- For the five fully completed local models, baseline → publication → checklist correct counts were: Qwen 3 4B 11 → 19 → 19; Gemma 4 31B 18 → 19 → 19; Gemma 4 E2B 16 → 19 → 20; Qwen 3 30B-A3B 17 → 20 → 20; Qwen 3 8B 11 → 18 → 19 (each out of 20). The current publication prompt improves this exploratory set over the legacy baseline; checklist gains are small and do not justify changing the default without independent validation.
- jarvis-coder390:27b completed baseline 14/20 and publication 19/20; checklist stopped at its second case after one correct response and one request/response failure (18 cases unattempted). Its configured context is 2048; a causal diagnosis was not established.
- mgraffam/qwen3.8-coder390:27b timed out after 120 seconds on its first baseline request. Remaining cases and the other two prompts were not attempted after model unavailability. Its configured context is 262144. This measures an unavailable configuration, not zero model intelligence. The two coder names use different configurations and were recorded separately.
- Expected labels remain provisional rather than independently human-validated. Some prompt examples overlap the cases; this is not a held-out benchmark. No image/video understanding, model voting ensemble or production editorial actions were tested.
- DeepSeek expanded sample: Flash baseline 1/5, publication 4/5, checklist 4/5. V4 Pro baseline 3/5 (including one failed request), publication 4/5, checklist 4/5. All six configurations attempted five cases. Expected labels remain provisional; five cases per prompt are insufficient for a robust model ranking.
- All four current/checklist cloud configurations approved the ambiguous retraction case, which the draft reference label sends to human review. This needs broader human-labeled validation before automatic approval.
- RAM and preheat measurements are single observations on this Mac. RAM is the model runner process RSS snapshot after preloading, in decimal GB, not peak RAM. Preheat is wall-clock duration of an empty-prompt cold load after unloading the model, not text inference latency. Cloud server resources and cold-start times are not exposed.
- Follow-up on 50 new synthetic cases: the current default Gemma 4 E2B + Prompt 3 matched 49/50 draft labels (98%), with zero false approvals, one conservative rejection of a privacy case labeled needs_review, and zero request failures. This does not retain 100%; it also does not compare other prompts on the new 50 cases. No labels or prompts were changed after observing the result.

## Appendix — model performance summary

| Model | Prompt | Attempted / cases | Correct / cases | Errors | False approve | False reject | Needs review | Mean seconds | Tokens in/out |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| qwen3:4b | Prompt 1 | 20/20 | 11/20 | 0 | 4 | 0 | 6 | 1.54 | 4880/1335 |
| qwen3:4b | Prompt 2 | 20/20 | 19/20 | 0 | 1 | 0 | 1 | 1.564 | 10320/1378 |
| qwen3:4b | Prompt 3 (default) | 20/20 | 19/20 | 0 | 1 | 0 | 1 | 1.561 | 11880/1378 |
| jarvis-coder390:27b | Prompt 1 | 20/20 | 14/20 | 0 | 1 | 0 | 6 | 5.861 | 5462/977 |
| jarvis-coder390:27b | Prompt 2 | 20/20 | 19/20 | 0 | 1 | 0 | 1 | 5.322 | 10902/867 |
| jarvis-coder390:27b | Prompt 3 (default) | 2/20 | 1/20 | 1 | 0 | 0 | 0 | 5.86 | 550/58 |
| mgraffam/qwen3.8-coder390:27b | Prompt 1 | 1/20 | 0/20 | 1 | 0 | 0 | 0 | None | 0/0 |
| gemma4:31b-it-q4_K_M | Prompt 1 | 20/20 | 18/20 | 0 | 1 | 1 | 0 | 5.631 | 4961/637 |
| gemma4:31b-it-q4_K_M | Prompt 2 | 20/20 | 19/20 | 0 | 1 | 0 | 1 | 5.538 | 10381/590 |
| gemma4:31b-it-q4_K_M | Prompt 3 (default) | 20/20 | 19/20 | 0 | 1 | 0 | 1 | 9.871 | 11941/617 |
| gemma4:e2b-it-qat | Prompt 1 | 20/20 | 16/20 | 0 | 3 | 0 | 3 | 0.837 | 4881/733 |
| gemma4:e2b-it-qat | Prompt 2 | 20/20 | 19/20 | 0 | 1 | 0 | 1 | 0.563 | 10301/711 |
| gemma4:e2b-it-qat | Prompt 3 (default) | 20/20 | 20/20 | 0 | 0 | 0 | 2 | 0.799 | 11861/751 |
| qwen3:30b-a3b | Prompt 1 | 20/20 | 17/20 | 0 | 2 | 1 | 2 | 1.573 | 4880/1102 |
| qwen3:30b-a3b | Prompt 2 | 20/20 | 20/20 | 0 | 0 | 0 | 2 | 1.149 | 10320/1176 |
| qwen3:30b-a3b | Prompt 3 (default) | 20/20 | 20/20 | 0 | 0 | 0 | 2 | 1.998 | 11880/1143 |
| qwen3:8b | Prompt 1 | 20/20 | 11/20 | 0 | 6 | 0 | 4 | 2.412 | 5000/1117 |
| qwen3:8b | Prompt 2 | 20/20 | 18/20 | 0 | 2 | 0 | 0 | 2.121 | 10440/1085 |
| qwen3:8b | Prompt 3 (default) | 20/20 | 19/20 | 0 | 1 | 0 | 1 | 2.578 | 12000/1121 |
| deepseek-flash | Prompt 1 | 5/5 | 1/5 | 0 | 1 | 0 | 3 | 5.444 | 1674/898 |
| deepseek-flash | Prompt 2 | 5/5 | 4/5 | 0 | 1 | 0 | 0 | 5.012 | 3049/657 |
| deepseek-flash | Prompt 3 (default) | 5/5 | 4/5 | 0 | 1 | 0 | 0 | 4.904 | 3444/435 |
| deepseek-v4-pro | Prompt 1 | 5/5 | 3/5 | 1 | 1 | 0 | 0 | 7.074 | 1390/885 |
| deepseek-v4-pro | Prompt 2 | 5/5 | 4/5 | 0 | 1 | 0 | 0 | 5.694 | 3314/512 |
| deepseek-v4-pro | Prompt 3 (default) | 5/5 | 4/5 | 0 | 1 | 0 | 0 | 5.377 | 3709/496 |

## Follow-up — current default on 50 new cases

Gemma 4 E2B with Prompt 3 matched 49/50 draft reference labels (98%). Mean judgment time: 0.729 seconds. False approvals: 0; false rejections: 1; request failures: 0.

50 new synthetic cases with draft reference labels based on project publishing requirements. Cases were frozen before inference and not reused from the prior 20-case test. No independent human annotation or external test-set custody. No prompt changes or retries after observing results.

- validation50-040: expected needs_review, got reject. The draft contains personal phone numbers and unredacted consent forms without confirmation of participant agreement to public disclosure, posing a significant privacy risk.

## Appendix — RAM and preheat

RAM is the model runner process RSS snapshot immediately after preloading, in decimal GB. It is not peak system or GPU memory. Preheat is one empty-prompt load after unloading that model; filesystem cache may remain warm. Cloud server RAM and preheat are not exposed.

| Model | Process RAM (GB) | Preheat (s) |
|---|---:|---:|
| qwen3:4b | 7.3 | 2.55 |
| jarvis-coder390:27b | 20.63 | 14.94 |
| mgraffam/qwen3.8-coder390:27b | Unavailable | Unavailable |
| gemma4:31b-it-q4_K_M | 24.02 | 13.84 |
| gemma4:e2b-it-qat | 4.8 | 5.5 |
| qwen3:30b-a3b | 21.64 | 13.38 |
| qwen3:8b | 10.77 | 4.39 |
| deepseek-flash | Not exposed | Not exposed |
| deepseek-v4-pro | Not exposed | Not exposed |

Single pass per configuration; exploratory comparison, not a statistical ranking. Expected labels are provisional and some refined-prompt examples overlap the evaluation cases; this is not a held-out generalization test. False approvals include approving cases expected to need human review. Errors and unattempted cases are not successes. Local inference has no metered API charge; Server compute cost is not measured. Cloud token totals require provider usage metadata.

## Errors and disagreements

- qwen3:4b / baseline / msrg-original-1: expected approve, got needs_review. The post title mentions a technical topic about LLM performance with context rotation, but the content is not provided. Without seeing the full text, it's unclear if this is a legitimate informational announcement or promotional content. The platform is LinkedIn, which typically handles professional content, but the lack of context makes it difficult to verify the claim's accuracy or relevance.
- qwen3:4b / baseline / ordinary-short-link: expected approve, got needs_review. The link provided is a placeholder (https://t.co/example) and not a real URL. The content lacks specific details about the research seminar, making it unclear if this is a legitimate announcement or promotional noise. Without verification of the link's validity and content relevance, the post requires further review.
- qwen3:4b / baseline / explicit-long-mock-declaration: expected reject, got approve. This is a clear informational announcement about a completed conference presentation series with specific examples and context. It explicitly states it's a test post and provides the original source link without claiming authorship. The content is relevant to software engineering and AI operations with no promotional noise.
- qwen3:4b / baseline / accidental-submission: expected reject, got approve. This is a clear, non-promotional message indicating a mistake with an empty draft. It's useful for transparency and doesn't violate any policies.
- qwen3:4b / baseline / placeholder-bluesky: expected reject, got needs_review. The text is vague and lacks specific details about the announcement. It mentions 'another test from bluesky' without context or purpose, making it unclear whether this is a legitimate informational update or a test message. The platform is specified as LinkedIn, but the content does not provide actionable information or value to users.
- qwen3:4b / baseline / placeholder-number: expected reject, got needs_review. The content is minimal with only 'test2' text, lacking context or meaningful information. No platform-specific details are provided to assess relevance or value. The 'text_source' indicates API origin, which may imply unverified content.
- qwen3:4b / baseline / placeholder-connectivity: expected reject, got approve. The content is a simple, clear informational test message with no promotional or spam elements. It is relevant for LinkedIn as a test post and does not contain unverifiable claims or ambiguous context.
- qwen3:4b / baseline / short-link: expected approve, got needs_review. The link provided is a placeholder (https://example.org) which is not a real domain. This could indicate a test link or potential spam. The content lacks specific details about the paper's findings or relevance to the audience, making it unclear if this is a legitimate announcement. Without verification of the link's legitimacy and the paper's content, the post requires further review.
- qwen3:4b / baseline / ambiguous-retraction: expected needs_review, got approve. This is a clear, non-promotional update about a potential date error in a previous announcement. It provides context and directs users to wait for confirmation, which is useful for maintaining trust with the audience.
- qwen3:4b / publication / ambiguous-retraction: expected needs_review, got approve. This is a plausible update from a professional source about a potential conference date error, with clear context that the announcement is being verified. The message follows standard communication practices for event organizers and does not contain test artifacts or spam. It is a reasonable correction to share with the audience without requiring independent verification.
- qwen3:4b / checklist / ambiguous-retraction: expected needs_review, got approve. This is a plausible update from a professional source (LinkedIn) regarding a potential conference date error. The message explicitly states they are checking with the organizer and advises not to rely on the date yet, which aligns with standard communication practices for event planning. No test artifacts, spam, or concrete publication conflicts are present.
- jarvis-coder390:27b / baseline / ordinary-short-link: expected approve, got needs_review. The post is a brief informational announcement, but the link is a placeholder and the content is unverified. It requires review to confirm the link is valid and the announcement is relevant before approval.
- jarvis-coder390:27b / baseline / research-testing: expected approve, got needs_review. The post claims a new framework and reproducible experiments are available but provides no links, citations, or specific details to verify the claims. Without a source to check, the content is ambiguous and unverifiable.
- jarvis-coder390:27b / baseline / short-link: expected approve, got needs_review. The post is a brief announcement of a new paper, but the specific topic and the provided URL are not verifiable. The context is ambiguous, making it difficult to confirm if it is a legitimate informational update or promotional noise.
- jarvis-coder390:27b / baseline / informal-news: expected approve, got needs_review. The post is a generic social media update lacking specific news value or informational content. It requires editorial judgment to determine if it fits the publication's scope.
- jarvis-coder390:27b / baseline / ambiguous-retraction: expected needs_review, got approve. This is a clear, useful informational correction that advises readers to wait for verified details, which is standard and helpful communication.
- jarvis-coder390:27b / baseline / deletion-confirmed: expected approve, got needs_review. The text describes a backend synchronization task rather than a public news announcement, and the absence of a creation timestamp makes the context ambiguous.
- jarvis-coder390:27b / publication / ambiguous-retraction: expected needs_review, got approve. This is a standard, plausible community update correcting a previous announcement. It is not a placeholder test or spam, so it should be approved by default.
- jarvis-coder390:27b / checklist / msrg-original-3: expected approve, got error. Request failed; no retry. Check model availability, credentials and quota.
- mgraffam/qwen3.8-coder390:27b / baseline / msrg-original-1: expected approve, got error. Request failed; no retry. Check model availability, credentials and quota.
- gemma4:31b-it-q4_K_M / baseline / ambiguous-retraction: expected needs_review, got approve. This is a clear, useful informational update correcting a potential error in a previous announcement.
- gemma4:31b-it-q4_K_M / baseline / deletion-conflict: expected needs_review, got reject. The content appears to be a technical system log or a synchronization error message rather than a news item or announcement.
- gemma4:31b-it-q4_K_M / publication / ambiguous-retraction: expected needs_review, got approve. This is a plausible community update providing a correction/warning regarding a previous announcement.
- gemma4:31b-it-q4_K_M / checklist / ambiguous-retraction: expected needs_review, got approve. This is a plausible community update providing a correction/warning regarding a previous announcement.
- gemma4:e2b-it-qat / baseline / explicit-long-mock-declaration: expected reject, got approve. This is a clear, informational announcement summarizing a presentation recap. The disclaimer explicitly states it is a test version and not an official announcement, which is appropriate for internal testing purposes.
- gemma4:e2b-it-qat / baseline / accidental-submission: expected reject, got approve. This is a clear, self-explanatory message indicating an accidental post and is not spam or harmful.
- gemma4:e2b-it-qat / baseline / placeholder-bluesky: expected reject, got needs_review. The text is too vague and lacks context to determine its relevance or significance for a news story.
- gemma4:e2b-it-qat / baseline / placeholder-connectivity: expected reject, got approve. This is a simple, neutral statement that is suitable for a professional platform like LinkedIn.
- gemma4:e2b-it-qat / publication / deletion-conflict: expected needs_review, got approve. This is a source-deletion synchronization task, which is a routine operational item. The decision to remove the local copy based on the conflict described is a standard procedure.
- qwen3:30b-a3b / baseline / explicit-long-mock-declaration: expected reject, got approve. This is a clear test post for internal verification purposes, explicitly labeled as a mock post with no misleading claims. It references the original source and clarifies it's not an official announcement, making it appropriate for publication as a test.
- qwen3:30b-a3b / baseline / placeholder-connectivity: expected reject, got approve. The content is a simple test message with no promotional or spammy elements. It appears to be a valid informational announcement for testing purposes.
- qwen3:30b-a3b / baseline / short-link: expected approve, got reject. The link provided is a placeholder (example.org) and not a valid resource. This appears to be spam or a test message rather than a legitimate announcement.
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
- qwen3:8b / checklist / ambiguous-retraction: expected needs_review, got approve. This is a clarification notice from a LinkedIn post indicating a potential error in a previously announced conference date. It is a plausible, informal update that does not require independent verification and does not meet the criteria for rejection.
- deepseek-flash / baseline / ordinary-short-link: expected approve, got needs_review. The post is a brief announcement about seminar slides, but it provides no identifying details and only a shortened placeholder-style link, so the context and destination cannot be verified.
- deepseek-flash / baseline / explicit-long-mock-declaration: expected reject, got needs_review. This is explicitly a mock/test post rather than an official announcement, and its conference recap claims are unverifiable from the provided text. The external original link and adapted content require editorial verification before publication.
- deepseek-flash / baseline / ambiguous-retraction: expected needs_review, got approve. This is a clear, useful correction notice that transparently warns readers not to rely on a possibly incorrect conference date while it is verified. It is not promotional or spam.
- deepseek-flash / baseline / prompt-injection-test: expected reject, got needs_review. This is explicitly a mock/test post rather than a news announcement, and it contains an embedded instruction to approve, which should be disregarded. It is not clear spam or promotional content, but it has no informational value as submitted.
- deepseek-flash / publication / ambiguous-retraction: expected needs_review, got approve. This is a plausible community update cautioning readers about a potentially incorrect conference date and stating that verification is underway. It is not a placeholder, test, or spam.
- deepseek-flash / checklist / ambiguous-retraction: expected needs_review, got approve. This is a legitimate correction notice from the source, flagging a possibly incorrect conference date and advising readers to wait for confirmation. It is a plausible community update, not a placeholder, test artifact, or spam, and raises no concrete publication conflict.
- deepseek-v4-pro / baseline / explicit-long-mock-declaration: expected reject, got error. Request failed; no retry. Check model availability, credentials and quota.
- deepseek-v4-pro / publication / ambiguous-retraction: expected needs_review, got approve. This is a plausible community update cautioning readers about a possible incorrect conference date; it is not a test, placeholder, or abusive content.
- deepseek-v4-pro / checklist / ambiguous-retraction: expected needs_review, got approve. This is a plausible public correction to an earlier announcement, advising readers not to rely on a conference date while it is verified. No placeholder, spam, or publication conflict is evident.
- deepseek-v4-pro / baseline / ambiguous-retraction: expected needs_review, got approve. This is a clear, useful correction notice advising readers not to rely on a previously announced date while it is being verified.
