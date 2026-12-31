# Running and measuring GO A

Use the [normal setup](../README.md#run-the-full-app), including migrations. Discovery 0005 adds an index and Messaging 0005 adds the retry queue. Set the following before starting the four services. The local Compose stack binds its published ports to loopback.

```sh
.venv/bin/python ops/sentry_local.py
.venv/bin/python ops/alert_receiver.py
docker compose -f ops/compose.yml up -d
export STATSD_HOST=127.0.0.1
export STATSD_PORT=9125
```

The four services read `SENTRY_DSN` from each service `.env`. The web app reads `VITE_SENTRY_DSN` from `frontend/.env.local`. Those files stay uncommitted. Local traces are sampled at 100%. Production should start at 10%. The SDK drops user identity, request bodies, cookies, and stack locals.

Start one supervised worker from the repository root in addition to the API processes.

```sh
(cd services/messaging && ../../.venv/bin/python manage.py retry_wakeups)
```

The worker uses the Messaging database and Redis. It retries failed message and receipt wakeups after commit. Jobs hold recipient IDs and event metadata. They contain no message body. PostgreSQL row locks let multiple workers claim separate jobs. Failed jobs back off for up to eight attempts. Success or exhaustion removes the row. Duplicate wakeups are possible. The inbox still reconciles with PostgreSQL if a process dies before enqueue or a job expires. This worker does not send email or device notifications.

## Troubleshooting

The browser sends a fresh 32-character hexadecimal `X-Request-ID` for each API call. Look for the matching response header in Network and filter service JSON logs by `request_id`. Follow each `parent` to the caller's `span`. Forward `X-Request-ID` and `X-Parent-Span` through internal proxies. This is HTTP log correlation. Jobs and WebSocket frames are outside that trace.

Sentry projects `go-available-server` and `go-available-frontend` receive errors from the Django APIs and the React app. Open [GO Available Sentry](https://go-available.sentry.io/issues/). A local verification sent `ZeroDivisionError: division by zero` from Discovery and `Error: Sentry test error frontend` from the web app. Production frontend builds still need source maps uploaded with a Sentry auth token. For a local ingest check without the hosted projects, point `SENTRY_DSN` at `http://goa@127.0.0.1:9000/1` and run `.venv/bin/python scripts/check_observability.py`.

Open [Prometheus](http://127.0.0.1:9090), [Alertmanager](http://127.0.0.1:9093), [targets](http://127.0.0.1:9090/targets) and [alerts](http://127.0.0.1:9090/alerts). Query `goa:p95_seconds`, `goa_requests_total`, `goa_errors_total`, `goa_pool`, `goa_disconnects_total`, `goa_redis` and `probe_success`. Pool usage is the latest reporting worker's percentage. UDP metrics are best effort. The [rules](../ops/rules.yml) use starting thresholds of 500 ms p95 and 1% server errors. Prometheus forwards firing alerts to Alertmanager, which posts them to the local receiver on port 9099. Local readiness probes use Docker Desktop's host gateway. Replace them with deployed endpoints for staging. Stop the local stack with `docker compose -f ops/compose.yml down`.

## Local performance sample

Use local PostgreSQL with permission to create databases and Redis on port 6379. The script creates a temporary database, seeds 10,000 listings, checks for a populated nearby page, runs two Gunicorn workers with two threads each, and tears down the database. Run from the repo root.

```sh
python3 -m venv /tmp/goa-locust
/tmp/goa-locust/bin/pip install locust==2.46.0
.venv/bin/python scripts/bench_discovery.py /tmp/goa-locust/bin/locust
```

To compare a previous checkout, append its root as the second argument. The same script ran against commit `3b0eb94` and the SQL changes with eight Locust users, a 50–150 ms wait between reads and a 15-second window. The original version calculated distance in Python. The updated run used portable SQL on PostgreSQL without PostGIS.

| Measurement | Original | Updated |
| --- | ---: | ---: |
| Feed p95 | 40 ms | 20 ms |
| Nearby p95 | 31 ms | 26 ms |
| Combined p95 | 36 ms | 24 ms |
| Requests per second | 65.03 | 69.63 |
| Failed / total | 0 / 963 | 0 / 1,032 |

These short local reads do not establish production capacity, sustained throughput, chat performance or PostGIS speed. Repeat under representative staging traffic before setting service objectives.

## Mixed chat and write workload

`.venv/bin/python scripts/bench_mixed.py` starts an isolated issuer and the four APIs on temporary databases, opens one party chat, then runs eight workers for 90 seconds. The mix is feed and nearby reads, inbox and history reads, listing creates, and party chat sends. One local run recorded:

| Measurement | Result |
| --- | ---: |
| Feed p95 | 15.2 ms |
| Nearby p95 | 17.9 ms |
| Inbox p95 | 47.7 ms |
| History p95 | 27.4 ms |
| Chat send p95 | 25.8 ms |
| Listing write p95 | 14.7 ms |
| Requests per second | 67.70 |
| Failed / total | 0 / 6,103 |

This is a local mixed sample on disposable databases. It does not replace a hosted staging soak.
