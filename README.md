# GO A

GO A is the production rebuild of GO, using lessons from GO avi as the main reference for security, backend behavior, and load-tested patterns.

## Product Direction

- Mobile app first.
- Web app later uses the same backend APIs.
- Supabase Auth proves who the user is.
- Django services own GO business logic and data.
- Each service owns its own PostgreSQL database.

## Service Ownership

```text
GO A
├── Account Service
│   └── Account PostgreSQL
├── Discovery Service
│   └── Discovery PostgreSQL
├── Social Service
│   └── Social PostgreSQL
└── Messaging Service
    └── Messaging PostgreSQL
```

No service reads or writes another service's database directly.

Account owns identity and profiles. Discovery serves the nearby feed and map and owns activity guest approvals. Social owns friend requests, friendships, and blocks. Messaging owns direct and party conversations, text messages, and chat plan cards.

## Identity Rule

- `user_id`: internal stable UUID, never changes.
- `user_number`: stable public account number, never changes.
- `username`: public handle like Instagram, can change.
- `display_name`: visible name, can change.

Relationships, messages, ownership, blocks, and service records must use stable identity, not username.

## Current Stack

- Python 3.10.6 locally
- Django 5.2
- Django REST Framework
- PostgreSQL per service
- Supabase Auth with JWT verification in Account
- Gunicorn for production WSGI runtime

## Account Service Runtime

Account Service local development still uses Django management commands.
Production hosting should run the WSGI app with Gunicorn:

```zsh
cd services/account
python -m gunicorn config.wsgi:application --bind 0.0.0.0:$PORT
```

The Account Service can also be built as a container:

```zsh
docker build -f services/account/Dockerfile .
```

Runtime details are documented in [docs/ACCOUNT_SERVICE_RUNTIME.md](docs/ACCOUNT_SERVICE_RUNTIME.md).

Account production readiness is tracked in [docs/ACCOUNT_SERVICE_PRODUCTION_READINESS.md](docs/ACCOUNT_SERVICE_PRODUCTION_READINESS.md).

The 4-month production roadmap is tracked in [docs/GO_A_4_MONTH_PRODUCTION_ROADMAP.md](docs/GO_A_4_MONTH_PRODUCTION_ROADMAP.md).

Discovery runtime is documented in [docs/DISCOVERY_SERVICE_RUNTIME.md](docs/DISCOVERY_SERVICE_RUNTIME.md). Local Discovery listens on port 8011 so it does not collide with other apps on 8000 or 8001.

## Messaging Service

After signing in, open **Messages**, search for the other person by their GO username, and send a friend request. The recipient can refresh **Friends & requests**, accept, and open a chat. Use **Make a plan** to send a plan card with an optional time and place. Your username is shown under **Profile**.

For a party, post an activity with a guest limit. Guests use **Request to join** in Discover. The host approves requests in **Messages → Parties**. The first approval unlocks one private group chat with a pinned time and place. Later guests join that same chat and can read its earlier messages. See [hosting, iOS API, and staging checks](docs/HOSTED_PARTY_CHAT.md).

| Endpoint | Behavior |
| --- | --- |
| `GET /api/v1/messaging/conversations` | List the caller’s conversations, newest created first. |
| `POST /api/v1/messaging/conversations` | Send a `peer_user_id` to open or reuse a conversation. |
| `GET /api/v1/messaging/conversations/<id>/messages` | Read message history, newest first. |
| `POST /api/v1/messaging/conversations/<id>/messages` | Send `body` and a client-generated UUID in `client_message_id`. |
| `POST /api/v1/messaging/conversations/<id>/plans` | Share a plan card with `client_message_id`, `title`, and optional `planned_at` and `place`. |

- Send a Supabase bearer token. Messaging asks Account for the caller’s stable `user_id`. Request fields and development headers cannot set the sender.
- Only the two participants can view or send to a conversation. Other users receive `404`. A pair shares one conversation, regardless of who opens it.
- Opening or reopening a conversation requires a friendship. A block in either direction prevents opening and sending. Existing participants can still read their message history.
- Text is trimmed and must contain 1–6,000 characters. Retry a text message or plan with the same `client_message_id` and content to reuse the original. Reusing that ID with different content in the same thread returns `409`.
- Plans follow the same access and block rules as text. They appear in the same history with `kind: "PLAN_CARD"` and a `payload` containing `title`, `planned_at`, and `place`. Text messages have `kind: "TEXT"` and `payload: null`. Plan titles and places are limited to 200 characters. Send times in ISO 8601 with a time zone offset; Messaging stores and returns them in UTC.
- Both list endpoints accept `limit` from 1 to 200 (default 100) and `before` set to the last ID from the previous page. A cursor is valid only within the caller’s current list.

For local development, Account runs on 8010, Messaging on 8012, and Social on 8013. Create separate PostgreSQL databases named `goa_messaging` and `goa_social`. Use each service’s `.env.example` to create its `.env`, and set the same random `SOCIAL_MESSAGING_KEY` in both services. That key is server-side only. Start Social and Messaging in separate terminals:

```zsh
cd services/social
../../.venv/bin/python manage.py migrate
../../.venv/bin/python manage.py runserver 127.0.0.1:8013
```

```zsh
cd services/messaging
../../.venv/bin/python manage.py migrate
../../.venv/bin/python manage.py runserver 127.0.0.1:8012
```

Account resolves identity via `GET /api/v1/account/me` and exposes public names and usernames through the signed-in `GET /api/v1/account/people` lookup. Social uses `GET/POST /api/v1/social/relationships` for the friendship list and requests, `POST /api/v1/social/relationships/<id>/decision` for acceptance or decline, and `PUT/DELETE /api/v1/social/blocks/<peer_user_id>` for blocks. The server-only `GET /api/v1/social/messaging-permission/<peer_user_id>` returns friendship and block flags to Messaging. If Messaging cannot verify permissions through Social, it returns `503` on opens and sends.

## First Foundation Goal

Create the Django foundation inside `services/account/`, then add the first Account Service health endpoint:

```text
GET /api/v1/health
```

After that, add readiness checks, environment config, PostgreSQL, migrations, and Supabase JWT verification.
