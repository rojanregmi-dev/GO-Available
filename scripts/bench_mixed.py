"""Run a longer mixed read/write/chat workload against isolated local services.

Run from the repo root:
  .venv/bin/python scripts/bench_mixed.py

Creates temporary PostgreSQL databases, a local JWKS issuer, and the four APIs.
Does not use development databases or hosted credentials.
"""

import ipaddress
import json
import os
import random
import shutil
import socket
import ssl
import statistics
import subprocess
import sys
import tempfile
import threading
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen
from uuid import uuid4

import jwt
import psycopg
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID
from jwt.algorithms import ECAlgorithm
from psycopg import sql

ROOT = Path(__file__).resolve().parents[1]
DURATION = int(os.getenv("GOA_MIXED_SECONDS", "90"))
WORKERS = int(os.getenv("GOA_MIXED_WORKERS", "8"))


def port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def percentile(values, pct):
    if not values:
        return 0
    ordered = sorted(values)
    index = min(len(ordered) - 1, max(0, round((pct / 100) * (len(ordered) - 1))))
    return ordered[index]


def main():
    admin_url = os.getenv("GOA_E2E_ADMIN_DATABASE_URL", "postgresql:///postgres")
    admin_parts = urlsplit(admin_url)
    created = []
    processes = []
    logs = []
    key = ec.generate_private_key(ec.SECP256R1())
    public = ECAlgorithm.to_jwk(key.public_key(), as_dict=True)
    public.update(kid="local-mixed-bench", alg="ES256")
    with tempfile.TemporaryDirectory(
        prefix="goa-mixed-"
    ) as directory, ExitStack() as stack:
        folder = Path(directory)

        class Issuer(BaseHTTPRequestHandler):
            def do_GET(self):
                if self.path != "/auth/v1/.well-known/jwks.json":
                    self.send_error(404)
                    return
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(json.dumps({"keys": [public]}).encode())

            def log_message(self, *args):
                pass

        now = datetime.now(timezone.utc)
        name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "GO A mixed bench")])
        cert = (
            x509.CertificateBuilder()
            .subject_name(name)
            .issuer_name(name)
            .public_key(key.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(now - timedelta(minutes=1))
            .not_valid_after(now + timedelta(days=1))
            .add_extension(
                x509.SubjectAlternativeName(
                    [x509.IPAddress(ipaddress.ip_address("127.0.0.1"))]
                ),
                False,
            )
            .sign(key, hashes.SHA256())
        )
        cert_file, key_file = folder / "cert.pem", folder / "key.pem"
        cert_file.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
        key_file.write_bytes(
            key.private_bytes(
                serialization.Encoding.PEM,
                serialization.PrivateFormat.PKCS8,
                serialization.NoEncryption(),
            )
        )
        server_ssl = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        server_ssl.load_cert_chain(cert_file, key_file)
        client_ssl = ssl.create_default_context(cafile=str(cert_file))
        issuer = ThreadingHTTPServer(("127.0.0.1", 0), Issuer)
        issuer.socket = server_ssl.wrap_socket(issuer.socket, server_side=True)
        threading.Thread(target=issuer.serve_forever, daemon=True).start()
        origins = {
            service: f"https://127.0.0.1:{port()}"
            for service in ("account", "discovery", "social", "messaging")
        }
        issuer_origin = f"https://127.0.0.1:{issuer.server_port}"
        secret = uuid4().hex

        def start(command, cwd, env, label):
            log = stack.enter_context((folder / f"{label}.log").open("w+"))
            logs.append((label, log))
            proc = subprocess.Popen(command, cwd=cwd, env=env, stdout=log, stderr=log)
            processes.append(proc)
            return proc

        def api(service, path, token=None, body=None, method=None, extra=None):
            headers = dict(extra or {})
            if token:
                headers["Authorization"] = "Bearer " + token
            if body is not None:
                headers["Content-Type"] = "application/json"
            req = Request(
                origins[service] + path,
                method=method,
                headers=headers,
                data=json.dumps(body).encode() if body is not None else None,
            )
            started = time.monotonic()
            try:
                response = urlopen(req, timeout=8, context=client_ssl)
            except HTTPError as exc:
                response = exc
            with response:
                raw = response.read()
                elapsed = (time.monotonic() - started) * 1000
                data = json.loads(raw) if raw else None
                return response.status, data, elapsed

        def wait_ready(url, process):
            for _ in range(90):
                if process.poll() is not None:
                    raise RuntimeError(f"Server exited before {url} was ready")
                try:
                    with urlopen(url, timeout=2, context=client_ssl) as response:
                        if response.status == 200:
                            return
                except (URLError, TimeoutError):
                    time.sleep(0.15)
            raise RuntimeError(f"Readiness timeout: {url}")

        def expect(result, code):
            status, data, _elapsed = result
            assert status == code, (status, data, code)
            return data

        try:
            redis_url = os.getenv("GOA_TEST_REDIS_URL")
            if not redis_url:
                executable = shutil.which("redis-server") or str(
                    ROOT / ".venv/bin/redis-server"
                )
                redis_port = port()
                start(
                    [
                        executable,
                        "--bind",
                        "127.0.0.1",
                        "--port",
                        str(redis_port),
                        "--save",
                        "",
                        "--appendonly",
                        "no",
                    ],
                    ROOT,
                    os.environ,
                    "redis",
                )
                redis_url = f"redis://127.0.0.1:{redis_port}/0"
            for service, origin in origins.items():
                db_name = f"goa_mixed_{service}_{uuid4().hex[:8]}"
                with psycopg.connect(admin_url, autocommit=True) as conn:
                    conn.execute(
                        sql.SQL("CREATE DATABASE {}").format(sql.Identifier(db_name))
                    )
                created.append(db_name)
                env = os.environ | {
                    "PYTHON_DOTENV_DISABLED": "1",
                    "DJANGO_DEBUG": "false",
                    "DJANGO_SECRET_KEY": secret,
                    "DJANGO_ALLOWED_HOSTS": "127.0.0.1,localhost",
                    "DATABASE_URL": f"{admin_parts.scheme}://{admin_parts.netloc}/{db_name}"
                    + (f"?{admin_parts.query}" if admin_parts.query else ""),
                    "SUPABASE_URL": issuer_origin,
                    "SUPABASE_JWT_AUDIENCE": "authenticated",
                    "ALLOW_DEV_AUTH_HEADER": "false",
                    "SSL_CERT_FILE": str(cert_file),
                    "ACCOUNT_SERVICE_URL": origins["account"],
                    "DISCOVERY_SERVICE_URL": origins["discovery"],
                    "SOCIAL_SERVICE_URL": origins["social"],
                    "SOCIAL_MESSAGING_KEY": secret,
                    "ACCOUNT_CREATE_THROTTLE_RATE": "1000/minute",
                    "DISCOVERY_WRITE_THROTTLE_RATE": "10000/minute",
                    "USER_READ_PER_MINUTE": "10000",
                    "USER_WRITE_PER_MINUTE": "10000",
                    "HTTP_IP_PER_MINUTE": "30000",
                    "RATE_LIMIT_NAMESPACE": db_name,
                    "REDIS_URL": redis_url,
                    "RATE_LIMIT_REDIS_URL": redis_url,
                    "WS_ORIGINS": "http://127.0.0.1:5173",
                }
                cwd = ROOT / "services" / service
                subprocess.run(
                    [sys.executable, "manage.py", "migrate", "--noinput"],
                    cwd=cwd,
                    env=env,
                    check=True,
                    stdout=subprocess.DEVNULL,
                )
                common = ["--certfile", str(cert_file), "--keyfile", str(key_file)]
                if service == "messaging":
                    cmd = [
                        sys.executable,
                        "-m",
                        "uvicorn",
                        "config.asgi:application",
                        "--host",
                        "127.0.0.1",
                        "--port",
                        origin.rsplit(":", 1)[1],
                        "--workers",
                        "2",
                        "--ssl-certfile",
                        str(cert_file),
                        "--ssl-keyfile",
                        str(key_file),
                    ]
                else:
                    cmd = [
                        sys.executable,
                        "-m",
                        "gunicorn",
                        "config.wsgi:application",
                        "--bind",
                        origin.removeprefix("https://"),
                        "--workers",
                        "2",
                        "--threads",
                        "2",
                        *common,
                    ]
                proc = start(cmd, cwd, env, service)
                wait_ready(origin + "/api/v1/ready", proc)

            people = ["host", *[f"guest{i}" for i in range(1, 6)]]
            tokens = {}
            accounts = {}
            for person in people:
                user_id = str(uuid4())
                token = jwt.encode(
                    {
                        "sub": user_id,
                        "iss": issuer_origin + "/auth/v1",
                        "aud": "authenticated",
                        "exp": int(time.time()) + 3600,
                    },
                    key,
                    algorithm="ES256",
                    headers={"kid": "local-mixed-bench"},
                )
                tokens[person] = token
                accounts[person] = expect(
                    api(
                        "account",
                        "/api/v1/account",
                        token,
                        {"username": person, "display_name": person.title()},
                    ),
                    201,
                )

            host = tokens["host"]
            guests = [tokens[f"guest{i}"] for i in range(1, 6)]
            listing = {
                "user_id": accounts["host"]["user_id"],
                "title": "Mixed Bench Party",
                "place": "Student Union",
                "mode": "ACTIVITY",
                "note": "",
                "theme": "",
                "photo": "",
                "latitude": 29.88,
                "longitude": -97.94,
                "capacity": 8,
                "filled_count": 0,
                "starts_at": datetime.now(timezone.utc).isoformat(),
                "ends_at": (
                    datetime.now(timezone.utc) + timedelta(hours=3)
                ).isoformat(),
            }
            listings = "/api/v1/discovery/listings"
            post = expect(
                api(
                    "discovery",
                    listings,
                    host,
                    listing,
                    extra={"Idempotency-Key": str(uuid4())},
                ),
                201,
            )
            listing_id = post["id"]
            joins = f"{listings}/{listing_id}/join-requests"
            requests = [
                expect(api("discovery", joins, token, method="POST"), 201)
                for token in guests
            ]
            for request in requests:
                expect(
                    api(
                        "discovery",
                        f"{joins}/{request['id']}/decision",
                        host,
                        {"accept": True},
                    ),
                    200,
                )
            thread = expect(
                api(
                    "messaging",
                    f"/api/v1/messaging/parties/{listing_id}/conversation",
                    host,
                    method="POST",
                ),
                200,
            )
            chat_path = f"/api/v1/messaging/conversations/{thread['id']}"
            members = [host, *guests]
            samples = defaultdict(list)
            failures = []
            lock = threading.Lock()
            stop_at = time.time() + DURATION

            def record(name, status, elapsed, ok):
                with lock:
                    samples[name].append(elapsed)
                    if not ok:
                        failures.append((name, status))

            def worker(index):
                rng = random.Random(index + 17)
                while time.time() < stop_at:
                    token = members[index % len(members)]
                    roll = rng.random()
                    if roll < 0.35:
                        status, _data, elapsed = api(
                            "discovery", "/api/v1/discovery/feed?period=NOW"
                        )
                        record("feed", status, elapsed, status == 200)
                    elif roll < 0.55:
                        status, _data, elapsed = api(
                            "discovery",
                            "/api/v1/discovery/nearby?period=NOW&latitude=29.88&longitude=-97.94&radius_meters=5000",
                        )
                        record("nearby", status, elapsed, status == 200)
                    elif roll < 0.70:
                        status, _data, elapsed = api(
                            "messaging", "/api/v1/messaging/inbox", token
                        )
                        record("inbox", status, elapsed, status == 200)
                    elif roll < 0.82:
                        status, _data, elapsed = api(
                            "messaging", chat_path + "/messages", token
                        )
                        record("history", status, elapsed, status == 200)
                    elif roll < 0.92:
                        status, _data, elapsed = api(
                            "messaging",
                            chat_path + "/messages",
                            token,
                            {
                                "client_message_id": str(uuid4()),
                                "body": f"mixed {index} {uuid4().hex[:8]}",
                            },
                        )
                        record("chat", status, elapsed, status in {200, 201})
                    else:
                        payload = listing | {
                            "title": f"Bench {uuid4().hex[:8]}",
                            "starts_at": datetime.now(timezone.utc).isoformat(),
                            "ends_at": (
                                datetime.now(timezone.utc) + timedelta(hours=2)
                            ).isoformat(),
                        }
                        status, _data, elapsed = api(
                            "discovery",
                            listings,
                            host,
                            payload,
                            extra={"Idempotency-Key": str(uuid4())},
                        )
                        record("write", status, elapsed, status == 201)
                    time.sleep(rng.uniform(0.05, 0.15))

            started = time.monotonic()
            with ThreadPoolExecutor(max_workers=WORKERS) as pool:
                list(pool.map(worker, range(WORKERS)))
            elapsed = time.monotonic() - started
            total = sum(len(rows) for rows in samples.values())
            print(
                f"Mixed workload {DURATION}s target, {WORKERS} workers, {elapsed:.1f}s elapsed",
                flush=True,
            )
            print(
                f"{'name':<10} {'count':>7} {'p50_ms':>8} {'p95_ms':>8} {'avg_ms':>8}",
                flush=True,
            )
            for name in ("feed", "nearby", "inbox", "history", "chat", "write"):
                rows = samples[name]
                if not rows:
                    print(f"{name:<10} {0:7d}", flush=True)
                    continue
                print(
                    f"{name:<10} {len(rows):7d} {percentile(rows, 50):8.1f} "
                    f"{percentile(rows, 95):8.1f} {statistics.mean(rows):8.1f}",
                    flush=True,
                )
            print(
                f"total {total}  failed {len(failures)}  rps {total / elapsed:.2f}",
                flush=True,
            )
            assert samples["chat"], "No chat writes ran"
            assert samples["write"], "No listing writes ran"
            assert not failures, failures[:8]
            print(
                "PASS mixed workload: reads, listing writes, and party chat.",
                flush=True,
            )
        except BaseException:
            for label, log in logs:
                log.flush()
                log.seek(0)
                print(f"{label} log (tail):", log.read()[-1500:], file=sys.stderr)
            raise
        finally:
            for proc in reversed(processes):
                proc.terminate()
            for proc in processes:
                try:
                    proc.wait(timeout=6)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()
            for db in created:
                with psycopg.connect(admin_url, autocommit=True) as conn:
                    conn.execute(
                        sql.SQL("DROP DATABASE {} WITH (FORCE)").format(
                            sql.Identifier(db)
                        )
                    )
            issuer.shutdown()
            issuer.server_close()


if __name__ == "__main__":
    main()
