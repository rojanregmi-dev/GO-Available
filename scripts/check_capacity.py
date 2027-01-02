"""Check live local golden signals against the starting capacity budget.

Run from the repo root with the four APIs already listening:
  .venv/bin/python scripts/check_capacity.py
"""

from concurrent.futures import ThreadPoolExecutor
from statistics import quantiles
from urllib.error import HTTPError, URLError
from urllib.request import urlopen
import json
import sys
import time

SERVICES = {
    "account": "http://127.0.0.1:8010",
    "discovery": "http://127.0.0.1:8011",
    "messaging": "http://127.0.0.1:8012",
    "social": "http://127.0.0.1:8013",
}
P95_BUDGET_MS = 500
SAMPLES = 20


def timed(url):
    start = time.monotonic()
    try:
        with urlopen(url, timeout=2) as response:
            body = response.read()
            status = response.status
    except HTTPError as exc:
        body = exc.read()
        status = exc.code
    except (URLError, TimeoutError, OSError) as exc:
        return {"ok": False, "status": 0, "ms": 2000, "error": str(exc)}
    elapsed = (time.monotonic() - start) * 1000
    payload = {}
    if body:
        try:
            payload = json.loads(body)
        except json.JSONDecodeError:
            payload = {}
    return {"ok": status == 200, "status": status, "ms": elapsed, "body": payload}


def p95(values):
    if len(values) < 2:
        return values[0] if values else 0
    return quantiles(values, n=20)[18]


def check_service(name, origin):
    ready = timed(origin + "/api/v1/ready")
    health = timed(origin + "/api/v1/health")
    samples = [timed(origin + "/api/v1/health")["ms"] for _ in range(SAMPLES)]
    latency = p95(samples)
    result = {
        "service": name,
        "health": health["status"],
        "ready": ready["status"],
        "database": ready.get("body", {}).get("database"),
        "health_p95_ms": round(latency, 2),
        "within_latency_budget": latency <= P95_BUDGET_MS,
    }
    result["ok"] = (
        health["ok"]
        and ready["ok"]
        and result["within_latency_budget"]
        and ready.get("body", {}).get("status") == "ready"
    )
    return result


def main():
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(lambda item: check_service(*item), SERVICES.items()))
    print(json.dumps({"budget_p95_ms": P95_BUDGET_MS, "services": results}, indent=2))
    failed = [row["service"] for row in results if not row["ok"]]
    if failed:
        print("Capacity check failed for: " + ", ".join(failed), file=sys.stderr)
        return 1
    print(
        "Local probes are ready and health p95 is inside the 500 ms budget. "
        "Re-run the mixed workload before raising traffic limits."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
