# Host and verify party chat

The web app and iOS client can use the same HTTPS JSON API. Send the user's Supabase access token as `Authorization: Bearer <token>`. Treat all IDs as UUIDs, and parse dates as ISO 8601. Refresh the access token with Supabase when the session expires. Store only client-safe configuration in the app. The Messaging-to-Social key belongs on the servers.

## Server setup

Build each service with its Dockerfile from the repository root. Give Account, Discovery, Social, and Messaging separate PostgreSQL databases. Run `python manage.py migrate --noinput` for each service before routing traffic to the new version. Start each image with its included command. Messaging uses Uvicorn for HTTP and WebSockets. The other services use Gunicorn. Configure a health probe on `/api/v1/health` and a readiness probe on `/api/v1/ready`.

| Service | Required production settings |
| --- | --- |
| All | `DJANGO_DEBUG=false`, a strong `DJANGO_SECRET_KEY`, `DJANGO_ALLOWED_HOSTS`, the service's `DATABASE_URL`, `SUPABASE_URL`, `SUPABASE_JWT_AUDIENCE`, the platform's `PORT` and a shared Redis URL for limits |
| Account | `SUPABASE_URL`, token audience as configured by Supabase, `ALLOW_DEV_AUTH_HEADER=false` |
| Discovery | Account's HTTPS origin in `ACCOUNT_SERVICE_URL`, the same Supabase issuer and audience, `ALLOW_DEV_AUTH_HEADER=false` |
| Social | Account's HTTPS origin in `ACCOUNT_SERVICE_URL`, a randomly generated `SOCIAL_MESSAGING_KEY` |
| Messaging | HTTPS origins in `ACCOUNT_SERVICE_URL`, `DISCOVERY_SERVICE_URL`, and `SOCIAL_SERVICE_URL`, plus the same `SOCIAL_MESSAGING_KEY` |

Set `REDIS_URL` on all four services. Discovery and Messaging must share the same private Redis instance for live events. Set Messaging’s `WS_ORIGINS` to the comma-separated list of exact HTTPS web origins. Forward WebSocket upgrades at `/messaging-api/api/v1/messaging/live` to Messaging’s `/api/v1/messaging/live`, preserve the Origin header and allow an idle timeout above 60 seconds. See the [live protocol](SOCIAL_AND_MESSAGING.md#live-updates-and-recovery).

The hosted web gateway should forward `/account-api/*`, `/discovery-api/*`, `/social-api/*`, and `/messaging-api/*` to their services, stripping the prefix and forwarding `Authorization`. Serve the built frontend and these routes from the same HTTPS origin. Configure the public Supabase URL and publishable key at frontend build time. Register that web origin's auth callback in Supabase. A native iOS client can call the same gateway paths over HTTPS. A native sign-in callback and actual iOS app still need their own configuration and device test.

## Service limits and failures

Each service uses atomic Redis counters. Replicas of a service must share `RATE_LIMIT_REDIS_URL` and `RATE_LIMIT_NAMESPACE` (default `goa`). The URL defaults to `REDIS_URL`. Use a separate limit store to keep HTTP polling available during a live Redis outage. In production a missing limit URL prevents startup. An unavailable limit store returns `503` with `Retry-After`, and readiness fails. The process health endpoint stays available. A debug preview with neither URL uses local counters.

| Scope | Default window | Setting |
| --- | --- | --- |
| HTTP per service and peer IP, excluding health and readiness | 3,000/min | `HTTP_IP_PER_MINUTE` |
| Account creation and profile updates per verified subject | 5/min and 10/min | `ACCOUNT_CREATE_THROTTLE_RATE`, `ACCOUNT_UPDATE_THROTTLE_RATE` |
| Discovery writes per verified subject | 30/min | `DISCOVERY_WRITE_THROTTLE_RATE` |
| Social and Messaging per verified subject in each service | 600 reads/min and 120 writes/min | `USER_READ_PER_MINUTE`, `USER_WRITE_PER_MINUTE` |
| Messaging WebSocket handshakes per peer IP and authenticated inbound frames per subject | 120/min and 60/min | `WS_CONNECT_PER_MINUTE`, `WS_FRAMES_PER_MINUTE` |

HTTP limits return `429` and a retry delay. The IP limit uses the immediate peer. A gateway can share one budget across callers, so configure per-client limits at the gateway and size the service budget for the combined traffic. Only enable `DJANGO_TRUST_PROXY_SSL_HEADER=true` behind a trusted gateway that replaces client-supplied forwarded protocol headers and prevents direct access to the service.

Social, Messaging and Discovery verify signed tokens locally and cache successful Account ID mappings for at most 30 seconds per worker or until token expiry, whichever comes first. Account changes can take that long to propagate. Friendship, block and party membership decisions are fetched separately. Service GETs use a bounded HTTPS connection pool with redirects disabled. A connection failure or a 502, 503 or 504 allows one retry. After three consecutive failed calls a worker pauses requests to that origin for five seconds before probing again.

Containers default to two workers (`WEB_CONCURRENCY`) and a 30 second shutdown window (`GRACEFUL_TIMEOUT`). Gunicorn uses two threads per worker (`GUNICORN_THREADS`). Social and Messaging use psycopg pools with up to five PostgreSQL connections per worker (`DB_POOL_MAX_SIZE`). Budget connections across all replicas. Include `services/goa_runtime` when deploying outside Docker.

## Party API sequence

Forward the `Idempotency-Key` request header through the gateway. Web and iOS clients should generate one UUID per submission and reuse the original [post data and key](DISCOVERY_SERVICE_RUNTIME.md#api) on retry. Account supplies the host identity. A guest count of seven means seven guests plus the host.

| Action | Method and service path |
| --- | --- |
| Create a party | `POST /api/v1/discovery/listings` with `mode: "ACTIVITY"` and `capacity` set to the number of guest spots |
| Request to join | `POST /api/v1/discovery/listings/<listing_id>/join-requests` |
| Check invitations or hosted parties | `GET /api/v1/discovery/parties` |
| Review requests as the host | `GET /api/v1/discovery/listings/<listing_id>/join-requests` |
| Accept or decline | `POST /api/v1/discovery/listings/<listing_id>/join-requests/<request_id>/decision` with `{"accept": true}` or `{"accept": false}` |
| Cancel your request or leave | `DELETE /api/v1/discovery/listings/<listing_id>/join-requests/<request_id>` using your own request ID |
| Open the shared chat | `POST /api/v1/messaging/parties/<listing_id>/conversation` |
| Read or send messages | `GET/POST /api/v1/messaging/conversations/<conversation_id>/messages` |
| Share a plan | `POST /api/v1/messaging/conversations/<conversation_id>/plans` |
| Close the post as host | `POST /api/v1/discovery/listings/<listing_id>/close` |

On the web, posting an activity opens its request manager. Requesting a spot opens the guest's status screen. On a party update or a polling refresh, look up the same listing in the party list. If the guest is viewing that request and the response has `role=ACCEPTED` and `chat_open=true`, open the shared conversation. Guests elsewhere can open it later from **Messages → Parties**. Returning to the party list or another chat does not trigger a redirect.

Open-chat returns the shared conversation ID and party metadata, including member IDs, time, and place. Render the welcome card from that response. Request history with `limit` and an optional `before` cursor. Reuse `client_message_id` when retrying the same text or plan. Pending, waitlisted and declined users receive `404` for party chat. Full activities accept waitlist requests and return `409` for approvals until a spot opens. Leaving revokes access and frees the spot. Only the host can choose a replacement. Closed and expired parties reject new requests and approvals with `409`. Existing members can continue using their chat after the event. Direct-message blocks apply to direct chat. Party access follows the host's approval list.

## Staging check

1. Check all four readiness probes over the actual gateway and confirm that an unsigned private request returns `401`.
2. In two isolated browser sessions with staging Supabase accounts, host a one-guest activity. Confirm the host sees its requests. Request to join as the guest and confirm that the pending guest cannot open the chat.
3. Leave the guest on the request screen and accept as the host. Confirm automatic entry on the guest's screen. Open the chat as host, confirm the welcome card, send a text and reply with a plan from the guest.
4. On a separate one-spot activity, confirm a pending or declined account receives `404` for the conversation. Approve two competing pending requests concurrently and confirm that one gets `409`.
5. Confirm a full game stays visible. Have a third account join the waitlist, let one guest leave and check that the host must explicitly accept the replacement. Verify one join announcement and denied access for the departed guest.
6. Close a recipient’s tabs, send a message and sign back in. Check the preview, unread count and delivery confirmation. Open the chat and check the read confirmation.
7. Repeat the join, read, and send checks from an iPhone build using the staging URL. Verify session refresh, HTTPS trust, and the sign-in callback on device before release.

Local live-chat verification uses separate PostgreSQL databases, Redis, Uvicorn and a local token issuer. The staging checks above exercise actual hosted routing, credentials, and the mobile client.
