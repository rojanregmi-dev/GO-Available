"""Verify local Sentry ingest, scrubbing, and Alertmanager webhook delivery.

Run from the repo root:
  .venv/bin/python scripts/check_observability.py

Starts the local ingest and receiver when those ports are free, recreates the
monitoring Compose stack, sends one controlled backend error, and posts one
Alertmanager alert. Hosted Sentry still needs a real project DSN.
"""

import json
import os
import socket
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.error import URLError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
PYTHON = sys.executable
SENTRY_STORE = Path(os.getenv("GOA_SENTRY_STORE", "/tmp/goa-sentry-events.jsonl"))
ALERT_STORE = Path(os.getenv("GOA_ALERT_STORE", "/tmp/goa-alerts.jsonl"))
SECRET = "sentry-check-secret-token"


def listening(port):
    with socket.socket() as sock:
        sock.settimeout(0.3)
        return sock.connect_ex(("127.0.0.1", port)) == 0


def wait_http(url, timeout=40):
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with urlopen(url, timeout=2) as response:
                if response.status < 500:
                    return
        except (URLError, TimeoutError, OSError):
            time.sleep(0.2)
    raise RuntimeError(f"Timed out waiting for {url}")


def start_local(script, port, reset_store):
    if listening(port):
        return None
    if reset_store.exists():
        reset_store.unlink()
    proc = subprocess.Popen(
        [PYTHON, str(ROOT / script), "--reset"],
        cwd=ROOT,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    wait_http(f"http://127.0.0.1:{port}/health")
    return proc


def read_jsonl(path):
    if not path.exists():
        return []
    rows = []
    for line in path.read_text().splitlines():
        if line.strip():
            rows.append(json.loads(line))
    return rows


def send_controlled_error():
    if SENTRY_STORE.exists():
        SENTRY_STORE.unlink()
    env = os.environ | {
        "SENTRY_DSN": "http://goa@127.0.0.1:9000/1",
        "DJANGO_SETTINGS_MODULE": "config.settings",
        "PYTHON_DOTENV_DISABLED": "1",
        "DJANGO_DEBUG": "false",
        "DJANGO_SECRET_KEY": "observability-check",
        "DATABASE_URL": "sqlite:///:memory:",
        "SUPABASE_URL": "https://check.invalid",
        "REDIS_URL": "redis://127.0.0.1:6379/0",
        "RATE_LIMIT_REDIS_URL": "redis://127.0.0.1:6379/0",
    }
    script = f"""
import os, sys
sys.path[:0] = [{str(ROOT / "services")!r}, {str(ROOT / "services/discovery")!r}]
os.environ.update({env!r})
import django
django.setup()
from goa_runtime.observability import tracker
sdk = tracker()
assert sdk, "Sentry SDK did not start"
sdk.set_extra("token", {SECRET!r})
try:
    raise RuntimeError("controlled sentry check")
except Exception:
    sdk.capture_exception()
sdk.flush(timeout=5)
"""
    subprocess.run([PYTHON, "-c", script], check=True, cwd=ROOT / "services/discovery")
    deadline = time.time() + 10
    events = []
    while time.time() < deadline:
        events = read_jsonl(SENTRY_STORE)
        if events:
            break
        time.sleep(0.2)
    assert events, "Local Sentry ingest received no event"
    blob = json.dumps(events)
    assert SECRET not in blob, "Scrubbed Sentry event still contained extra data"
    assert "RuntimeError" in blob, events
    print(
        "PASS Sentry: controlled RuntimeError arrived with request data scrubbed.",
        flush=True,
    )


def deliver_alert():
    if ALERT_STORE.exists():
        ALERT_STORE.unlink()
    now = datetime.now(timezone.utc)
    payload = [
        {
            "labels": {
                "alertname": "LocalDeliveryCheck",
                "severity": "warning",
                "service": "observability",
            },
            "annotations": {"summary": "Local Alertmanager receiver check"},
            "startsAt": now.isoformat(),
            "endsAt": (now + timedelta(minutes=5)).isoformat(),
        }
    ]
    request = Request(
        "http://127.0.0.1:9093/api/v2/alerts",
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urlopen(request, timeout=5) as response:
        assert response.status in {200, 202}
    deadline = time.time() + 20
    delivered = []
    while time.time() < deadline:
        delivered = read_jsonl(ALERT_STORE)
        if any(
            alert.get("labels", {}).get("alertname") == "LocalDeliveryCheck"
            for row in delivered
            for alert in row.get("alerts", [])
        ):
            print(
                "PASS Alertmanager: webhook receiver recorded LocalDeliveryCheck.",
                flush=True,
            )
            return
        time.sleep(0.3)
    raise AssertionError(f"Alertmanager did not deliver the test alert: {delivered}")


def main():
    sentry = start_local("ops/sentry_local.py", 9000, SENTRY_STORE)
    receiver = start_local("ops/alert_receiver.py", 9099, ALERT_STORE)
    subprocess.run(
        ["docker", "compose", "-f", "ops/compose.yml", "up", "-d"],
        cwd=ROOT,
        check=True,
    )
    subprocess.run(
        [
            "docker",
            "compose",
            "-f",
            "ops/compose.yml",
            "up",
            "-d",
            "--force-recreate",
            "prometheus",
            "statsd",
            "alertmanager",
        ],
        cwd=ROOT,
        check=True,
    )
    wait_http("http://127.0.0.1:9093/-/ready")
    wait_http("http://127.0.0.1:9090/-/ready")
    deadline = time.time() + 20
    managers = {}
    while time.time() < deadline:
        with urlopen(
            "http://127.0.0.1:9090/api/v1/alertmanagers", timeout=5
        ) as response:
            managers = json.load(response)
        if managers.get("data", {}).get("activeAlertmanagers"):
            break
        time.sleep(0.4)
    else:
        raise AssertionError(managers)
    with urlopen("http://127.0.0.1:9090/api/v1/rules", timeout=5) as response:
        rules = json.load(response)
    names = {
        rule.get("name")
        for group in rules.get("data", {}).get("groups", [])
        for rule in group.get("rules", [])
    }
    missing = {
        "LatencySLOBurn",
        "ErrorBudgetBurn",
        "LoadShedding",
        "TrafficSpike",
    } - names
    assert not missing, f"Prometheus is missing SRE alerts: {sorted(missing)}"
    print(
        "PASS Prometheus: latency, error-budget, traffic, and shed alerts are loaded."
    )
    send_controlled_error()
    deliver_alert()
    print(
        "Local Sentry ingest is on :9000 and the Alertmanager receiver is on :9099. "
        "Hosted staging still needs real SENTRY_DSN and VITE_SENTRY_DSN values.",
        flush=True,
    )
    return sentry, receiver


if __name__ == "__main__":
    main()
