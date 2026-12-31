# Running and measuring GO A

Use the [normal setup](../README.md#run-the-full-app), including migrations. Discovery 0005 adds an index and Messaging 0005 adds the retry queue. Set the following before starting the four services. The local Compose stack binds its published ports to loopback.

```sh
docker compose -f ops/compose.yml up -d
export STATSD_HOST=127.0.0.1
export STATSD_PORT=9125
```

Start one supervised worker from the repository root in addition to the API processes.

```sh
(cd services/messaging && ../../.venv/bin/python manage.py retry_wakeups)
```

The worker uses the Messaging database and Redis. It retries failed message and receipt wakeups after commit. Jobs hold recipient IDs and event metadata. They contain no message body. PostgreSQL row locks let multiple workers claim separate jobs. Failed jobs back off for up to eight attempts. Success or exhaustion removes the row. Duplicate wakeups are possible. The inbox still reconciles with PostgreSQL if a process dies before enqueue or a job expires. This worker does not send email or device notifications.

## Troubleshooting

The browser sends a fresh 32-character hexadecimal `X-Request-ID` for each API call. Look for the matching response header in Network and filter service JSON logs by `request_id`. Follow each `parent` to the caller's `span`. Forward `X-Request-ID` and `X-Parent-Span` through internal proxies. This is HTTP log correlation. Jobs and WebSocket frames are outside that trace.

To opt in to error tracking, configure a backend `SENTRY_DSN` per service and a public `VITE_SENTRY_DSN` before building the frontend. Uncaught browser exceptions, failed API calls and unhandled Django view exceptions are captured. The integration strips request data, breadcrumbs and exception messages. No hosted destination is enabled by default.

Open [Prometheus](http://127.0.0.1:9090) and inspect [targets](http://127.0.0.1:9090/targets) and [alerts](http://127.0.0.1:9090/alerts). Query `goa:p95_seconds`, `goa_requests_total`, `goa_errors_total`, `goa_pool`, `goa_disconnects_total`, `goa_redis` and `probe_success`. Pool usage is the latest reporting worker's percentage. UDP metrics are best effort. The [rules](../ops/rules.yml) use starting thresholds of 500 ms p95 and 1% server errors. Alerts are visible in Prometheus. Configure Alertmanager and a receiver for external delivery. Local readiness probes use Docker Desktop's host gateway. Replace them with deployed endpoints for staging. Stop the local stack with `docker compose -f ops/compose.yml down`.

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
