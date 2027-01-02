# Capacity planning

GO Available plans capacity from measured latency, traffic, errors, and saturation. Local numbers are a starting budget. They are not hosted production capacity.

## Current local budget

These figures come from the isolated Discovery and mixed workloads in the [observability notes](OBSERVABILITY.md).

| Resource | Local budget | Why |
| --- | --- | --- |
| User request SLO | p95 ≤ 500 ms, 99% non-5xx | Starting objectives until staging soak |
| Mixed local traffic | about 68 requests/second across four APIs | Eight workers, 90 seconds, 0 failures |
| Per-service spike alert | 40 requests/second | Leaves headroom under the mixed sample |
| WSGI process | 2 workers × 2 threads | Container default |
| ASGI Messaging | 2 workers | HTTP and sockets together |
| Database pool | 5 connections per process | `DB_POOL_MAX_SIZE` |
| In-flight user requests | 16 per process, shed at the cap | `GOA_MAX_INFLIGHT` |
| User read / write limits | 600 / 120 per minute | Shared Redis windows |
| IP limit | 3000 requests per minute | Applied before auth work |

A process with 2 threads and a pool of 5 can wait on the database before it runs out of threads. Watch pool usage and in-flight requests together.

## Headroom

Keep at least 30% unused pool and in-flight capacity at the expected peak. `DatabasePoolHeadroom` tickets at 70% pool use. `InflightSaturated` pages above 12 in-flight requests. `LoadShedding` pages when the process starts refusing work.

Do not raise rate limits, pool size, or worker count because a dashboard looks quiet. Raise them only after a representative workload stays inside the SLO with headroom left.

## How to remeasure

1. Run `.venv/bin/python scripts/bench_discovery.py` after Discovery query or index changes.
2. Run `.venv/bin/python scripts/bench_mixed.py` after chat, write, or fan-out changes.
3. Run `.venv/bin/python scripts/check_capacity.py` against the local APIs to confirm live p95, error rate, and saturation.
4. Repeat the same mix on hosted staging before changing production objectives.

Record the date, commit, request mix, p95, error rate, peak in-flight, and peak pool use. If p95 or errors miss the SLO, fix the bottleneck before adding traffic.

## What this budget does not cover

The local samples do not prove hosted database size, multi-region latency, push delivery, or a long soak with reconnecting sockets. Idle local traffic is normal. `TrafficSpike` is the local traffic alert. An unexpected traffic drop matters after hosted staging has steady users.
