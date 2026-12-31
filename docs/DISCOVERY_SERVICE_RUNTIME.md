# Discovery Service Runtime

Discovery owns locations, search radius, and the public activity feed. It stores the stable Account `user_id` on each listing and does not store profile names or usernames.

GO AVI's public discovery feed is the behavior reference: open listings from other people, hidden once they are closed, full, or past their end time. GO A adds an explicit nearby query and keeps full activities visible until they close or expire. Other full listings stay hidden.

An activity’s capacity counts guest spots. The host is separate. The last approval moves any remaining pending requests to the waitlist. A new request while full starts as `WAITLISTED`. A cancellation frees a spot, and the host decides whom to accept. Discovery locks the listing during each decision and records an admission ID for each approval. [Messaging](HOSTED_PARTY_CHAT.md) uses that ID to announce the new member once. Configure the same private `REDIS_URL` in both services for automatic inbox updates.

## Local run

From the repository root, with the project virtualenv active:

```zsh
cd services/discovery
cp -n .env.example .env
# Set SUPABASE_URL and the database URL in .env before continuing.
python manage.py migrate
python manage.py seed_demo_listings
python manage.py runserver 127.0.0.1:8011
```

From a second terminal at the repository root, start Vite. The web preview uses the Vite proxy at `/discovery-api`, which forwards to `http://127.0.0.1:8011`. Set `VITE_DISCOVERY_API_URL` to override it.

```zsh
cd frontend
npm run dev
```

Open `http://127.0.0.1:5173/?preview=discover`.

## API

- `GET /api/v1/health`
- `GET /api/v1/ready`
- `GET /api/v1/discovery/feed?mode=&q=&period=&latitude=&longitude=&radius_meters=`
- `GET /api/v1/discovery/nearby?latitude=&longitude=&radius_meters=`
- `PUT /api/v1/discovery/location` and `GET /api/v1/discovery/location`
- `GET /api/v1/discovery/profiles/<user_id>/listings`
- `POST /api/v1/discovery/listings`
- `GET` or `PATCH /api/v1/discovery/listings/<id>`
- `POST /api/v1/discovery/listings/<id>/close`

Feed and shared listing reads are public. The web feed sends time, search and category filters. It also sends the viewer’s token when signed in so Discovery can exclude the viewer's own posts. It does not send a radius or coordinates.

Use `Authorization: Bearer <supabase jwt>` for writes. For listing creation and location updates, Discovery resolves the GO account through Account's `/api/v1/account/me`. The client may omit `user_id`. A mismatched ID returns `403`. The first write binds the sign-in to that GO account.

For each new post, send a UUID in `Idempotency-Key`. Retry with the same UUID and JSON values, including the original timestamps and coordinates. Discovery returns the existing listing with `201` even if it has since expired. Changed content with the same key returns `409`. An invalid key returns `400`. Clients that omit the header create a new listing on each valid submission. Omitted `filled_count` defaults to zero.

Apply Discovery migration `0004` before starting this version. It preserves existing listings, creates missing admission records for accepted guests and moves pending requests on full activities to the waitlist. A host retains chat history even after the last guest leaves.

Pass `timezone` as an IANA name such as `America/Chicago` so Today and Tonight follow the viewer's clock. Without it, Discovery uses UTC.

`period` follows the GO AVI home filters:

- `NOW` — happening now
- `TODAY` — now, later today, and tonight
- `TONIGHT` — later today, from 5:00 PM
- `THIS_WEEK` — the next seven days, including today

Discovery filters time windows in SQL before pagination. Nearby uses a date-line-aware bounding box and SQL haversine distance, then selects the nearest results. The default radius is 8 km. For PostgreSQL with PostGIS, run [ops/postgis.sql](../ops/postgis.sql) with psql outside a transaction on the Discovery database before setting `DISCOVERY_POSTGIS=true`. It enables the extension and creates a GiST geography index for open listings. Leave the flag unset on standard PostgreSQL or SQLite.

## Production

```zsh
cd services/discovery
python -m gunicorn config.wsgi:application --bind 0.0.0.0:$PORT --workers 2 --threads 2 --graceful-timeout 30
```

```zsh
docker build -f services/discovery/Dockerfile .
```

Use a Discovery database that is separate from Account. `DATABASE_URL` is required. Production also requires `DJANGO_SECRET_KEY`, `SUPABASE_URL` and a shared rate-limit store (`REDIS_URL` or `RATE_LIMIT_REDIS_URL`). `ALLOW_DEV_AUTH_HEADER` only works when `DJANGO_DEBUG=true`.
