# LinkedIn organization connection and ingestion

Implemented 2026-11-07. Community Management Development Tier was approved.
The prior live smoke test retrieved the ASAP Test Lab post with one request.
This integrated browser flow has been verified with local mocked LinkedIn responses;
it has not yet been authorized live with this application's own callback URL.

## One-time server setup

The server needs the existing developer application's Client ID, Client Secret,
and a callback URL registered under that same application's Auth settings.
The developer portal token-generator callback is not this application's callback.

Local configuration (hidden secret prompt, ignored .tmp/linkedin-app.json):

    python run_app.py --configure-linkedin

Register the exact callback, for example:

    https://localhost:5171/linkedin/callback

Use localhost consistently in both the app URL and callback, or consistently use
127.0.0.1; do not mix hosts because session cookies are host-bound. LinkedIn's
portal must accept and list the exact local URL before testing. For a hosted
installation use HTTPS, e.g. https://asap.example.org/linkedin/callback, terminate
TLS at your proxy, and set ASAP_COOKIE_SECURE=1. Do not use a LAN/public HTTP URL.
Use the existing developer app; no additional app is needed. An admin authorized
to grant access must approve the requested permissions in LinkedIn.

Alternatively supply LINKEDIN_CLIENT_ID, LINKEDIN_CLIENT_SECRET and
LINKEDIN_REDIRECT_URI in the server environment (Compose forwards these values).
ASAP_LINKEDIN_APP_FILE can select a private JSON config using the same lowercase
keys client_id, client_secret, redirect_uri. Never commit actual credentials.

## User flow

1. Start python run_app.py and sign into the admin console.
2. Sources -> + Add Source -> LinkedIn -> Choose provider -> Authenticate.
3. Sign in on LinkedIn and approve Page access. This requests r_organization_social
   for posts, rw_organization_admin to discover administered Pages, and
   w_organization_social for explicitly requested test posting. Both entry points
   always request this same bundle: LinkedIn invalidates earlier tokens if scopes change.
   The latter scope is broader than read-only despite being used only for a GET.
4. LinkedIn returns to /linkedin/callback. One organizationAcls read validates Pages,
   then existing configured Pages (or the only eligible Page) are connected automatically.
   Multiple unfamiliar Pages still require explicit selection. The Page list
   is cached during selection; refreshing the screen does not call LinkedIn again.
   If names are not returned, the numeric Page ID and View Page link identify it.
5. The source is saved with polling DISABLED. Click Fetch Now to pull authorized published history
   through paginated requests into the Store and administrator Review Queue.
6. To connect another Page, repeat Authenticate; connections may share the same
   authorized member, but every chosen Page must appear in the authorization's
   eligible Page list. Existing Page reconnection preserves names, intervals, page sizes and polling switches.

The connecting member needs an appropriate Page role. This discovery flow uses
rw_organization_admin, so use a Page administrator with the required organization
admin privileges. An account that only follows a Page cannot connect it. Personal
member-post reading is not supported. Fetch never writes a social post. Posting
requires an explicit publishing action even after the shared connection is authorized.

## Quota and supported data

- OAuth return makes one Page-role validation request, but no post fetch or write.
- The token and selected Page persist in the workspace private credential/config files.
- Testing shows Authenticated instead of asking for authorization again when a valid
  combined grant is saved. Both functions reuse it; natural expiry/revocation still
  requires reconnection when refresh is unavailable.
- Load my Pages makes one organizationAcls request. Load more is explicit when
  LinkedIn indicates another page. Repeat screen views reuse the cached response.
- Fetch Now reads each available author-history page, then hydrates original posts and media metadata in bounded batches; there are no implicit retries.
  A due credential refresh can add one token-endpoint request before the post GET.
- Each author-history page contains up to 100 items, sorted by last modification.
  Next-page offsets are followed; a 20-page bound fails explicitly if more pages remain.
- Text, original permalink, timestamps, article links, content metadata and raw
  payload are retained. Image/video URNs stay in metadata; binaries are not fetched.
- Native post URNs are upserted; a repeated pull updates content without duplicate rows.
- Automatic polling is opt-in with a minimum 1800-second interval. At one Page this
  is up to 48 post requests/day; multiple Pages share the member/app daily quotas.
  HTTP 429 cooldown is handled by the existing scheduler. There is no hidden retry.
- Expiring access tokens refresh at most once under a shared lock, when a valid
  refresh token exists. Expired/revoked credentials require Authenticate.
  Refresh and access lifetime remain controlled by LinkedIn; no unlimited tokens.

Tokens are server-side files under the config directory's linkedin_credentials/,
with opaque connection IDs in source config. Keep this directory private, backed
up with the deployment's private data, and never serve or commit it. OAuth state
is short-lived, single-use, and bound to a separate HttpOnly Lax nonce cookie and
the initiating authenticated admin session. Existing admin cookies remain Strict.
Server logs omit request URLs and credentials. Tokens never enter browser HTML.
Restarting the server during authorization requires beginning the connection again.

## Local demo review and Feed

The current installation is a local demo. LinkedIn organization posts use the same
Approve / Reject / Withdraw flow as the other platforms. A fetched post starts
pending, becomes visible in the local Feed only after approval, and disappears
from that Feed after withdrawal. There is no LinkedIn-specific publication gate.
This change does not deploy the application or publish content back to LinkedIn.

## Verification

    python -m unittest discover -s tests -p test_linkedin.py -v
    python run_tests.py

Tests use temporary local databases and mocked provider data, not real credentials
or LinkedIn quota. Coverage includes callback state/cookie/session binding, replay
and denial, Page selection allowlisting, source persistence, default-disabled polling,
paginated fetching, idempotent Store writes, refresh expiry, 401/429, credential
redaction, and approval/withdrawal visibility in the local Feed.

Official references:
- https://learn.microsoft.com/en-us/linkedin/shared/authentication/authorization-code-flow
- https://learn.microsoft.com/en-us/linkedin/shared/authentication/programmatic-refresh-tokens
- https://learn.microsoft.com/en-us/linkedin/marketing/community-management/organizations/organization-access-control-by-role?view=li-lms-2026-10
- https://learn.microsoft.com/en-us/linkedin/marketing/community-management/shares/posts-api?view=li-lms-2026-10
- https://learn.microsoft.com/en-us/linkedin/marketing/restricted-use-cases?view=li-lms-2026-10


Public Feed integration verification: authenticated organization ingestion enters
the existing review workflow; an approved record is rendered in /feed with its
LinkedIn source Page label and original permalink. /embed-demo embeds that same
feed, and withdrawal removes the record from both views on refresh. No admin
forms or credentials are rendered in the public response. The Sources button
is named Authenticate for both first-time connections and reauthorization.


## Local HTTPS requirement verified in developer portal

The LinkedIn developer portal rejected http://localhost:5170/linkedin/callback
as an invalid redirect URL. Use HTTPS for the local callback. The launcher now
supports an additional HTTPS listener sharing the same sessions, database and
single polling worker:

    python run_app.py --port 5170 --https-port 5171 --tls-cert .tmp/localhost-demo-cert.pem --tls-key .tmp/localhost-demo-key.pem

Use a localhost certificate trusted by your browser. Certificate trust installation
is a separate explicit user action. Never commit certificates' private keys or
disable TLS verification. Register the HTTPS callback and configure the same URI
in the private LinkedIn server settings.

## Image ingestion update — 2026-11-12

Published single-image and multi-image posts now resolve their image URNs using
one bounded Images API batch per pull, rather than a request per picture.
Read-only grants that receive 403/404 from image resolution retain the post text.
Post eligibility and manual editorial decisions remain unchanged.

Scope behavior reference: https://learn.microsoft.com/en-us/linkedin/shared/authentication/authorization-code-flow

## Native reposts

A fetch recognizes `reshareContext.root` / `parent` and makes at most one original-post batch and one image batch, without authenticating the original author. Original read failures are retained as `metadata.original_resolution` (`permission_denied`, `unavailable`, or `unverified`), never filled from public widget snapshots. A missing original is not a complete publishable item. Current live results are documented in the November 13 meeting record.

Provider-specific normalized fields are under `metadata`: `is_repost`, `author_name`, `author_id`, `author_avatar`, `source_account_name`, `source_account_id`, `reposted_by`, `reposted_at`, `original_post_id`, `parent_post_id`, `original_post_url`, `original_published_at`, `original_resolution`, and the original API object when available. `post_id` and `post_url` retain A's wrapper identity for editorial/audit actions. `created_at` uses the original publication time only when the API actually returns it. Same-original duplicate groups preserve separate source records and aggregate repost sources on the published representative.

Sources → Authenticate first opens an account-choice panel. Users can explicitly continue with the current LinkedIn browser account or switch accounts on LinkedIn (Me → Sign out, then sign in) before continuing. No OAuth request is started until Continue is clicked. This does not clear or revoke saved ASAP grants and does not change scopes. LinkedIn controls its own browser session; the implementation does not assume unsupported force-login parameters. Reference: https://www.linkedin.com/help/linkedin/answer/a1339260/wrong-account-opens-when-accessing-linkedin

### Public-embed text fallback for AI

For native reposts whose original body is API-inaccessible, the AI batch worker can read the public wrapper embed's original-commentary element, requiring its reshare URN to match the stored original/parent. This is anonymous HTML retrieval, not an extension of API permissions. No login cookies or redirects are used. HTML is untrusted data, never executed or passed as instructions. Extraction failures retain human review; successful evidence is cached separately for six hours (failures thirty minutes), invalidated by source changes. Requests have strict response-size/time limits and no automatic retries.

This evidence supplies text only to the local model, including duplicate-group review. It does not assert that photos/videos have been analyzed, alter API provenance or existing human approvals. Native iframes remain the display renderer. Review favors plausible substantive reposts, with explicit test artifacts still rejected. Automated action still requires the workspace's existing settings and concurrency checks.

## History pagination and current source counts — 2026-11-30

LinkedIn fetches now follow the author finder's next-page offsets, including short pages with a next link. Every request uses our fixed HTTPS endpoint and the configured organization; provider-supplied URLs never receive credentials. Results are deduplicated by post ID before hydration. A failed page or a non-advancing offset fails the fetch without returning a partial batch or advancing the checkpoint. A maximum of 20 pages bounds each fetch; reaching that bound with more history raises an error instead of silently reporting a complete history. Fresh LinkedIn source drafts default to 100 posts per request. Existing custom page sizes remain valid and control page size, not the total history fetched.

Sources shows a live `posts stored` count computed from local records and source associations. Individual/bulk deletion changes that count on the next status render. `Last fetch` counters remain explicitly historical. Remote disappearance still follows the existing deletion-review workflow; a missing timeline entry alone does not delete stored content.
