"""Exercise the actual service boundaries in disposable PostgreSQL databases.

Run with .venv/bin/python scripts/check_post_chat.py [--browser].
Requires a local PostgreSQL role with CREATEDB, and Redis (GOA_TEST_REDIS_URL
or .venv/bin/redis-server). No hosted credentials or development databases are used.
"""

import argparse
import ipaddress
import json
import os
import shutil
import socket
import ssl
import subprocess
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError, URLError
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
from urllib.parse import urlsplit
from websockets.sync.client import connect
from websockets.exceptions import ConnectionClosed

ROOT = Path(__file__).resolve().parents[1]


def port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def main(browser):
    admin_url = os.getenv("GOA_E2E_ADMIN_DATABASE_URL", "postgresql:///postgres")
    if not admin_url.startswith(("postgresql://", "postgres://")):
        raise ValueError("GOA_E2E_ADMIN_DATABASE_URL must be a PostgreSQL URL.")
    admin_parts = urlsplit(admin_url)
    created = []
    processes = []
    logs = []
    key = ec.generate_private_key(ec.SECP256R1())
    public = ECAlgorithm.to_jwk(key.public_key(), as_dict=True)
    public.update(kid="local-flow-check", alg="ES256")
    with tempfile.TemporaryDirectory(
        prefix="goa-post-chat-"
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
        name = x509.Name(
            [x509.NameAttribute(NameOID.COMMON_NAME, "GO A local verification")]
        )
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
        web_port = port()
        web_origin = f"http://127.0.0.1:{web_port}"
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
            try:
                response = urlopen(req, timeout=8, context=client_ssl)
            except HTTPError as exc:
                response = exc
            with response:
                raw = response.read()
                return response.status, json.loads(raw) if raw else None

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
            status, data = result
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
                db_name = f"goa_flow_{service}_{uuid4().hex[:8]}"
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
                    "DISCOVERY_WRITE_THROTTLE_RATE": "1000/minute",
                    "REDIS_URL": redis_url,
                    "WS_ORIGINS": web_origin,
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

            sessions, accounts = {}, {}
            for person in ("host", *[f"guest{i}" for i in range(1, 10)]):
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
                    headers={"kid": "local-flow-check"},
                )
                sessions[person] = {
                    "access_token": token,
                    "refresh_token": "local-test",
                    "token_type": "bearer",
                    "expires_at": int(time.time()) + 3600,
                    "expires_in": 3600,
                    "user": {
                        "id": user_id,
                        "email": person + "@example.test",
                        "aud": "authenticated",
                        "user_metadata": {"display_name": person.title()},
                    },
                }
                accounts[person] = expect(
                    api(
                        "account",
                        "/api/v1/account",
                        token,
                        {"username": person, "display_name": person.title()},
                    ),
                    201,
                )
            host = sessions["host"]["access_token"]
            guests = [sessions[f"guest{i}"]["access_token"] for i in range(1, 10)]
            # Exercise refresh against the real ASGI worker and the local JWKS issuer.
            endpoint = (
                origins["messaging"].replace("https://", "wss://")
                + "/api/v1/messaging/live"
            )
            claims = jwt.decode(
                host, key.public_key(), algorithms=["ES256"], audience="authenticated"
            )
            renewed = jwt.encode(
                {**claims, "exp": claims["exp"] + 300},
                key,
                algorithm="ES256",
                headers={"kid": "local-flow-check"},
            )
            with connect(
                endpoint, origin=web_origin, ssl=client_ssl, open_timeout=5
            ) as ws:
                ws.send(json.dumps({"token": host}))
                assert json.loads(ws.recv(timeout=5))["type"] == "ready"
                ws.send(json.dumps({"type": "refresh", "token": renewed}))
                assert json.loads(ws.recv(timeout=5))["type"] == "refreshed"
                ws.send(json.dumps({"type": "refresh", "token": guests[0]}))
                try:
                    ws.recv(timeout=5)
                except ConnectionClosed as exc:
                    assert exc.rcvd and exc.rcvd.code == 4401
                else:
                    raise AssertionError("Socket allowed a change of user")
            print(
                "PASS WSS: signed token refresh and cross-account rejection.",
                flush=True,
            )
            data = {
                "user_id": accounts["host"]["user_id"],
                "title": "Seven Guest Party",
                "place": "Student Union",
                "mode": "ACTIVITY",
                "note": "",
                "theme": "",
                "photo": "",
                "latitude": 29.88,
                "longitude": -97.94,
                "capacity": 7,
                "filled_count": 0,
                "starts_at": datetime.now(timezone.utc).isoformat(),
                "ends_at": (
                    datetime.now(timezone.utc) + timedelta(hours=2)
                ).isoformat(),
            }
            listings = "/api/v1/discovery/listings"
            expect(api("discovery", listings, guests[0], data), 403)
            retry_header = {"Idempotency-Key": str(uuid4())}

            def publish():
                return expect(
                    api("discovery", listings, host, data, extra=retry_header), 201
                )

            with ThreadPoolExecutor(max_workers=2) as pool:
                attempts = [pool.submit(publish) for _ in range(2)]
                post, retry = [attempt.result() for attempt in attempts]
            assert post["id"] == retry["id"]
            expect(
                api(
                    "discovery",
                    listings,
                    host,
                    data | {"title": "Different"},
                    extra=retry_header,
                ),
                409,
            )
            listing_id = post["id"]
            joins = f"{listings}/{listing_id}/join-requests"
            chat_open = f"/api/v1/messaging/parties/{listing_id}/conversation"
            requests = [
                expect(api("discovery", joins, token, method="POST"), 201)
                for token in guests
            ]

            def accept(index):
                return api(
                    "discovery",
                    f"{joins}/{requests[index]['id']}/decision",
                    host,
                    {"accept": True},
                )

            for i in range(6):
                expect(accept(i), 200)
            with ThreadPoolExecutor(max_workers=2) as pool:
                results = list(pool.map(accept, (6, 7)))
            assert sorted(status for status, _ in results) == [200, 409]
            seventh = 6 + next(
                i for i, result in enumerate(results) if result[0] == 200
            )
            last = 7 if seventh == 6 else 6
            expect(api("messaging", chat_open, guests[last], method="POST"), 404)
            inbox = expect(api("messaging", "/api/v1/messaging/inbox", guests[0]), 200)
            thread = next(
                row for row in inbox["threads"] if row["listing_id"] == listing_id
            )
            chat_path = f"/api/v1/messaging/conversations/{thread['id']}"
            assert (
                len(
                    expect(api("messaging", chat_open, host, method="POST"), 200)[
                        "party"
                    ]["member_ids"]
                )
                == 8
            )
            message = {"client_message_id": str(uuid4()), "body": "Hello everyone"}
            sent = expect(api("messaging", chat_path + "/messages", host, message), 201)
            assert (
                expect(api("messaging", chat_path + "/messages", host, message), 200)[
                    "id"
                ]
                == sent["id"]
            )
            expect(
                api(
                    "messaging",
                    chat_path + "/receipts",
                    guests[0],
                    {"message_ids": [sent["id"]], "state": "read"},
                ),
                204,
            )
            assert expect(
                api(
                    "messaging", chat_path + "/receipts?message_id=" + sent["id"], host
                ),
                200,
            )["receipts"][0]["read_at"]
            expect(
                api(
                    "discovery",
                    joins + "/" + requests[0]["id"],
                    guests[0],
                    method="DELETE",
                ),
                204,
            )
            expect(api("messaging", chat_path + "/messages", guests[0]), 404)
            expect(accept(last), 200)
            assert (
                expect(api("messaging", chat_open, guests[last], method="POST"), 200)[
                    "id"
                ]
                == thread["id"]
            )
            # Owner still has the thread after every guest leaves.
            for i in (*range(1, 6), seventh, last):
                expect(
                    api(
                        "discovery",
                        joins + "/" + requests[i]["id"],
                        guests[i],
                        method="DELETE",
                    ),
                    204,
                )
            assert (
                expect(api("messaging", chat_open, host, method="POST"), 200)["id"]
                == thread["id"]
            )
            expect(
                api("discovery", f"{listings}/{listing_id}/close", host, method="POST"),
                200,
            )
            expect(accept(8), 409)
            print(
                "PASS HTTPS/PostgreSQL: ownership, post retry, waitlist, concurrent last spot, automatic inbox, receipts, leave/replacement, host history, close.",
                flush=True,
            )

            if browser:
                fixture = folder / "sessions.json"
                fixture.write_text(json.dumps(sessions))
                vite = (ROOT / "frontend/node_modules/vite/dist/node/index.js").as_uri()
                proxy = {
                    f"/{name}-api": {"target": url, "secure": False, "ws": True}
                    for name, url in origins.items()
                }
                start_script = folder / "vite.mjs"
                start_script.write_text(f"""
import {{createServer}} from {json.dumps(vite)};
const proxy = {json.dumps(proxy)};
for (const [prefix, config] of Object.entries(proxy)) config.rewrite = path => path.slice(prefix.length);
const app = await createServer({{server: {{port:{web_port},strictPort:true,proxy}}}});
await app.listen();
""")
                env = os.environ | {
                    "VITE_SUPABASE_URL": issuer_origin,
                    "VITE_SUPABASE_PUBLISHABLE_KEY": "local-test",
                    "VITE_DISCOVERY_API_URL": "/discovery-api",
                    "VITE_ACCOUNT_API_URL": "/account-api",
                    "VITE_SOCIAL_API_URL": "/social-api",
                    "VITE_MESSAGING_API_URL": "/messaging-api",
                }
                proc = start(["node", str(start_script)], ROOT / "frontend", env, "web")
                wait_ready(web_origin, proc)
                subprocess.run(
                    [
                        "node",
                        str(ROOT / "frontend/scripts/check-post-chat.mjs"),
                        web_origin,
                        str(fixture),
                    ],
                    check=True,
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
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--browser",
        action="store_true",
        help="Also test a host and two guests in separate Chrome sessions.",
    )
    main(parser.parse_args().browser)
