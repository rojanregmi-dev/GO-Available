# GO Available

<img align="right" src="frontend/public/go-available-activities.jpg" width="216" alt="Friends playing basketball, gardening, and exploring an outdoor market">

**Find people and plans that fit your free time.**

Have an hour between classes? Browse a pickup game, meet someone for coffee, or post a plan of your own. Choose when and where to meet, set a guest limit, and approve requests as they come in.

Once you accept the first guest, everyone on the approved list shares one chat. The time and place stay pinned, so the next person to join can catch up without asking the group to repeat the details.

[Try the demo](#try-the-demo) · [Run the full app](#run-the-full-app) · [Architecture](#architecture) · [Checks](#checks)

<br clear="right">

## From an open spot to a group chat

1. **Host a game.** Choose **Post → Activity**, enter *Pickup basketball* at *Rec Center*, pick **Now**, and leave one guest spot. Allow location access or enter coordinates under **Set location manually**. Posting opens the game's requests. You can return from your profile or **Messages → Parties → Requests**.
2. **Find a game.** A second person opens **Home**, selects **Activities**, searches for *basketball*, and chooses **Request to join**. The app opens the request status in **Messages → Parties**.
3. **Choose the guest.** The host accepts the request. If the guest is viewing that request, the shared chat opens automatically. If they are elsewhere, the chat is available in **Messages → Parties**.
4. **Coordinate the meetup.** Approved guests can read earlier messages and use **Make a plan** to suggest a time or place. The inbox shows the latest message and an unread count. Open the chat to see how many others are online and whether your message was delivered or read.
5. **Fill a cancellation.** A third person chooses **Join waitlist** on the full game. When the guest leaves, they lose chat access and the host can accept a replacement into the same chat. **Close post** stops new requests and approvals while preserving chat for current members.

For a one-on-one conversation, search for a username in **Messages** and send a friend request. Once the other person accepts, either friend can open the chat.

> **Current web build**
>
> Home filters by time, category and text. Signed-in users see their own posts on Profile and other people's posts on Home. Home refreshes on focus and every 30 seconds while open. The web feed does not filter by distance. The map is illustrative. Communities and Notifications are navigation previews.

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

For sign-in, posting, approvals, and chat, stop the preview servers and keep the dependencies installed above. Use PostgreSQL 16, Redis 7 for live updates, and a Supabase project with email links or Google sign-in enabled.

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
| Account and Discovery | Set `SUPABASE_URL` to the same project origin. Replace the sample `DJANGO_SECRET_KEY` in each service with a unique local value. |
| Discovery and Messaging | Set the same `REDIS_URL=redis://127.0.0.1:6379/0` in both services. Set Messaging’s `WS_ORIGINS=http://127.0.0.1:5173,http://localhost:5173` for local development. |
| Social and Messaging | Generate one random value with `openssl rand -hex 32` and set it as `SOCIAL_MESSAGING_KEY` in both services. Keep this key on the servers. |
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

Open [GO Available](http://127.0.0.1:5173/) in separate browser profiles. Use two accounts for the [pickup game walkthrough](#from-an-open-spot-to-a-group-chat) and a third for the waitlist. Each backend exposes `/api/v1/health` for process health and `/api/v1/ready` for database connectivity.

</details>

## Architecture

The React and TypeScript client calls four Django REST Framework services. Each service owns its PostgreSQL database. They exchange stable Account `user_id` values over HTTP, so changing a username preserves friendships, posts, and chat history.

| Component | Port | Responsibility | Guide |
| --- | ---: | --- | --- |
| [Web](frontend/src) | 5173 | Sign-in, feed, profiles, and chat | [API clients](frontend/src/lib) |
| [Account](services/account) | 8010 | Verify Supabase tokens and resolve public profiles | [Runtime](docs/ACCOUNT_SERVICE_RUNTIME.md) |
| [Discovery](services/discovery) | 8011 | Store listings, filter the feed, and manage guest approvals | [Feed API](docs/DISCOVERY_SERVICE_RUNTIME.md) |
| [Messaging](services/messaging) | 8012 | Store messages, plans and receipts, serve live chat | [Chat API](docs/SOCIAL_AND_MESSAGING.md) |
| [Social](services/social) | 8013 | Manage friendships, blocks, and direct messaging permissions | [Relationship API](docs/SOCIAL_AND_MESSAGING.md#service-dependencies) |

**How do messages arrive?** Messaging saves each message in PostgreSQL. Redis then alerts the WebSocket workers serving the recipients. The web app [reconnects and fetches missed messages](frontend/src/hooks/useLiveInbox.ts) even if a live notification was lost. [Delivery and read receipts](docs/SOCIAL_AND_MESSAGING.md#live-updates-and-recovery) work with HTTP polling when Redis is unavailable.

**Who can open a chat?** [Messaging](services/messaging/api/conversations/service.py) asks [Social](services/social/api/services/relationships.py) about friendship and blocks for direct chats. For a party, it checks [Discovery’s approved guest list](services/discovery/api/views/parties.py). The [party API guide](docs/HOSTED_PARTY_CHAT.md) covers the request sequence and staging checks.

<details>
<summary><strong>Follow a post through the code</strong></summary>

1. [PostPage](frontend/src/pages/PostPage.tsx) collects the activity details. The [Discovery client](frontend/src/lib/discovery.ts) sends `POST /api/v1/discovery/listings`.
2. The [listing view](services/discovery/api/views/listings.py) checks the signed-in user with Account. The [service](services/discovery/api/services/listings.py) runs [validation](services/discovery/api/validation.py) and saves the listing. Retrying the same submission with its original `Idempotency-Key` returns the saved listing.
3. Another browser requests `GET /api/v1/discovery/feed`. Discovery keeps full activities visible for waitlisting, filters out closed or expired listings and [formats the response](services/discovery/api/serializers.py).
4. [DiscoverPage](frontend/src/pages/DiscoverPage.tsx) stores the results in React state and renders a [card](frontend/src/components/DiscoveryCard.tsx) for each match.

</details>

## Checks

With GNU Make and PostgreSQL running locally, use `make check` from the repository root. No hosted account is required. To include the Redis integration test, run `GOA_TEST_REDIS_URL=redis://127.0.0.1:6379/0 make check`. CI supplies a temporary Redis instance.

| Command | Scope |
| --- | --- |
| `make check` | All backend checks, web client tests, and the production web build |
| `make backend` | Black, Django checks, WSGI and ASGI imports, migration drift, OpenAPI validation, and tests |
| `make account`, `make discovery`, `make social`, `make messaging` | One service |
| `make web` | Client tests, TypeScript checks, and Vite build |
| `.venv/bin/python scripts/check_post_chat.py --browser` | Full local workflow from post to waitlist, shared chat, replacement guest and closure |

The [workflow check](scripts/check_post_chat.py) creates and removes four temporary PostgreSQL databases and uses locally signed test accounts. It needs a role with permission to create databases, a Redis executable on PATH or in `.venv/bin` (or `GOA_TEST_REDIS_URL`), and Chrome. Set `GOA_E2E_ADMIN_DATABASE_URL` to override `postgresql:///postgres` or `GOA_CHROME_PATH` to override the macOS Chrome path. Omit `--browser` for the API checks alone.

Backend checks ignore service `.env` files. The default connection is `postgresql:///postgres`. Django needs permission to create and remove a temporary `test_postgres` database. Use `GOA_CHECK_DATABASE_URL` to select another local test instance.

[GitHub Actions](.github/workflows/ci.yml) runs the checks for pull requests targeting `main` and pushes to `main`. Each backend job also applies migrations, builds its container, and checks both health endpoints.

[Account readiness](docs/ACCOUNT_SERVICE_PRODUCTION_READINESS.md) · [Roadmap](docs/GO_A_4_MONTH_PRODUCTION_ROADMAP.md) · [Development log](PROGRESS.md)
