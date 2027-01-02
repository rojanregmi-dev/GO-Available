# GO Available

<img align="right" src="frontend/public/go-available-activities.jpg" width="224" alt="Friends playing basketball, gardening, and exploring an outdoor market">

**Find people and plans that fit your free time.**

GO Available is a social coordination platform for real-time local plans. Browse a pickup game, grab coffee, post an open activity, approve guests from a waitlist, and coordinate in one shared chat where the time and place stay pinned.

Built as a clean multi-service system: a **React + TypeScript** web client backed by **four Django REST Framework microservices**, **Supabase Auth**, **four isolated PostgreSQL databases**, and **Redis**.

[How it works](#how-it-works) · [Architecture](#architecture) · [Status](#status) · [Quick start](#try-the-demo) · [Full app](#run-the-full-app) · [Checks](#checks)

<br clear="right">

## How it works

1. **Host a game.** Choose **Post → Activity**, enter *Pickup basketball* at *Rec Center*, pick **Now**, and leave one guest spot. Allow location access or enter coordinates under **Set location manually**. Posting opens the game's requests. Return anytime from your profile or **Messages → Parties → Requests**.
2. **Find a game.** A second person opens **Home**, selects **Activities**, searches for *basketball*, and chooses **Request to join**. The app opens the request status in **Messages → Parties**.
3. **Choose the guest.** The host accepts the request. If the guest is viewing that request, the shared chat opens automatically. If they are elsewhere, the chat is available in **Messages → Parties**.
4. **Coordinate the meetup.** Approved guests can read earlier messages and use **Make a plan** to suggest a time or place. The inbox shows the latest message and an unread count. Open the chat to see who is online and whether your message was delivered or read.
5. **Fill a cancellation.** A third person chooses **Join waitlist** on the full game. When a guest leaves, they lose chat access and the host can accept a replacement into the same chat. **Close post** stops new requests and approvals while preserving chat for current members.

For a one-on-one conversation, search for a username in **Communities**, open that member’s profile, and send a friend request. After they accept, **Message** on their profile opens the chat.

## Architecture

The web client talks to four Django REST Framework services through a single-origin proxy. Each service owns its own PostgreSQL database with **no cross-database foreign keys or shared tables**. Services exchange stable Account `user_id` UUIDs over HTTP, so changing a username preserves friendships, posts, and chat history.

```mermaid
flowchart LR
  Web["Web App (React + TS)"]
  Auth["Supabase Auth (JWT / JWKS)"]
  GW["Proxy / API Gateway"]
  Account["Account Service :8010"]
  Discovery["Discovery Service :8011"]
  Messaging["Messaging Service :8012 (ASGI + WS)"]
  Social["Social Service :8013"]
  DB1[("Account Postgres")]
  DB2[("Discovery Postgres")]
  DB3[("Messaging Postgres")]
  DB4[("Social Postgres")]
  Redis[("Redis (limits, pub/sub, presence)")]

  Web -->|Sign in| Auth
  Web -->|HTTPS + WebSocket| GW
  GW --> Account
  GW --> Discovery
  GW --> Messaging
  GW --> Social

  Account --> DB1
  Discovery --> DB2
  Messaging --> DB3
  Social --> DB4

  Discovery --> Redis
  Messaging --> Redis
  Account --> Redis
  Social --> Redis
  Account -.->|Verify JWT| Auth
  Discovery -.->|Verify JWT| Auth
```

| Component | Port | Responsibility | Guide |
| --- | ---: | --- | --- |
| [Web](frontend/src) | 5173 | Sign-in, feed, map preview, posting, profiles, and live chat | [API clients](frontend/src/lib) |
| [Account](services/account) | 8010 | Verify Supabase tokens, own stable `user_id` / `user_number`, resolve public profiles | [Runtime](docs/ACCOUNT_SERVICE_RUNTIME.md) |
| [Discovery](services/discovery) | 8011 | Store listings, filter the feed, handle geo queries, guest approvals, and waitlists | [Feed API](docs/DISCOVERY_SERVICE_RUNTIME.md) |
| [Messaging](services/messaging) | 8012 | Store messages, plan cards, and receipts; serve WebSocket live chat via Uvicorn | [Chat API](docs/SOCIAL_AND_MESSAGING.md) |
| [Social](services/social) | 8013 | Manage friendships, two-way blocks, and direct messaging permissions | [Relationship API](docs/SOCIAL_AND_MESSAGING.md#service-dependencies) |

### Key engineering decisions

- **Strict service ownership:** No service reads or writes another service's database. Identity uses immutable UUIDs (`user_id`), not mutable handles.
- **Safe retries:** Listing creation (`Idempotency-Key`) and chat sends (`client_message_id`) are idempotent with conflict detection (`409`).
- **Concurrency-safe capacity:** Approving a party request locks the listing row (`select_for_update`), preventing overbooking under simultaneous requests. Durable `Admission` IDs ensure join announcements replay once.
- **Honest message delivery:** PostgreSQL is the source of truth; Redis transports only event IDs and ephemeral tab presence (never chat bodies or rosters). Delivery and read receipts are explicitly acknowledged by recipient devices — never inferred from online presence.
- **Graceful fallback:** Messaging commits to PostgreSQL, then publishes IDs via Redis to recipients' WebSocket workers. The web app [reconnects and fetches missed messages](frontend/src/hooks/useLiveInbox.ts) if a notification is lost. [Delivery and read receipts](docs/SOCIAL_AND_MESSAGING.md#live-updates-and-recovery) work over HTTP polling if live updates fail and the [rate-limit store](docs/HOSTED_PARTY_CHAT.md#service-limits-and-failures) is available.
- **Centralized access control:** [Messaging](services/messaging/api/conversations/service.py) asks [Social](services/social/api/services/relationships.py) about friendship and blocks for direct chats. For a party, it checks [Discovery's approved guest list](services/discovery/api/views/parties.py). The [party API guide](docs/HOSTED_PARTY_CHAT.md) covers the request sequence and staging checks.

<details>
<summary><strong>Follow a post through the code</strong></summary>

1. [PostPage](frontend/src/pages/PostPage.tsx) collects the activity details. The [Discovery client](frontend/src/lib/discovery.ts) sends `POST /api/v1/discovery/listings`.
2. The [listing view](services/discovery/api/views/listings.py) checks the signed-in user with Account. The [service](services/discovery/api/services/listings.py) runs [validation](services/discovery/api/validation.py) and saves the listing. Retrying the same submission with its original `Idempotency-Key` returns the saved listing.
3. Another browser requests `GET /api/v1/discovery/feed`. Discovery keeps full activities visible for waitlisting, filters out closed or expired listings, and [formats the response](services/discovery/api/serializers.py).
4. [DiscoverPage](frontend/src/pages/DiscoverPage.tsx) stores the results in React state and renders a [card](frontend/src/components/DiscoveryCard.tsx) for each match.

</details>

## Status

| Area | State | Details |
| --- | --- | --- |
| Auth & identity | Working locally & in CI | Supabase ES256 JWT verification via JWKS, stable `user_id` + PostgreSQL `user_number` sequence |
| Discovery & waitlists | Working locally & in CI | Time/category/search filtering, nearby geo API, idempotent posts, host approvals, waitlists, closure |
| Social & 1:1 DMs | Working locally & in CI | Friend requests, bidirectional blocks, direct chat, plan cards, server-key permission checks |
| Party chat & live inbox | Working locally & in CI | Shared group chat, admission replay, WebSocket updates, delivery/read receipts, HTTP polling fallback |
| Web UI | Redesigned | Directory-style desktop & mobile layout, horizontal listing cards, structured post/profile/chat views |
| Web distance filter & map | Not yet wired | Home refreshes on focus and every 30s without viewer coordinates; map view is illustrative |
| Hosted staging, iOS, push | Planned | Documented in [staging checks](docs/HOSTED_PARTY_CHAT.md#staging-check) and [Account readiness](docs/ACCOUNT_SERVICE_PRODUCTION_READINESS.md) |

## Try the demo

Explore six sample listings with just the web app and Discovery. This local preview uses its own SQLite file. You can browse without PostgreSQL or a Supabase account.

Use Python 3.10, Node.js 24, and npm. Run each terminal block from the repository root on macOS or Linux.

### 1. Install dependencies

```sh
python3.10 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
npm --prefix frontend ci
```

### 2. Start Discovery

In the first terminal, run the following commands in a subshell so the demo settings expire when the server stops.

```sh
(
  set -e
  cd services/discovery
  export PYTHON_DOTENV_DISABLED=1 DJANGO_DEBUG=true DATABASE_URL=sqlite:///preview.sqlite3
  ../../.venv/bin/python manage.py migrate
  ../../.venv/bin/python manage.py seed_demo_listings
  ../../.venv/bin/python manage.py runserver 127.0.0.1:8011
)
```

### 3. Open the web app

In a second terminal, start Vite.

```sh
npm --prefix frontend run dev
```

Open the [local Discover preview](http://127.0.0.1:5173/?preview=discover). Choose **This Week** and search for `trail`. You should see **Morning Trail Walk**. Switch to **Map View** to locate its pin. Rerun the seed command in the demo environment to refresh expired listings.

## Run the full app

For sign-in, posting, approvals, and chat, stop the preview servers and keep the dependencies installed above. Use PostgreSQL 16, Redis 7 for rate limits and live updates, and a Supabase project with email links or Google sign-in enabled.

<details>
<summary><strong>Configure local databases and credentials</strong></summary>

Start PostgreSQL. On a fresh local installation, create one database per service. Skip any database that already exists.

```sh
createdb goa_account
createdb goa_discovery
createdb goa_social
createdb goa_messaging
```

Copy the configuration templates. The commands preserve existing local files.

```sh
for service in account discovery social messaging
do
  cp -n "services/$service/.env.example" "services/$service/.env"
done
cp -n frontend/.env.example frontend/.env.local
```

| File | What to set |
| --- | --- |
| Each service’s `.env` | Set `DATABASE_URL` to the corresponding PostgreSQL database, such as `postgresql:///goa_discovery`. Discovery’s example defaults to SQLite. Account requires PostgreSQL for its user number sequence. |
| All four services | Set `SUPABASE_URL` to the same project origin. Replace the sample `DJANGO_SECRET_KEY` in each service with a unique local value. |
| All four services | Set `REDIS_URL=redis://127.0.0.1:6379/0` for shared limits. Discovery and Messaging also use this server for live events. Set Messaging’s `WS_ORIGINS=http://127.0.0.1:5173,http://localhost:5173` for local development. |
| Social and Messaging | Generate one random value with `openssl rand -hex 32` and set it as `SOCIAL_MESSAGING_KEY` in both services. Keep this key on the servers. |
| Social, Discovery, and Messaging | Generate another random value and set it as `NOTIFICATION_INGEST_KEY` in those three services. Discovery also needs `SOCIAL_SERVICE_URL=http://127.0.0.1:8013`. Keep this key on the servers. |
| `frontend/.env.local` | Set `VITE_SUPABASE_URL` and `VITE_SUPABASE_PUBLISHABLE_KEY`. Leave the API URL overrides blank to use the [local proxies](frontend/vite.config.ts). |

Allow `http://127.0.0.1:5173/` as a redirect URL in Supabase. Keep local credentials out of Git. Only put public client settings in `VITE_*` variables.

</details>

<details>
<summary><strong>Apply migrations and start the app</strong></summary>

From the repository root, migrate each service.

```sh
for service in account discovery social messaging
do
  (cd "services/$service" && ../../.venv/bin/python manage.py migrate) || break
done
```

Run each line in a **separate terminal** from the repository root. Skip the first line if Redis is already running. Messaging uses Uvicorn to serve HTTP and WebSockets together.

```sh
redis-server --bind 127.0.0.1 --port 6379
.venv/bin/python services/account/manage.py runserver 127.0.0.1:8010
(cd services/discovery && ../../.venv/bin/python manage.py runserver 127.0.0.1:8011)
.venv/bin/python services/social/manage.py runserver 127.0.0.1:8013
(cd services/messaging && ../../.venv/bin/python -m uvicorn config.asgi:application --host 127.0.0.1 --port 8012 --reload)
npm --prefix frontend run dev
```

Open [GO Available](http://127.0.0.1:5173/) in separate browser profiles. Use two accounts for the [pickup game walkthrough](#how-it-works) and a third for the waitlist. Each backend exposes `/api/v1/health` for process health and `/api/v1/ready` for database and rate-limit store connectivity.

</details>

## Checks

See the [observability runbook](docs/OBSERVABILITY.md) for latency, traffic, error, and saturation objectives, the [capacity budget](docs/CAPACITY.md), and the [incident runbook](docs/INCIDENTS.md).

With PostgreSQL and Redis running locally, use `make check` from the repository root. No hosted account is required. Checks use an isolated rate-limit namespace and default to `redis://127.0.0.1:6379/0`. Set `GOA_TEST_REDIS_URL` to use another test instance.

| Command | Scope |
| --- | --- |
| `make check` | All backend checks, web client tests, and the production web build |
| `make backend` | Black, Django checks, WSGI and ASGI imports, migration drift, OpenAPI validation, and tests |
| `make account`, `make discovery`, `make social`, `make messaging` | One service |
| `make web` | Client tests, TypeScript checks, and Vite build |
| `.venv/bin/python scripts/check_post_chat.py --browser` | Full local workflow from post to waitlist, shared chat, replacement guest and closure |
| `.venv/bin/python scripts/check_observability.py` | Local Sentry ingest, scrubbed error, SRE alerts, and Alertmanager webhook delivery |
| `.venv/bin/python scripts/check_capacity.py` | Live local probe latency, readiness, and the starting capacity budget |
| `.venv/bin/python scripts/bench_mixed.py` | Isolated 90-second mix of reads, listing writes, and party chat |

The [workflow check](scripts/check_post_chat.py) creates and removes four temporary PostgreSQL databases and uses locally signed test accounts. It needs a role with permission to create databases, a Redis executable on PATH or in `.venv/bin` (or `GOA_TEST_REDIS_URL`), and Chrome. Set `GOA_E2E_ADMIN_DATABASE_URL` to override `postgresql:///postgres` or `GOA_CHROME_PATH` to override the macOS Chrome path. Omit `--browser` for the API checks alone.

Backend checks ignore service `.env` files. The default connection is `postgresql:///postgres`. Django needs permission to create and remove a temporary `test_postgres` database. Use `GOA_CHECK_DATABASE_URL` to select another local test instance.

[GitHub Actions](.github/workflows/ci.yml) runs the checks for pull requests targeting `main` and pushes to `main`. Each backend job also applies migrations, builds its container, and checks both health endpoints.

---

[Account readiness](docs/ACCOUNT_SERVICE_PRODUCTION_READINESS.md) · [Capacity](docs/CAPACITY.md) · [Incidents](docs/INCIDENTS.md) · [Hosting & staging checks](docs/HOSTED_PARTY_CHAT.md) · [Roadmap](docs/GO_A_4_MONTH_PRODUCTION_ROADMAP.md) · [Development log](PROGRESS.md)
