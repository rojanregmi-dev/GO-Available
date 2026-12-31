# GO A Progress

## 2026-10-05 - Account Service Production Finish Plan

### Project Direction

GO A is the production-level rebuild of GO AVI.

GO AVI remains the reference project. GO A is where we rebuild the backend with cleaner service boundaries, stronger security, real CI, production runtime, and measurable checks.

The current focus is not the whole GO Available app. The current focus is finishing the Account Service backend so mobile and web clients can safely use it.

### Production Rules

- Keep `main` clean.
- Use one focused feature branch per production slice.
- Use Django and Django REST Framework for backend services.
- Use Supabase Auth for real user authentication.
- Do not commit secrets, local `.env` files, virtual environments, databases, or caches.
- Do not claim scale such as 500K users until load tests produce real numbers.
- Every production slice should have:
  - clear behavior
  - tests when behavior changes
  - Black formatting
  - Django checks
  - migration checks
  - CI verification
  - a focused commit and PR

### Current Live State

Current working branch:

```text
backend/account-supabase-auth-hardening
```

Current `main` includes the production runtime merge:

```text
53b171c Merge pull request #22 from rojanregmi-dev/backend/account-production-runtime
```

The Account Service now has production runtime support merged into `main`.

### What Account Service Can Do Now

The Account Service can currently:

- start as a Django service under `services/account`
- connect through `DATABASE_URL`
- expose health and readiness endpoints
- create an account for an authenticated identity
- return the current user's account
- update safe profile fields
- protect account APIs with the auth layer
- keep stable identity fields separate from editable public profile fields
- generate stable user numbers
- validate username behavior
- generate API docs when docs are enabled
- run Black formatting checks
- run Django checks and tests in CI
- use production security settings
- use structured logging
- rate limit account creation and profile updates
- run through Gunicorn instead of Django `runserver`
- build an Account Service Docker image

### What "Account Backend Done" Means

Account backend is considered done when this flow works safely:

```text
Mobile/Web user signs in with Supabase
-> Supabase returns a JWT
-> client sends Authorization: Bearer <jwt> to Django
-> Account Service verifies the JWT
-> Account Service identifies the stable Supabase user
-> Account Service creates/reads/updates the GO account
-> unsafe requests are rejected
-> abuse is rate limited
-> errors are visible through logs/monitoring
-> service can run in production through Gunicorn/Docker
-> CI proves the behavior before merge
```

Google and Apple login buttons are mostly mobile/Supabase client work.

Django's backend responsibility is to correctly trust the Supabase JWT that Google or Apple login produces.

### Current Gap

The Account Service has the foundation for Supabase JWT auth, but this next branch must harden the production auth boundary.

The important remaining Account backend questions are:

- Is dev auth fallback impossible to use accidentally in production?
- Do tests prove missing, bad, and valid auth behavior?
- Are Supabase auth settings documented clearly for a real project?
- Can mobile/web safely call Account APIs after Supabase login?
- Is deployment configuration clear enough for a real host?
- Do we have monitoring/error reporting or a clear decision to postpone it?
- Do we have baseline load-test numbers instead of guesses?

### Four-Day Account Backend Finish Plan

#### Day 1 - Supabase Auth Hardening

Goal:

Make real Supabase JWT auth the production path and make dev auth clearly local-only.

Work:

- inspect `services/account/api/auth.py`
- inspect account endpoint tests
- tighten `ALLOW_DEV_AUTH_HEADER` behavior
- document real Supabase JWT environment variables
- ensure CI uses production-style auth defaults

Expected result:

The service is clearly moving from "temporary development badge" to "real Supabase badge scanner."

#### Day 2 - Auth Test Coverage

Goal:

Prove the Account Service accepts only the right identity path.

Work:

- test missing token is rejected
- test invalid token is rejected
- test valid JWT is accepted
- test dev header works only when explicitly enabled
- test dev header is rejected when disabled
- run full Account Service test suite

Expected result:

We can explain and prove the auth boundary before connecting the mobile app.

#### Day 3 - Deployment Environment and Monitoring

Goal:

Make the Account Service ready for a real hosted environment.

Work:

- finalize required environment variables
- verify Gunicorn runtime docs
- verify Docker runtime docs
- decide whether Sentry is added now or tracked as a next production task
- update README/runtime docs if needed

Expected result:

A host can run the Account Service without guessing which variables or commands are required.

#### Day 4 - Load Test Baseline and Final Account Review

Goal:

Get honest baseline numbers for Account endpoints and close the Account backend foundation.

Work:

- add or run load-test commands against Account endpoints
- record request rate, latency, and error rate
- update docs with actual numbers
- update this progress file
- prepare final Account backend cleanup PR

Expected result:

We can say what Account Service actually handled, not what we hope it can handle.

### Next Immediate Step

Work on the current branch:

```text
backend/account-supabase-auth-hardening
```

First code target:

```text
services/account/api/auth.py
services/account/api/tests/test_auth.py
services/account/.env.example
services/account/config/settings.py
```

First behavior target:

```text
Dev auth header must be local-only.
Production auth must depend on Supabase Bearer JWT.
Tests must prove both paths.
```

### Checks To Run For The Next Account Auth PR

From the repository root:

```zsh
./.venv/bin/python -m black --check services/account
cd services/account
../../.venv/bin/python manage.py check
../../.venv/bin/python manage.py makemigrations --check --dry-run
../../.venv/bin/python manage.py spectacular --file /tmp/account-schema.yml --validate
../../.venv/bin/python manage.py test
cd ../..
git diff --check
```

If auth behavior changes, the most important test file is:

```text
services/account/api/tests/test_auth.py
```

### Current Understanding To Review

Before moving beyond Account auth, the developer should be able to explain:

- why Django should not implement Google/Apple OAuth directly here
- why Supabase returns the JWT
- why the mobile app sends `Authorization: Bearer <jwt>`
- why Django verifies that token before touching account data
- why `user_id` and `supabase_user_id` are stable backend identity fields
- why username/display name are editable public profile fields
- why dev auth fallback must not be available in production

### Commit Status

Production runtime has already been merged into `main`.

Current auth-hardening branch is not committed yet in this progress entry.

Next meaningful commit should be something like:

```text
Harden Account Service Supabase auth
```

Only commit after the auth changes and checks are complete.

## 2026-10-26 - Supabase Connection Verification

### Added Or Changed

- Consolidated the Account Service's Supabase configuration into one
  `SUPABASE_URL`; the JWT issuer and JWKS URL are derived from it.
- Added a five-second JWKS fetch timeout and a retryable `503` response when
  signing keys cannot be reached. Invalid JWTs remain `401` responses.
- Updated Account CI, API docs, runtime guidance, and production-readiness notes.
- The local, ignored Account `.env` points at the real Supabase project; no
  Supabase secret key is needed by this JWT verifier.

### Observed Checks

- Before this change, a real Supabase access token reached the local Account
  endpoint and returned `404 Account not found`: JWT verification worked, but
  this test identity has no GO account record.
- With this change, the derived JWKS endpoint returned HTTP 200 and the issuer
  matched the configured project URL.
- Account tests: 41 passed. Black, Django system check, migration drift check,
  OpenAPI schema validation, Gunicorn config check, and `git diff --check` passed.
- Simulated production `check --deploy` reported one HSTS warning. Hosted HTTPS
  and proxy settings still need verification before deciding whether to enable
  HSTS. No hosted smoke test or load test was performed.

### Understanding And Next Step

- Understanding demonstrated: the existing user could sign in to Supabase and
  obtain a real JWT; the local API accepted it. The user has not yet explained
  the full request flow back, so that understanding is not marked complete.
- Confusing point to revisit: a Supabase publishable key starts client login;
  the Account Service verifies the resulting JWT using public JWKS keys, not
  the publishable or secret API key.
- Commit: not committed. Current branch: `backend/account-supabase-jwks-resilience`.
- Exact next step: review this diff, explain the login-to-Account request flow,
  then commit and open a PR. After merge, configure a real host, rotate the
  exposed Supabase secret key and weak test password, and run hosted smoke and
  load checks before claiming production readiness.

## Frontend navigation and Discovery preview

- Added a dev preview at `/?preview=discover` on `frontend/navigation`, based on the existing sign-in branch. Reused GO AVI’s navigation markup and category and time controls. The dashboard shows sample activities in a feed or on an illustrative map.
- Matched the dashboard to sign-in with forest green, a green page background, bright white cards and controls, and small red accents. Rebuilt and verified the theme and existing interactions in Chrome at phone widths.
- Verified the production build and checked the preview in Chrome at phone widths. Search, filters, bookmarks, map selection, and tab switching worked. The root page still opened sign-in.
- Understanding to review: a navigation button sets the selected tab, and the dashboard renders the matching section. Teach-back is pending.
- Commit status: not committed.
- Next step: trace how the requested tab reaches the dashboard, then use the Discovery API contract to replace the sample feed in one increment.

## 2026-11-14 - Discovery Service foundation

### What was wrong

The Discover preview only filtered a hardcoded sample list. There was no `services/discovery`, so the page could not load nearby activities from the backend.

### What Discovery does now

- Django service at `services/discovery`, with its own database, health and readiness checks, Supabase JWT auth, and CI.
- Listings store the stable Account `user_id`. Discovery does not store profile names.
- Public feed and nearby endpoints follow the GO AVI rules: other people's open listings only, hidden when closed, full, or past the end time. Nearby adds a bounding box plus haversine distance. GO AVI's feed did not filter by distance.
- Create, update, close, and saved viewer location require a bearer token. The first write binds that sign-in to one GO account id.
- The home preview at `/?preview=discover` loads `GET /api/v1/discovery/feed` and sends the browser timezone. Category, time, and search filters are applied by the API. Map pins use the listing coordinates.
- Demo activities are the GO AVI San Marcos sample set, loaded with `python manage.py seed_demo_listings`.

### Observed checks

- Discovery tests: 21 passed.
- Black, Django check, migration check, and OpenAPI schema validation passed.
- Live feed on port 8001 returned the demo activities. In `America/Chicago` at about 9:17 PM, Today showed the two activities happening now. This Week also included the later plans.
- Browser check at `http://127.0.0.1:5173/?preview=discover`: the feed loaded from the API, Earn narrowed it to the haircut, search for "trail" returned the trail walk, This Week showed six activities, and Map View drew a pin per activity. Communities still opened as a navigation preview.

### Understanding to review

A listing belongs to a GO `user_id`, but Discovery proves the caller with the Supabase JWT. Teach-back is pending.

### Confirmed

The preview run matched the logs: Today loaded 2 activities, Earn and search each loaded 1, and This Week loaded 6. Temporary diagnostics were removed after that.

### Next step

Create a real post from the Post tab. It is stored by Discovery and shown as a bubble around that person’s profile.

## 2026-11-14 - Profile post bubbles

- Added `GET /api/v1/discovery/profiles/<user_id>/listings` so a profile can list that person’s open posts, including their own. The public feed still hides the viewer’s own posts.
- The Post tab creates a Discovery listing after sign-in. If the GO account does not exist yet, the page creates it from the signed-in email.
- The Profile tab draws those posts as circular bubbles around the avatar, in the style of an Instagram story ring and TikTok profile bubbles.
- The first preview attempt never reached Discovery. The browser had no sign-in session, and port 8000/8001 belonged to another Docker app. Preview posts now use a local identity, Discovery listens on 8011, and the browser is allowed to send the local user header.
- A preview post titled “Night study” at “Library” was created and appeared as a bubble around the profile avatar.

## 2026-11-14 - Messaging Service foundation

- Starting point: the dashboard and Discovery API already supported the feed and profile post bubbles. The Messages tab was a preview, and `services/messaging` was a placeholder.
- Added a separate Django service and PostgreSQL migration for private one-to-one conversations and text messages. Ported GO AVI’s participant, friendship, block, and text validation rules. Account resolves the sender’s identity by bearer token. Social owns the permission check.
- Opening from either side reuses the same thread. Sending accepts a client message ID for safe retries, and message history supports paging. The README records the endpoints, rules, and local runtime.
- Checks: all 6 API tests passed on PostgreSQL and SQLite. Tests exercise two users exchanging messages, outsider access, blocks, retries, pagination, and dependency outages. Account and Social responses were simulated in the tests. Django, migration, and OpenAPI checks passed.
- Understanding to review: why the sender comes from the Account lookup and why a block is checked by Social. Teach-back is pending.
- Commit status: not committed. Working branch: `frontend/navigation`, alongside existing dashboard and Discovery work.
- Exact next step: implement Social’s messaging permission endpoint and verify with two signed-in accounts. Then connect the Messages tab to the service.

## 2026-11-14 - Plans inside a conversation

- Compared GO AVI’s `create_group_plan` and chat card rendering. Ported the title, optional time, and optional place to a plan card for GO A’s one-to-one conversations. The original uses plan cards in group chats.
- `POST /api/v1/messaging/conversations/<id>/plans` stores a `PLAN_CARD` in the regular chat history. It uses the same participant, block, and retry checks as text. Existing messages remain readable as `TEXT`.
- Checks: all 9 Messaging API tests passed on PostgreSQL and SQLite with simulated Account and Social responses. Verified that an existing text row survives the migration. OpenAPI validation and the migration drift check passed.
- Understanding to review: a plan uses the same message history as a text reply, and its `kind` tells the frontend what to render. Teach-back is pending.
- Commit status: not committed. Exact next step: add Social permission checks for two signed-in users, then wire chat and plan card rendering into the Messages tab. Group chats, polls, and availability checks remain future work.

## 2026-11-14 - One-to-one Messaging in the dashboard

- Ported friend request and block behavior from GO AVI into Social with its own PostgreSQL database. The request recipient can accept or decline. Messaging asks Social for permission with a server-side key. Account resolves the caller and provides public name and username lookups.
- After sign-in, the dashboard opens at the app root. The Messages tab finds users by username, handles friend requests, and opens private conversations with text, plan cards, history, and block/unblock controls. The open chat refreshes automatically.
- Verified the three services over HTTP with separate PostgreSQL databases and locally signed test accounts. Two isolated Chrome sessions sent and accepted a friend request, exchanged text and a plan card, and confirmed that blocking stopped further sends. Hosted Supabase sign-in was outside this test.
- Understanding to review: Account authenticates the sender, Social decides who can message, and Messaging stores the thread and its contents. Commit status: not committed on `frontend/navigation`.
- Exact next step: run the same flow with two hosted Supabase accounts, then port group chats, polls, and availability checks if needed.

## 2026-11-14 - Party requests and shared group chat

- Discovery now manages party requests, host approvals, and guest capacity. Messaging uses the approved roster for chat access. The first approval unlocks one group chat per activity, and web displays a pinned welcome card with the place, time, and member count.
- Verified locally over HTTPS with Gunicorn in production mode and four separate PostgreSQL databases. One host and seven guests shared one conversation. Concurrent approvals gave one of two guests the last spot. Pending and declined visitors could not read or send, and existing direct messages still worked.
- Two browser sessions completed a join request, host approval, welcome card, text, and plan. Discovery and Messaging regression suites, API schema checks, and the frontend build passed.
- Built all four Docker images and verified that each loads its Gunicorn configuration without copying local `.env` files. All four local services reported ready after migrations.
- The API contract and staging smoke steps cover web and iOS. The E2E check used a local signed token issuer. Verification with hosted Supabase and an iPhone remains a release check.
- Local entry point: `http://127.0.0.1:5173/`. After signing in, guests request to join in Discover and the host accepts from **Messages → Parties**.
- Git checkpoint: work is saved locally on `frontend/navigation` and is not committed. The last commit is `6b70af3`; the dashboard and service changes are in the working tree.
- Exact next step: once a staging URL is available, follow the [staging checks](docs/HOSTED_PARTY_CHAT.md#staging-check) with two hosted Supabase accounts. Verify the hosted web flow first, then repeat it on an iPhone build against the same API.

## 2026-12-16 — Service boundaries and repository checks

- PRs #31 and #32 merged. The refactor starts at `33c6c7c` on `refactor/service-boundaries`.
- Social separates HTTP, serializers, relationship rules, and Account calls. Discovery separates validation and response formatting from listing operations. The web client separates Account, Social, Messaging, and shared HTTP handling.
- Added regression tests for people lookup, friendship and block rules, party chat access, and frontend client routing. Consolidated CI and added `make check`. The README maps screens to services and explains local setup.
- Verification in a clean copy without service .env files passed 89 PostgreSQL-backed Django tests (45 Account, 23 Discovery, 9 Social, 12 Messaging), 5 web client tests, Black, Django checks, migration checks, strict OpenAPI validation, and the production web build. Fresh migrations succeeded for each service. Gunicorn returned 200 on all eight health and readiness requests. Docker was offline and the hosted Actions workflow has yet to run.
- Understanding to review: trace a friend request from the page to the database. No new teach-back recorded. The current public web feed still omits viewer identity and radius.
- Commit status: not committed. Next step: review the refactor and run the container checks in CI. Hosted two-account and iPhone checks remain outstanding.

## 2026-12-16 — Host waitlists and live messaging

- On `feat/live-messaging-waitlist`, full activities stay visible. Discovery locks the listing when approving a request, records each admission and lets guests leave. The host chooses who fills each open spot. Messaging rechecks access and uses the admission ID to announce a join once.
- The direct and party inboxes show recent messages, unread counts and live updates. PostgreSQL keeps the shared history and per-user receipts. Redis alerts sockets after a commit and tracks tab presence. Reconnection and polling recover missed messages. See [message delivery](docs/SOCIAL_AND_MESSAGING.md#live-updates-and-recovery).
- Local checks passed with `GOA_TEST_REDIS_URL=redis://127.0.0.1:16400/0 make check` using an isolated Redis instance. Account 45, Discovery 25, Social 9, Messaging 18 and web 7. Formatting, migrations, schema checks, TypeScript and production web build passed.
- Four isolated test accounts, PostgreSQL, a local token issuer and two Messaging workers verified cross-worker delivery, matching order for concurrent sends, missed messages, repeated approvals, waitlist choice and revoked access. Headless Chrome checked direct and party previews, offline recovery, read state, host selection, persistent waitlist status and HTTP fallback with WebSockets blocked.
- Applied Discovery 0003 and Messaging 0004 locally after backing up both development databases. Local Discovery still uses SQLite. All four readiness probes and the web app responded with 200. A bad token through the web proxy closed with 4401. This checkout has a local Redis executable in `.venv/bin`. After a restart, use `.venv/bin/redis-server --bind 127.0.0.1 --save '' --appendonly no` and the [startup instructions](README.md#run-the-full-app).
- Understanding to review next time is how concurrent sends get ordered and why online presence alone cannot prove delivery. No new teach-back recorded.
- Commit status is **not committed**. Next step is to trace one offline send through the pending API and its delivery and read receipts. Repeat the [staging check](docs/HOSTED_PARTY_CHAT.md#staging-check) with hosted Supabase, the production gateway and an iPhone before release.

## Activity posts, waitlists and automatic chat entry

- The preceding live messaging milestone is now committed at `61cd3b0`. The changes below are **not committed** on `feat/live-messaging-waitlist`. Rojan will commit them.
- Discovery verifies post and location ownership with Account. A request UUID prevents duplicate posts on retry. Capacity edits reconcile pending requests on full activities. The host retains the conversation after the last guest leaves.
- Posting an activity opens host requests. Requesting a spot opens the guest's status. Approval opens that activity's chat while the guest is viewing the request. The host chooses replacements from the waitlist. Leaving removes chat access. Closing stops new admissions and preserves the members' history.
- Backed up the local development SQLite database and applied Discovery migration `0004`. All eight posts remained and SQLite reported a clean integrity check. The local app, public feed and all four readiness endpoints returned HTTP 200 through the Vite proxy.
- `GOA_TEST_REDIS_URL=redis://127.0.0.1:6379/0 make check` passed 45 Account, 31 Discovery, 9 Social, 18 Messaging and 8 web tests. Formatting, migration checks, schema validation, TypeScript and the production web build passed.
- `.venv/bin/python scripts/check_post_chat.py --browser` passed with a local issuer, four temporary PostgreSQL databases, Redis and three Chrome sessions. Concurrent copies of a post returned one ID. Competing approvals filled only one final spot. A replacement guest saw earlier history and shared a plan. The host closed the post.
- No new teach-back recorded. Review why a waitlisted guest cannot read history and what changes when the host accepts them.
- Next step is the [staging check](docs/HOSTED_PARTY_CHAT.md#staging-check) with real Supabase accounts behind the HTTPS gateway. Verify Google sign-in and automatic chat entry there, then repeat on an iPhone build. Local test accounts bypass the Google sign-in screen.

## Shared service protection and WebSocket refresh

- Activity work through `6d8a5c7` was merged in PR #34. These runtime changes are **not committed**.
- Added shared Redis request limits and readiness checks, local token verification, short-lived Account ID caching and pooled HTTP GETs with bounded retries and a per-worker circuit breaker. Permission checks still use live service data. See [service limits and failures](docs/HOSTED_PARTY_CHAT.md#service-limits-and-failures).
- Social and Messaging now use bounded PostgreSQL pools, console logging and response security headers. The web client renews an authenticated WebSocket in place. Messaging checks expiry and rejects a change of identity.
- `make check` passed 45 Account, 31 Discovery, 10 Social, 29 Messaging and 8 web tests, plus formatting, migrations, schemas, TypeScript and the web build. The local HTTPS/WSS workflow passed token renewal, cross-account rejection and the three-browser post, waitlist and chat flow with a local issuer.
- Built all four Docker images. Temporary containers passed health, readiness and header checks. Two Social replicas shared one Redis budget. Three requests under a two-request limit returned 401, 401, 429. Local APIs were restarted and passed readiness behind the web proxy.
- No new teach-back recorded. Review why caching an account ID does not replace a party membership check.
- Next step before release is to confirm the status of the previously reported Supabase secret and weak test password with the project owner. Replace and revoke any still-active exposed credential, reset the test password, and verify hosted sign-in and socket renewal. No hosted credentials were changed or verified here.

## Profile photo, name, and personal calendar

- Account now owns the profile picture and personal calendar. The Profile tab can edit the display name and username, upload a JPEG, PNG, or WebP picture, and keep plans, events, and meetings on a month calendar. Hosted and accepted activities from Discovery appear on the same days.
- Applied Account migration `0004` to the local `goa_account` database and restarted Account on `127.0.0.1:8010`. `make account` passed 48 tests. The web client tests and production build passed.
- An isolated local issuer, Account, Discovery, and Vite session verified name edit, photo upload, hosted activity on the calendar, adding a personal plan, and removing a personal entry. Hosted Google sign-in was later restored after the paused Supabase project was resumed and the Google client secret in Auth was corrected.

## Observability and Discovery performance

- Added correlated JSON request logs, opt-in Sentry, UDP metrics, Prometheus rules and readiness probes. Added a Messaging worker for failed Redis wakeups. Applied local Discovery and Messaging migrations 0005.
- Moved time, radius and nearest-first selection into SQL. Verified the optional GiST index and date-line lookup in a temporary PostGIS container. The [runbook](docs/OBSERVABILITY.md) records the 10,000-listing comparison. Combined p95 moved from 36 to 24 ms across two short local runs.
- Passed 120 backend and 9 frontend tests, production build, schema checks and isolated HTTPS, WSS and three-browser checks. Prometheus validated eight rules and all four local readiness probes passed. Verified backend error scrubbing in memory. No hosted Sentry event or external alert was sent.
- No new teach-back recorded. Review how a request ID links service logs. Next configure staging DSNs and an alert receiver, check a controlled error and run a longer mixed workload with chat and writes.

## Local Sentry, alerts, and mixed workload

- Added a local Sentry envelope ingest, Alertmanager, and a webhook receiver. Prometheus now forwards alerts to Alertmanager. `.venv/bin/python scripts/check_observability.py` sent a controlled `RuntimeError` to the local ingest; the stored event kept `RuntimeError` and dropped the exception message. Alertmanager delivered `LocalDeliveryCheck` to the webhook receiver.
- `.venv/bin/python scripts/bench_mixed.py` ran eight workers for 90 seconds against isolated services: 6,103 requests, 0 failures, 67.70 rps. Chat send p95 was 25.8 ms and listing write p95 was 14.7 ms. Inbox p95 was 47.7 ms.
- Hosted staging still needs real `SENTRY_DSN` and `VITE_SENTRY_DSN` values and a production alert receiver. Local results are not production capacity.

## Hosted Sentry projects

- Created Sentry projects `go-available-server` and `go-available-frontend` in the GO Available org. Local env files now hold the DSNs. The Django services and React app send errors, traces, and logs. User identity, request bodies, and stack locals stay off.
- A Discovery `/sentry-debug/` request produced [GO-AVAILABLE-SERVER-1](https://go-available.sentry.io/issues/7927831982/) (`ZeroDivisionError: division by zero`). The web app produced [GO-AVAILABLE-FRONTEND-1](https://go-available.sentry.io/issues/7927832015/) (`Error: Sentry test error frontend`). The temporary test triggers were removed after those events arrived.
- Production still needs the DSNs in the hosted environment, a 10% trace sample rate, and frontend source maps.
