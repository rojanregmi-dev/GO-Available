# Social and Messaging

After signing in, open **Communities**, search for the other person by their GO username, and review their profile. Send a friend request from that profile. The recipient can refresh **Friends & requests**, accept, and use **Message** once you are friends. Create a named group in **Communities**. The group appears as a circle. Open the circle to add friends and message the group. Use **Make a plan** in the chat to send a plan card with an optional time and place. Your username is shown under **Profile**.

For a party, post an activity with a guest limit. Guests use **Request to join** in Discover. The host approves requests in **Messages → Parties**. The first approval unlocks one private group chat with a pinned time and place. Later guests join that same chat and can read its earlier messages. See [hosting, iOS API, and staging checks](HOSTED_PARTY_CHAT.md).

## Conversations

| Endpoint | Behavior |
| --- | --- |
| `GET /api/v1/messaging/conversations` | List the caller’s conversations, newest created first. |
| `POST /api/v1/messaging/conversations` | Send a `peer_user_id` to open or reuse a conversation. |
| `POST /api/v1/messaging/communities/<id>/conversation` | Open or reuse the chat for a named group the caller belongs to. |
| `GET /api/v1/messaging/conversations/<id>/messages` | Read message history, newest first. |
| `POST /api/v1/messaging/conversations/<id>/messages` | Send `body` and a client-generated UUID in `client_message_id`. |
| `POST /api/v1/messaging/conversations/<id>/plans` | Share a plan card with `client_message_id`, `title`, and optional `planned_at` and `place`. |

- Send a Supabase bearer token. Messaging verifies the JWT locally and resolves the caller's stable `user_id` through Account. Request fields and development headers cannot set the sender.
- Only the two participants can view or send to a direct conversation. Other users receive `404`. A pair shares one conversation, regardless of who opens it.
- Opening or reopening a conversation requires a friendship. A block in either direction prevents opening and sending. Existing participants can still read their message history.
- Text is trimmed and must contain 1–6,000 characters. Retry a text message or plan with the same `client_message_id` and content to reuse the original. Reusing that ID with different content in the same thread returns `409`.
- Plans follow the same access and block rules as text. They appear in the same history with `kind: "PLAN_CARD"` and a `payload` containing `title`, `planned_at`, and `place`. Text messages have `kind: "TEXT"` and `payload: null`. Plan titles and places are limited to 200 characters. Send times in ISO 8601 with a time zone offset. Messaging stores and returns them in UTC.
- Both list endpoints accept `limit` from 1 to 200 (default 100) and `before` set to the last ID from the previous page. A cursor is valid only within the caller’s current list.

## Live updates and recovery

The web app uses one WebSocket per signed-in tab. Connect to `/api/v1/messaging/live` through the Messaging proxy. Send `{"token":"<access token>"}` in the first frame within eight seconds. After `ready`, send `{"type":"ping"}` every 20 seconds. Redis tracks each tab separately. An unclean disconnect can leave presence visible for up to 55 seconds. The UI checks presence every eight seconds. An unavailable presence service returns `null`.

When Supabase issues a new access token, send `{"type":"refresh","token":"<new access token>"}` on the current socket before expiry. The server replies with `{"type":"refreshed"}` only for the same verified subject and GO account. No refresh token is sent to Messaging. Each ping renews presence up to the access token’s expiry. An expired or mismatched token closes the connection with `4401`. A frame limit closes it with `4429`. On `1013`, back off and reconnect. A rejected handshake may surface as HTTP 403 before the upgrade.

| HTTP endpoint under `/api/v1/messaging` | Meaning |
| --- | --- |
| `GET /inbox` | Current direct, party, and group threads with latest message, unread count and undelivered count. If Discovery fails, `parties_available` is false and party chats are omitted. If Social fails, `communities_available` is false and group chats are omitted. Direct chats still load. |
| `GET /conversations/<id>/pending` | Up to 50 undelivered incoming messages, oldest first. |
| `POST /conversations/<id>/receipts` | Send `{"message_ids":["<uuid>"],"state":"delivered"}` or `"read"` for up to 100 IDs. Read also confirms delivery. Retries preserve the original timestamps. |
| `GET /conversations/<id>/receipts?message_id=<uuid>` | Presence and per-recipient receipts for messages you sent. Repeat the parameter for more IDs. Direct visibility requires an unblocked friendship. |

1. **Sent** means Messaging saved the message. A transaction locks one conversation and assigns increasing timestamps. Concurrent sends follow the order in which the server acquires that lock. The client merges by message ID and sorts by server time.
2. **Live delivery** starts after commit. Redis carries IDs to each recipient’s worker. The worker checks token expiry and conversation access before sending the message body over the socket. The client refreshes summaries on `message`, `party` and `receipt` events. A new approval produces one server-generated `JOIN` message when Messaging next syncs the party. Discovery keeps the admission ID so missed events can be replayed.
3. **Delivered** means a recipient’s app confirmed the specific message ID. On login or reconnect, the client fetches pending pages and confirms the IDs it received. Receiving message 12 leaves message 11 pending if it was missed. Receipts are shared across the user’s devices.
4. **Read** means the message appeared in a visible, focused chat. Opening the inbox alone leaves the message unread. Earlier group history is accessible on approval. Incoming history without read receipts counts as unread, including messages from before the upgrade.

The client reconciles live chat and inbox data every 30 seconds. Without a socket it polls open chats every four seconds and inboxes every five seconds. A closed app catches up when it returns. There is no background push notification service.

## Local development

For local development, Account runs on 8010, Messaging on 8012, and Social on 8013. Create separate PostgreSQL databases named `goa_messaging` and `goa_social`. Use each service’s `.env.example` to create its `.env`, and set the same random `SOCIAL_MESSAGING_KEY` in both services. That key is server-side only. Use the [full app setup](../README.md#run-the-full-app) for Redis and allowed origins. Start Social and Messaging in separate terminals.

```zsh
cd services/social
../../.venv/bin/python manage.py migrate
../../.venv/bin/python manage.py runserver 127.0.0.1:8013
```

```zsh
cd services/messaging
../../.venv/bin/python manage.py migrate
../../.venv/bin/python -m uvicorn config.asgi:application --host 127.0.0.1 --port 8012 --reload
```

## Service dependencies

| Endpoint | Responsibility |
| --- | --- |
| `GET /api/v1/account/me` | Account resolves the bearer token to a stable GO user ID. |
| `GET /api/v1/account/people` | Look up public names by username or up to 100 user IDs per request. |
| `GET /api/v1/social/communities` | List named groups the caller belongs to. |
| `POST /api/v1/social/communities` | Create a group with a `name`. The caller becomes the owner. |
| `GET /api/v1/social/communities/<id>` | Read a group the caller belongs to, including members. |
| `POST /api/v1/social/communities/<id>/members` | Add a friend with `peer_user_id`. |
| `POST /api/v1/social/communities/<id>/leave` | Leave a group. The last member leaving deletes it. |
| `GET /api/v1/social/relationships` | List friendships, pending requests, and people the caller has blocked. |
| `POST /api/v1/social/relationships` | Send a friend request with `peer_user_id`. A retry returns the existing pending request. |
| `POST /api/v1/social/relationships/<id>/decision` | The recipient sends `accept` as a boolean to accept or decline. |
| `PUT /api/v1/social/blocks/<peer_user_id>` | Block a user and cancel any pending request. |
| `DELETE /api/v1/social/blocks/<peer_user_id>` | Remove the caller’s block. A block by the other person remains in force. |
| `GET /api/v1/social/communities/<id>/messaging-access` | Return a group’s name and member IDs to Messaging. Requires both the caller’s bearer token and the server-only `X-Messaging-Key` header. |
| `GET /api/v1/social/messaging-permission/<peer_user_id>` | Return friendship and block flags to Messaging. Requires both the caller’s bearer token and the server-only `X-Messaging-Key` header. |
| `GET /api/v1/social/notifications` | List the caller’s updates, newest first, with an unread count. |
| `POST /api/v1/social/notifications/<id>/read` | Mark one of the caller’s updates read. |
| `POST /api/v1/social/notifications/read-all` | Mark every unread update read. |
| `POST /api/v1/social/notifications/ingest` | Record an update from Discovery or Messaging. Requires the server-only `X-Notification-Key` header. A new `kind` can be added without changing this store. |

If Social is unavailable, Messaging returns `503` for direct conversation opens and sends. Party chat checks the approved roster with Discovery instead.
