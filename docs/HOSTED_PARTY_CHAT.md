# Host and verify party chat

The web app and iOS client can use the same HTTPS JSON API. Send the user's Supabase access token as `Authorization: Bearer <token>`. Treat all IDs as UUIDs, and parse dates as ISO 8601. Refresh the access token with Supabase when the session expires. Store only client-safe configuration in the app. The Messaging-to-Social key belongs on the servers.

## Server setup

Build each service with its Dockerfile from the repository root. Give Account, Discovery, Social, and Messaging separate PostgreSQL databases. Run `python manage.py migrate --noinput` for each service before routing traffic to the new version. Start each image with its included Gunicorn command and configure a health probe on `/api/v1/health` and a readiness probe on `/api/v1/ready`.

| Service | Required production settings |
| --- | --- |
| All | `DJANGO_DEBUG=false`, a strong `DJANGO_SECRET_KEY`, `DJANGO_ALLOWED_HOSTS`, the service's `DATABASE_URL`, and the platform's `PORT` |
| Account | `SUPABASE_URL`, token audience as configured by Supabase, `ALLOW_DEV_AUTH_HEADER=false` |
| Discovery | Account's HTTPS origin in `ACCOUNT_SERVICE_URL`, the same Supabase issuer and audience, `ALLOW_DEV_AUTH_HEADER=false` |
| Social | Account's HTTPS origin in `ACCOUNT_SERVICE_URL`, a randomly generated `SOCIAL_MESSAGING_KEY` |
| Messaging | HTTPS origins in `ACCOUNT_SERVICE_URL`, `DISCOVERY_SERVICE_URL`, and `SOCIAL_SERVICE_URL`, plus the same `SOCIAL_MESSAGING_KEY` |

The hosted web gateway should forward `/account-api/*`, `/discovery-api/*`, `/social-api/*`, and `/messaging-api/*` to their services, stripping the prefix and forwarding `Authorization`. Serve the built frontend and these routes from the same HTTPS origin. Configure the public Supabase URL and publishable key at frontend build time. Register that web origin's auth callback in Supabase. A native iOS client can call the same gateway paths over HTTPS. A native sign-in callback and actual iOS app still need their own configuration and device test.

## Party API sequence

| Action | Method and service path |
| --- | --- |
| Create a party | `POST /api/v1/discovery/listings` with `mode: "ACTIVITY"` and `capacity` set to the number of guest spots |
| Request to join | `POST /api/v1/discovery/listings/<listing_id>/join-requests` |
| Check invitations or hosted parties | `GET /api/v1/discovery/parties` |
| Review requests as the host | `GET /api/v1/discovery/listings/<listing_id>/join-requests` |
| Accept or decline | `POST /api/v1/discovery/listings/<listing_id>/join-requests/<request_id>/decision` with `{"accept": true}` or `{"accept": false}` |
| Open the shared chat | `POST /api/v1/messaging/parties/<listing_id>/conversation` |
| Read or send messages | `GET/POST /api/v1/messaging/conversations/<conversation_id>/messages` |
| Share a plan | `POST /api/v1/messaging/conversations/<conversation_id>/plans` |

Open-chat returns the shared conversation ID and party metadata, including member IDs, time, and place. Render the welcome card from that response. Request history with `limit` and an optional `before` cursor. Reuse `client_message_id` when retrying the same text or plan. Pending and declined users receive `404` for party chat. A full or closed party returns `409` for a new request or approval. Existing members can continue using their chat after the event. Direct-message blocks apply to direct chat. Party access follows the host's approval list.

## Staging check

1. Check all four readiness probes over the actual gateway and confirm that an unsigned private request returns `401`.
2. In two isolated browser sessions with staging Supabase accounts, host a seven-guest activity, request to join, and confirm that the guest cannot open the chat until the host accepts.
3. Open **Messages → Parties** in both sessions. Confirm the welcome card and shared history, send a text from the host, and reply with a plan from the guest.
4. Check that a pending or declined account receives `404` for the conversation. Approve the final spot with two competing requests and confirm that one gets `409`.
5. Repeat the join, read, and send checks from an iPhone build using the staging URL. Verify session refresh, HTTPS trust, and the sign-in callback on device before release.

Local verification uses Gunicorn with debugging off, HTTPS, separate PostgreSQL databases, and a local token issuer. The staging checks above exercise actual hosted routing, credentials, and the mobile client.
