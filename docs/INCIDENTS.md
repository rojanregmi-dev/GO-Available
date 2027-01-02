# Incident response

Use this when an alert fires or users report that GO Available is slow, failing, or unavailable. Monitoring tools only help if someone can act on them.

Local alerts arrive at the [Alertmanager receiver](http://127.0.0.1:9099/alerts). Match `X-Request-ID` in the browser Network panel to service JSON logs. Follow `parent` to the caller span.

## First five minutes

1. Name the user impact: sign-in, feed, post, chat, or notifications.
2. Check [readiness probes](http://127.0.0.1:9090/targets) and `/api/v1/ready` on ports 8010–8013.
3. Check the matching golden signals: `goa:p95_seconds`, `goa:rps`, `goa:error_ratio`, `goa_inflight`, `goa_pool`, `goa_redis`.
4. Mitigate before deep debugging. Shed, restart, or restore the dependency that is saturating.
5. Keep a timeline: start, detection, action, recovery.

## Emergency controls

- Set `GOA_MAX_INFLIGHT=0` on a process to shed user traffic and keep `/api/v1/health` and `/api/v1/ready` up.
- Restore the previous cap after the dependency recovers.
- Rate limits already reject abusive clients with `429` and `Retry-After`. Do not raise those limits during an incident.
- The Messaging wakeup worker can be restarted independently. Messages stay in PostgreSQL if live fan-out fails.

## LatencySLOBurn

User p95 is above 500 ms.

1. Split read and write latency with `goa_kind_request_duration_seconds`.
2. Check `goa_pool`, `goa_inflight`, and dependency circuits.
3. If Discovery nearby search is slow, confirm the listing index and that the process is not swapping.
4. If only one route is slow, roll back the last change to that service.

## ErrorBudgetBurn

The service is spending the 99% availability budget 14.4 times faster than planned.

1. Page on this. Look at 5xx logs and Sentry for the same window.
2. If a dependency is down, expect `503` and an open circuit. Restore Account, Discovery, Social, Redis, or PostgreSQL first.
3. If a deploy caused the errors, roll that service back.
4. After recovery, record how much of the monthly budget was spent.

## ServerErrors

Server errors are above 1% but the fast burn page has not fired.

1. Treat this as a ticket unless users cannot complete a core flow.
2. Group errors by `route` and `status` in the JSON logs.
3. Fix or roll back before the burn-rate page fires.

## TrafficSpike

A service is above 40 requests per second, the local capacity budget from the mixed workload.

1. Confirm the spike is real user traffic and not a retry storm.
2. Watch `goa_inflight`, `goa_pool`, and `429`/`503` rates.
3. If saturation rises, shed with `GOA_MAX_INFLIGHT` or keep the existing rate limits.
4. Re-run the [capacity check](CAPACITY.md) before raising the budget.

## LoadShedding

The process refused user requests because it reached `GOA_MAX_INFLIGHT`.

1. Confirm probes still succeed.
2. Find the saturated resource: pool, Redis, dependency timeout, or a stuck worker.
3. Restart only the saturated process if it is wedged. Keep the cap low until latency recovers.
4. Tell users the service is busy. The API already returns `Retry-After: 1`.

## InflightSaturated

In-flight user requests stayed above 12.

1. This is the warning before load shedding at 16.
2. Check slow dependencies and database pool wait.
3. Reduce the cap only if the process is collapsing. Otherwise add capacity after measuring.

## DatabasePoolBusy

Pool usage stayed above 85%.

1. Look for slow queries and lock waits, especially party approval.
2. Confirm `DB_POOL_MAX_SIZE` and that workers are not leaking connections.
3. Shed traffic if requests are timing out on pool wait.

## DatabasePoolHeadroom

Pool usage stayed above 70% for 10 minutes.

1. This is a capacity ticket, not a page.
2. Record the traffic level that consumed the headroom.
3. Raise pool size or reduce query cost before the next expected peak.

## WakeupQueueBacklog

More than 50 Messaging wakeup retries are waiting.

1. Confirm Redis and the `retry_wakeups` worker.
2. Inbox reads still reconcile from PostgreSQL, so chat history is intact.
3. Scale or restart the worker. Do not delete the retry rows by hand.

## Cross-service outage

1. Direct messages can continue when Discovery or Social is down. Party or group chats fail closed.
2. Messaging inbox sets `parties_available` or `communities_available` to false and keeps direct threads.
3. Writes that need a live roster or friendship check return `503` and `Retry-After`. Do not bypass those checks.
4. Notification ingest retries once, then waits for the Social circuit to recover. The original post, friend request, or approval stays committed.

## CircuitOpen

A service stopped calling a failing dependency.

1. Restore the dependency named in the `503` responses.
2. The circuit probes recovery after five seconds. Do not disable it to "force" traffic through.
3. Watch error ratio after the dependency returns.

## UnexpectedDisconnects

Messaging sockets closed abnormally.

1. Check Uvicorn workers, Redis live fan-out, and client reconnects.
2. Confirm inbox polling still works if sockets fail.
3. Look for a deploy or proxy idle timeout.

## RedisUnavailable

Ready checks cannot ping the rate-limit store.

1. User requests fail closed with `503` while Redis is down. That is intended.
2. Restore Redis. Do not switch production to per-process memory limits.
3. Confirm `/api/v1/ready` returns ready after Redis is back.

## ServiceUnavailable

A readiness probe or scrape failed.

1. Check process, database, and Redis for that service.
2. `/api/v1/health` only proves the process is up. Use `/api/v1/ready` for dependencies.
3. Restart the failed process after the dependency is healthy.

## WakeupsExhausted

A live wakeup was dropped after eight retries.

1. The message is still in PostgreSQL. The recipient may need to refresh.
2. Fix Redis or the worker, then watch the retry queue.
3. Repeated drops mean live delivery is not meeting the chat objective.

## After recovery

1. Confirm p95, error ratio, inflight, and pool are back inside the [capacity budget](CAPACITY.md).
2. Write what failed, what mitigated it, and what would have detected it sooner.
3. If the same page can fire without a user-visible symptom, change the alert. Do not add another dashboard instead.
