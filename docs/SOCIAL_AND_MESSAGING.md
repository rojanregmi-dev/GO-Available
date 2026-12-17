# Social and Messaging

After signing in, open **Messages**, search for the other person by their GO username, and send a friend request. The recipient can refresh **Friends & requests**, accept, and open a chat. Use **Make a plan** to send a plan card with an optional time and place. Your username is shown under **Profile**.

For a party, post an activity with a guest limit. Guests use **Request to join** in Discover. The host approves requests in **Messages → Parties**. The first approval unlocks one private group chat with a pinned time and place. Later guests join that same chat and can read its earlier messages. See [hosting, iOS API, and staging checks](HOSTED_PARTY_CHAT.md).

## Conversations

| Endpoint | Behavior |
| --- | --- |
| `GET /api/v1/messaging/conversations` | List the caller’s conversations, newest created first. |
| `POST /api/v1/messaging/conversations` | Send a `peer_user_id` to open or reuse a conversation. |
| `GET /api/v1/messaging/conversations/<id>/messages` | Read message history, newest first. |
| `POST /api/v1/messaging/conversations/<id>/messages` | Send `body` and a client-generated UUID in `client_message_id`. |
| `POST /api/v1/messaging/conversations/<id>/plans` | Share a plan card with `client_message_id`, `title`, and optional `planned_at` and `place`. |

- Send a Supabase bearer token. Messaging asks Account for the caller’s stable `user_id`. Request fields and development headers cannot set the sender.
- Only the two participants can view or send to a direct conversation. Other users receive `404`. A pair shares one conversation, regardless of who opens it.
- Opening or reopening a conversation requires a friendship. A block in either direction prevents opening and sending. Existing participants can still read their message history.
- Text is trimmed and must contain 1–6,000 characters. Retry a text message or plan with the same `client_message_id` and content to reuse the original. Reusing that ID with different content in the same thread returns `409`.
- Plans follow the same access and block rules as text. They appear in the same history with `kind: "PLAN_CARD"` and a `payload` containing `title`, `planned_at`, and `place`. Text messages have `kind: "TEXT"` and `payload: null`. Plan titles and places are limited to 200 characters. Send times in ISO 8601 with a time zone offset. Messaging stores and returns them in UTC.
- Both list endpoints accept `limit` from 1 to 200 (default 100) and `before` set to the last ID from the previous page. A cursor is valid only within the caller’s current list.

## Local development

For local development, Account runs on 8010, Messaging on 8012, and Social on 8013. Create separate PostgreSQL databases named `goa_messaging` and `goa_social`. Use each service’s `.env.example` to create its `.env`, and set the same random `SOCIAL_MESSAGING_KEY` in both services. That key is server-side only. Start Social and Messaging in separate terminals.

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

## Service dependencies

| Endpoint | Responsibility |
| --- | --- |
| `GET /api/v1/account/me` | Account resolves the bearer token to a stable GO user ID. |
| `GET /api/v1/account/people` | Look up public names by username or up to 100 user IDs per request. |
| `GET /api/v1/social/relationships` | List friendships, pending requests, and people the caller has blocked. |
| `POST /api/v1/social/relationships` | Send a friend request with `peer_user_id`. A retry returns the existing pending request. |
| `POST /api/v1/social/relationships/<id>/decision` | The recipient sends `accept` as a boolean to accept or decline. |
| `PUT /api/v1/social/blocks/<peer_user_id>` | Block a user and cancel any pending request. |
| `DELETE /api/v1/social/blocks/<peer_user_id>` | Remove the caller’s block. A block by the other person remains in force. |
| `GET /api/v1/social/messaging-permission/<peer_user_id>` | Return friendship and block flags to Messaging. Requires both the caller’s bearer token and the server-only `X-Messaging-Key` header. |

If Social is unavailable, Messaging returns `503` for direct conversation opens and sends. Party chat checks the approved roster with Discovery instead.
